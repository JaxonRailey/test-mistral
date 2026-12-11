"""Punto di ingresso: avvia l'ascolto della casella e la pipeline.

Uso:
    python main.py            # ascolta la casella in continuo
    python main.py --once     # esegue un solo controllo e termina
"""

import argparse

from config import settings
from mail_listener import run_forever
from pipeline import process_email


def main() -> None:
    parser = argparse.ArgumentParser(description="Catalogazione automatica delle email.")
    parser.add_argument("--once", action="store_true", help="Un solo controllo, poi termina")
    args = parser.parse_args()

    if args.once:
        # TODO: connect + fetch_unseen una volta sola
        raise NotImplementedError("Modalità --once da implementare")

    run_forever(process_email, settings)


if __name__ == "__main__":
    main()
