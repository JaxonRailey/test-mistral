"""Punto di ingresso: avvia l'ascolto della casella e la pipeline.

Uso:
    python main.py            # ascolta la casella in continuo
    python main.py --once     # esegue un solo controllo e termina
"""

import argparse
import sys
import time
from pathlib import PureWindowsPath

from classifier import list_models, warm_up
from config import Settings, settings
from console import log
from mail_listener import process_pending, run_forever
from pipeline import process_email


def short_model_name(model_id: str) -> str:
    """Dal percorso completo del file .gguf tiene solo il nome."""
    return PureWindowsPath(model_id).name or model_id


def show_settings(cfg: Settings) -> None:
    security = cfg.imap_security or ("ssl" if cfg.imap_port == 993 else "starttls")
    log("Catalogazione email avviata")
    log(f"Casella:   {cfg.mail_user or '(MAIL_USER vuoto)'} su {cfg.imap_host}:{cfg.imap_port} ({security}), cartella {cfg.mail_folder}")
    log(f"Etichette: {cfg.mail_label} / {cfg.mail_error_label}, email dal {cfg.process_since or 'inizio della cartella'}")
    log(f"Modello:   {short_model_name(cfg.llm_model) or '(LLM_MODEL vuoto)'} su {cfg.llm_base_url}")
    log(f"Risultati: {cfg.output_dir / 'classificazioni.csv'}")


def prepare_model(cfg: Settings, wait: bool) -> bool:
    """Controlla il server e carica il modello. Con wait=True riprova finché non è pronto."""
    while True:
        log("Controllo del server del modello...")
        try:
            models = list_models(cfg)
            if cfg.llm_model not in models:
                log("Attenzione: LLM_MODEL non corrisponde al modello caricato sul server.")
                for m in models:
                    log(f"  sul server: {m}")
            log("Modello in caricamento (la prima volta può richiedere qualche minuto)...")
            start = time.monotonic()
            warm_up(cfg)
            log(f"Modello pronto ({time.monotonic() - start:.1f} s)")
            return True
        except Exception as exc:
            log(f"Server del modello non raggiungibile: {exc}")
            if not wait:
                return False
            log(f"Nuovo tentativo tra {cfg.poll_interval_seconds} s...")
            time.sleep(cfg.poll_interval_seconds)


def main() -> None:
    parser = argparse.ArgumentParser(description="Catalogazione automatica delle email.")
    parser.add_argument("--once", action="store_true", help="Un solo controllo, poi termina")
    args = parser.parse_args()

    show_settings(settings)
    if not settings.llm_model:
        log("Errore: LLM_MODEL non impostato nel file .env")
        sys.exit(1)

    try:
        if args.once:
            if not prepare_model(settings, wait=False):
                sys.exit(1)
            n = process_pending(process_email, settings)
            log(f"Fine. Email catalogate: {n}")
            return

        prepare_model(settings, wait=True)
        log(f"In ascolto: controllo della casella ogni {settings.poll_interval_seconds} s (Ctrl+C per fermare)")
        run_forever(process_email, settings)
    except KeyboardInterrupt:
        log("Interrotto (Ctrl+C).")


if __name__ == "__main__":
    main()
