"""Elaborazione di una singola email: allegati -> testo -> classificazione -> CSV.

STATO: scaffolding. Le funzioni sono da implementare.
"""

from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class IncomingEmail:
    uid: str
    sender: str
    subject: str
    body: str
    message_id: str = ""
    raw: bytes = b""  # messaggio completo, per estrarre gli allegati
    attachments: list[Path] = field(default_factory=list)


def save_attachments(email: IncomingEmail, target_dir: Path) -> list[Path]:
    """Salva gli allegati dell'email in target_dir. TODO"""
    raise NotImplementedError


def attachment_to_text(path: Path, max_chars: int) -> str:
    """Converte un allegato in testo (PDF/Word/Excel) e lo tronca. TODO: usa converters/."""
    raise NotImplementedError


def process_email(email: IncomingEmail) -> dict:
    """Esegue l'intero flusso per una email e restituisce la riga del CSV. TODO"""
    raise NotImplementedError
