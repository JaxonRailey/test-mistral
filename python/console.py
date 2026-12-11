"""Messaggi di stato sulla console, con l'ora davanti. Vanno anche in data\\listener.log se avviato con avvia.cmd."""

from datetime import datetime


def log(message: str) -> None:
    print(f"[{datetime.now():%H:%M:%S}] {message}", flush=True)
