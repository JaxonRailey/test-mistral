"""Ascolto della casella IMAP con etichetta sulle email elaborate.

Lo stato vive nella casella stessa, senza database:
- si leggono solo le email che NON hanno l'etichetta (né quella di errore);
- si legge con BODY.PEEK[], quindi le email restano non lette (\\Seen mai impostato);
- dopo l'elaborazione riuscita si aggiunge l'etichetta MAIL_LABEL;
- dopo MAX_ATTEMPTS fallimenti si aggiunge MAIL_ERROR_LABEL, così l'email non viene ritentata all'infinito.

Meccanismo dell'etichetta, scelto a runtime:
- Gmail (capability X-GM-EXT-1): etichetta Gmail vera (X-GM-LABELS), visibile nell'interfaccia web.
- Altri server: keyword IMAP (flag personalizzato), se il server la accetta (PERMANENTFLAGS contiene \\*).
- Se nessuno dei due è disponibile: errore esplicito.

Garanzia: almeno una volta. Se il processo si interrompe dopo aver scritto il risultato ma
prima di etichettare, l'email viene rielaborata al giro successivo (possibile riga duplicata nel CSV).
"""

import email
import imaplib
import re
import time
from email import policy

from classifier import EMAIL_SCHEMA
from config import Settings, settings as default_settings
from console import log
from pipeline import IncomingEmail, ModelUnavailable

# Caratteri non ammessi in una keyword IMAP (atom-specials di RFC 3501, più resp-specials)
_KEYWORD_FORBIDDEN = re.compile(r'[\s(){%*"\\\]\x00-\x1f\x7f]')

# Tentativi falliti per UID, solo in memoria: si azzerano al riavvio (al massimo qualche tentativo in più)
_attempts: dict[str, int] = {}

# Mesi in inglese per SEARCH SINCE, indipendenti dalla lingua del sistema
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


class LabelSetupError(Exception):
    """Configurazione dell'etichetta impossibile: errore permanente, il listener si ferma."""


CATEGORIES = EMAIL_SCHEMA["properties"]["categoria"]["enum"]


def category_label(category: str, cfg: Settings) -> str:
    return f"{cfg.category_label_prefix}{category}"


class Labeler:
    """Cerca le email senza etichetta e applica l'etichetta, con Gmail o con keyword IMAP."""

    def __init__(self, conn: imaplib.IMAP4, cfg: Settings):
        self.conn = conn
        self.cfg = cfg
        self.gmail = "X-GM-EXT-1" in conn.capabilities
        if not self.gmail:
            names = [cfg.mail_label, cfg.mail_error_label]
            if cfg.category_labels:
                names += [category_label(c, cfg) for c in CATEGORIES]
            for name in names:
                if not name or _KEYWORD_FORBIDDEN.search(name):
                    raise LabelSetupError(f"Etichetta non valida come keyword IMAP: {name!r} (niente spazi o simboli)")
            permanent = _permanent_flags(conn)
            if "\\*" not in permanent:
                raise LabelSetupError(
                    "Il server non accetta etichette personalizzate (PERMANENTFLAGS senza \\*). "
                    f"Flag permanenti disponibili: {permanent or 'nessuno'}"
                )

    def search_unlabeled(self) -> list[str]:
        criteria: list[str] = []
        if self.cfg.process_since:
            d = self.cfg.process_since
            criteria += ["SINCE", f"{d.day:02d}-{_MONTHS[d.month - 1]}-{d.year}"]
        for name in (self.cfg.mail_label, self.cfg.mail_error_label):
            if self.gmail:
                criteria += ["NOT", "X-GM-LABELS", _quote(name)]
            else:
                criteria += ["UNKEYWORD", name]
        if not criteria:
            criteria = ["ALL"]
        typ, data = self.conn.uid("SEARCH", *criteria)
        _check(typ, data, "SEARCH")
        return data[0].decode().split() if data and data[0] else []

    def add(self, uid: str, name: str) -> None:
        if self.gmail:
            typ, data = self.conn.uid("STORE", uid, "+X-GM-LABELS", f"({_quote(name)})")
        else:
            typ, data = self.conn.uid("STORE", uid, "+FLAGS.SILENT", f"({name})")
        _check(typ, data, "STORE")


def _quote(name: str) -> str:
    return '"' + name.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _check(typ: str, data, command: str) -> None:
    if typ != "OK":
        raise imaplib.IMAP4.error(f"{command} fallito: {data!r}")


def _permanent_flags(conn: imaplib.IMAP4) -> str:
    """Legge PERMANENTFLAGS dalla risposta al SELECT."""
    for item in conn.untagged_responses.get("OK", []):
        text = item.decode(errors="replace") if isinstance(item, bytes) else str(item)
        match = re.search(r"PERMANENTFLAGS \(([^)]*)\)", text)
        if match:
            return match.group(1)
    return ""


def connect(cfg: Settings) -> imaplib.IMAP4:
    """Apre la connessione IMAP, fa il login e seleziona la cartella in lettura/scrittura.

    TODO: OAuth2 per Outlook/Hotmail. Per ora login con password (password per le app su Gmail).
    """
    security = cfg.imap_security or ("ssl" if cfg.imap_port == 993 else "starttls")
    # Come le app di posta: "SSL/TLS" sulla 993 = ssl; "TLS" sulla 143 = starttls
    security = {"ssl/tls": "ssl", "tls": "starttls"}.get(security, security)
    if security == "ssl":
        conn = imaplib.IMAP4_SSL(cfg.imap_host, cfg.imap_port)
    elif security == "starttls":
        # La password non viaggia mai in chiaro: se il server non offre STARTTLS ci si ferma qui.
        conn = imaplib.IMAP4(cfg.imap_host, cfg.imap_port)
        if "STARTTLS" not in conn.capabilities:
            conn.shutdown()
            raise LabelSetupError(f"{cfg.imap_host}:{cfg.imap_port} non supporta STARTTLS: usa la porta 993 (IMAP_SECURITY=ssl)")
        conn.starttls()
    else:
        raise LabelSetupError(f"IMAP_SECURITY non valido: {security!r} (usa ssl, starttls o tls)")
    conn.login(cfg.mail_user, cfg.mail_password)
    # select() e non readonly=True: in sola lettura (EXAMINE) lo STORE dell'etichetta fallirebbe.
    typ, data = conn.select(_quote(cfg.mail_folder))
    _check(typ, data, "SELECT")
    return conn


def fetch_message(conn: imaplib.IMAP4, uid: str) -> IncomingEmail:
    """Scarica una email senza marcarla come letta (BODY.PEEK[], mai RFC822 o BODY[])."""
    typ, data = conn.uid("FETCH", uid, "(BODY.PEEK[])")
    _check(typ, data, "FETCH")
    raw = next((part[1] for part in data if isinstance(part, tuple)), None)
    if raw is None:
        raise imaplib.IMAP4.error(f"FETCH {uid}: nessun contenuto")
    msg = email.message_from_bytes(raw, policy=policy.default)
    body_part = msg.get_body(preferencelist=("plain", "html"))
    return IncomingEmail(
        uid=uid,
        sender=str(msg.get("From", "")),
        subject=str(msg.get("Subject", "")),
        body=body_part.get_content() if body_part else "",
        message_id=str(msg.get("Message-ID", "")).strip(),
        raw=raw,
    )


def process_pending(handler, cfg: Settings = default_settings) -> int:
    """Un giro completo: elabora le email senza etichetta. Ritorna quante sono state etichettate."""
    log(f"Controllo della casella {cfg.mail_folder}...")
    conn = connect(cfg)
    done = 0
    try:
        labeler = Labeler(conn, cfg)
        uids = labeler.search_unlabeled()
        if not uids:
            log("Nessuna email nuova.")
        else:
            log(f"Email da catalogare: {len(uids)}")
        for i, uid in enumerate(uids, 1):
            try:
                mail = fetch_message(conn, uid)
                log(f"[{i}/{len(uids)}] \"{mail.subject}\" da {mail.sender}")
                result = handler(mail)
            except NotImplementedError:
                raise  # pipeline non ancora implementata: non è un errore dell'email
            except ModelUnavailable as exc:
                # Server del modello spento: si interrompe il giro senza contare tentativi, si riprova dopo.
                log(f"Server del modello non raggiungibile, riprovo al prossimo controllo: {exc}")
                break
            except Exception as exc:
                _attempts[uid] = _attempts.get(uid, 0) + 1
                log(f"Errore, tentativo {_attempts[uid]}/{cfg.max_attempts} fallito: {exc}")
                if _attempts[uid] >= cfg.max_attempts:
                    labeler.add(uid, cfg.mail_error_label)
                    log(f"Tentativi esauriti: etichetta {cfg.mail_error_label} aggiunta")
                    _attempts.pop(uid, None)
                continue
            # Etichette solo dopo che handler è andato a buon fine; Catalogata per ultima,
            # così se il processo si interrompe prima l'email viene semplicemente rielaborata.
            labels = []
            category = result.get("categoria") if isinstance(result, dict) else None
            if cfg.category_labels and category:
                labels.append(category_label(category, cfg))
            labels.append(cfg.mail_label)
            for name in labels:
                labeler.add(uid, name)
            log(f"Etichette aggiunte: {', '.join(labels)}")
            _attempts.pop(uid, None)
            done += 1
    finally:
        try:
            conn.logout()
        except Exception:
            pass
    return done


def run_forever(handler, cfg: Settings = default_settings) -> None:
    """Chiama process_pending a intervalli di poll_interval_seconds."""
    while True:
        try:
            process_pending(handler, cfg)
        except (NotImplementedError, LabelSetupError):
            raise
        except Exception as exc:  # errori di rete o IMAP: si riprova al giro successivo
            log(f"Errore: {exc}")
        log(f"Prossimo controllo tra {cfg.poll_interval_seconds} s")
        time.sleep(cfg.poll_interval_seconds)
