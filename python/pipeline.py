"""Elaborazione di una singola email: allegati -> testo -> classificazione -> CSV."""

import csv
import email
import html
import re
import urllib.error
from dataclasses import dataclass, field
import time
from datetime import datetime
from email import policy
from email.utils import parsedate_to_datetime
from pathlib import Path

from config import Settings, settings as default_settings
from console import log

CSV_NAME = "classificazioni.csv"
CSV_FIELDS = [
    "elaborata_il", "data_email", "uid", "message_id", "mittente", "oggetto",
    "allegati", "categoria", "priorita", "riassunto", "richiede_risposta",
]


class ModelUnavailable(Exception):
    """Il server del modello non risponde: non è colpa dell'email, non conta come tentativo."""


@dataclass
class IncomingEmail:
    uid: str
    sender: str
    subject: str
    body: str
    message_id: str = ""
    raw: bytes = b""  # messaggio completo, per estrarre gli allegati
    attachments: list[Path] = field(default_factory=list)


def _safe(text: str, fallback: str = "file") -> str:
    """Nome di file sicuro per Windows."""
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", text).strip(" ._") or fallback


def save_attachments(email_msg: IncomingEmail, target_dir: Path) -> list[Path]:
    """Salva gli allegati dell'email in target_dir e restituisce i percorsi."""
    msg = email.message_from_bytes(email_msg.raw, policy=policy.default)
    saved: list[Path] = []
    for part in msg.iter_attachments():
        payload = part.get_payload(decode=True)
        if not payload:
            continue
        target_dir.mkdir(parents=True, exist_ok=True)
        name = _safe(part.get_filename() or f"allegato_{len(saved) + 1}")
        path = target_dir / name
        n = 1
        while path.exists():  # due allegati con lo stesso nome
            path = target_dir / f"{Path(name).stem}_{n}{Path(name).suffix}"
            n += 1
        path.write_bytes(payload)
        saved.append(path)
    email_msg.attachments = saved
    return saved


def attachment_to_text(path: Path, max_chars: int) -> str:
    """Converte un allegato in testo (PDF/Word/Excel) e lo tronca. Altri formati: stringa vuota."""
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        from converters.pdf_to_md import pdf_to_markdown
        text = pdf_to_markdown(path)
    elif suffix == ".docx":
        from converters.word_to_md import docx_to_markdown
        text = docx_to_markdown(path)
    elif suffix in (".xlsx", ".xlsm"):
        from converters.excel_to_csv import excel_to_csvs
        out_dir = path.parent / f"{path.stem}_csv"
        out_dir.mkdir(exist_ok=True)
        text = "\n\n".join(
            f"[{p.stem.split('__', 1)[-1]}]\n{p.read_text(encoding='utf-8-sig')}" for p in excel_to_csvs(path, out_dir)
        )
    elif suffix in (".txt", ".csv", ".md"):
        text = path.read_text(encoding="utf-8", errors="replace")
    else:
        return ""
    return text[:max_chars]


def _plain_body(body: str) -> str:
    """Se il corpo è HTML, tiene solo il testo."""
    if "<" in body and re.search(r"<(html|body|div|p|br|table)\b", body, re.I):
        body = re.sub(r"(?is)<(script|style).*?</\1>", " ", body)
        body = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</tr>", "\n", body)
        body = html.unescape(re.sub(r"<[^>]+>", " ", body))
    body = re.sub(r"[ \t\r\f\v]+", " ", body)
    return re.sub(r"\n\s*\n+", "\n\n", body).strip()


def build_user_content(email_msg: IncomingEmail, attachment_texts: dict[str, str], cfg: Settings) -> str:
    """Testo inviato al modello: stesso formato della pagina di test, più gli allegati."""
    parts = [
        f"Mittente: {email_msg.sender}\nOggetto: {email_msg.subject}\n\n"
        f"{_plain_body(email_msg.body)[:cfg.body_max_chars]}"
    ]
    budget = cfg.attachment_max_chars  # totale per tutti gli allegati
    for name, text in attachment_texts.items():
        if budget <= 0:
            parts.append(f"\n\n--- Allegato: {name} (non incluso, limite raggiunto) ---")
            continue
        chunk = text[:budget]
        budget -= len(chunk)
        parts.append(f"\n\n--- Allegato: {name} ---\n{chunk}" if chunk else f"\n\n--- Allegato: {name} (senza testo) ---")
    return "".join(parts)


def append_csv(row: dict, csv_path: Path) -> None:
    """Aggiunge una riga al CSV (separatore ; e UTF-8 con BOM, per aprirlo bene in Excel)."""
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    new_file = not csv_path.exists()
    with csv_path.open("a", newline="", encoding="utf-8-sig" if new_file else "utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS, delimiter=";")
        if new_file:
            writer.writeheader()
        writer.writerow(row)


def process_email(email_msg: IncomingEmail, cfg: Settings = default_settings) -> dict:
    """Esegue l'intero flusso per una email e restituisce la riga scritta nel CSV."""
    from classifier import classify_email

    msg = email.message_from_bytes(email_msg.raw, policy=policy.default) if email_msg.raw else None
    try:
        sent = parsedate_to_datetime(str(msg["Date"])).isoformat(timespec="seconds") if msg and msg["Date"] else ""
    except (TypeError, ValueError):
        sent = ""

    folder = cfg.output_dir / "allegati" / _safe(f"{email_msg.uid}_{email_msg.subject}"[:80], email_msg.uid)
    texts: dict[str, str] = {}
    for path in save_attachments(email_msg, folder):
        try:
            texts[path.name] = attachment_to_text(path, cfg.attachment_max_chars)
        except Exception as exc:  # un allegato rotto non blocca l'email
            log(f"  Allegato {path.name} non convertito: {exc}")
            texts[path.name] = ""

    if texts:
        log(f"  Allegati: {', '.join(texts)}")
    log("  Classificazione in corso...")
    start = time.monotonic()
    try:
        result = classify_email(build_user_content(email_msg, texts, cfg), cfg)
    except urllib.error.HTTPError:
        raise  # il server ha risposto con un errore: conta come tentativo
    except (urllib.error.URLError, ConnectionError, TimeoutError) as exc:
        raise ModelUnavailable(str(exc)) from exc

    row = {
        "elaborata_il": datetime.now().isoformat(timespec="seconds"),
        "data_email": sent,
        "uid": email_msg.uid,
        "message_id": email_msg.message_id,
        "mittente": email_msg.sender,
        "oggetto": email_msg.subject,
        "allegati": ", ".join(texts),
        "categoria": result["categoria"],
        "priorita": result["priorita"],
        "riassunto": result["riassunto"],
        "richiede_risposta": "sì" if result["richiede_risposta"] else "no",
    }
    append_csv(row, cfg.output_dir / CSV_NAME)
    log(f"  Catalogata in {time.monotonic() - start:.1f} s: {result['categoria']}, priorità {result['priorita']}, "
        f"risposta {'sì' if result['richiede_risposta'] else 'no'}")
    log(f"  Riassunto: {result['riassunto']}")
    return row
