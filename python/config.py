"""Configurazione letta da .env (o dalle variabili d'ambiente)."""

import os
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def _date_or_none(value: str) -> date | None:
    return date.fromisoformat(value) if value.strip() else None


@dataclass(frozen=True)
class Settings:
    # Casella di posta
    imap_host: str = os.getenv("IMAP_HOST", "")
    imap_port: int = int(os.getenv("IMAP_PORT", "993"))
    # ssl = cifrato da subito (porta 993); starttls = in chiaro e poi cifrato (porta 143).
    # Vuoto = scelto dalla porta: 993 -> ssl, altrimenti starttls
    imap_security: str = os.getenv("IMAP_SECURITY", "").strip().lower()
    mail_user: str = os.getenv("MAIL_USER", "")
    mail_password: str = os.getenv("MAIL_PASSWORD", "")
    mail_folder: str = os.getenv("MAIL_FOLDER", "INBOX")
    poll_interval_seconds: int = int(os.getenv("POLL_INTERVAL_SECONDS", "60"))

    # Stato nella casella: etichetta sulle email elaborate (niente database)
    mail_label: str = os.getenv("MAIL_LABEL", "Catalogata")
    mail_error_label: str = os.getenv("MAIL_ERROR_LABEL", "Catalogata-Errore")
    max_attempts: int = int(os.getenv("MAX_ATTEMPTS", "3"))
    # Etichetta con la categoria (assistenza, supporto, ...) su ogni email catalogata
    category_labels: bool = os.getenv("CATEGORY_LABELS", "true").strip().lower() in ("1", "true", "si", "sì", "yes")
    # Prefisso facoltativo, es. "Catalogata/" crea in Gmail le etichette annidate Catalogata/assistenza
    category_label_prefix: str = os.getenv("CATEGORY_LABEL_PREFIX", "")
    # Solo le email arrivate da questa data (AAAA-MM-GG). Vuoto = tutta la cartella
    process_since: date | None = _date_or_none(os.getenv("PROCESS_SINCE", ""))

    # Modello (server OpenAI-compatibile)
    llm_base_url: str = os.getenv("LLM_BASE_URL", "http://localhost:8080/v1").rstrip("/")
    # Obbligatorio, solo da .env: id del modello come lo restituisce GET {LLM_BASE_URL}/models
    llm_model: str = os.getenv("LLM_MODEL", "").strip()
    llm_api_key: str = os.getenv("LLM_API_KEY", "")
    llm_timeout_seconds: int = int(os.getenv("LLM_TIMEOUT_SECONDS", "120"))
    # Limiti del testo inviato al modello (il contesto del server è limitato)
    body_max_chars: int = int(os.getenv("BODY_MAX_CHARS", "1500"))
    # Totale per tutti gli allegati di una email
    attachment_max_chars: int = int(os.getenv("ATTACHMENT_MAX_CHARS", "4000"))

    # Output
    output_dir: Path = BASE_DIR / os.getenv("OUTPUT_DIR", "data")


settings = Settings()
