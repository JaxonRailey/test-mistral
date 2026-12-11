"""Punto di ingresso: avvia l'ascolto della casella e la pipeline.

Uso:
    python main.py            # ascolta la casella in continuo
    python main.py --once     # esegue un solo controllo e termina
"""

import argparse

from config import settings
from mail_listener import process_pending, run_forever
from pipeline import process_email


def main() -> None:
    parser = argparse.ArgumentParser(description="Catalogazione automatica delle email.")
    parser.add_argument("--once", action="store_true", help="Un solo controllo, poi termina")
    args = parser.parse_args()

    if args.once:
        n = process_pending(process_email, settings)
        print(f"Email elaborate: {n}")
        return

    run_forever(process_email, settings)


if __name__ == "__main__":
    main()
