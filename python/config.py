"""Configurazione letta da .env (o dalle variabili d'ambiente)."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


@dataclass(frozen=True)
class Settings:
    # Casella di posta
    imap_host: str = os.getenv("IMAP_HOST", "")
    imap_port: int = int(os.getenv("IMAP_PORT", "993"))
    mail_user: str = os.getenv("MAIL_USER", "")
    mail_password: str = os.getenv("MAIL_PASSWORD", "")
    mail_folder: str = os.getenv("MAIL_FOLDER", "INBOX")
    poll_interval_seconds: int = int(os.getenv("POLL_INTERVAL_SECONDS", "60"))

    # Modello (server OpenAI-compatibile)
    llm_base_url: str = os.getenv("LLM_BASE_URL", "http://localhost:8080/v1").rstrip("/")
    llm_model: str = os.getenv("LLM_MODEL", "ministral-8b")
    llm_api_key: str = os.getenv("LLM_API_KEY", "")
    llm_timeout_seconds: int = int(os.getenv("LLM_TIMEOUT_SECONDS", "120"))
    attachment_max_chars: int = int(os.getenv("ATTACHMENT_MAX_CHARS", "4000"))

    # Output
    output_dir: Path = BASE_DIR / os.getenv("OUTPUT_DIR", "data")


settings = Settings()
