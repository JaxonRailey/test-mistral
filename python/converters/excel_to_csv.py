"""
Converte un file Excel (.xlsx / .xlsm) in CSV, un file CSV per ogni foglio.
Esempio: fatture.xlsx con fogli "Gennaio" e "Febbraio" produce
    fatture__Gennaio.csv
    fatture__Febbraio.csv

Uso:
    python excel_to_csv.py foglio.xlsx
    python excel_to_csv.py foglio.xlsx -o output/
    python excel_to_csv.py cartella_excel/ -o output/

Dipendenze:
    pip install openpyxl

Nota: vengono esportati i valori calcolati delle formule (non le formule stesse).
I file .xls (formato vecchio) non sono supportati: vanno salvati come .xlsx.
"""

import argparse
import csv
import re
import sys
from pathlib import Path


def safe_name(text: str) -> str:
    return re.sub(r"[^\w\-]+", "_", text, flags=re.UNICODE).strip("_") or "foglio"


def excel_to_csvs(xlsx_path: Path, out_dir: Path) -> list[Path]:
    try:
        from openpyxl import load_workbook
    except ImportError:
        raise ImportError("Libreria mancante: python -m pip install openpyxl") from None

    wb = load_workbook(xlsx_path, read_only=True, data_only=True)
    written = []
    try:
        for sheet in wb.worksheets:
            out_file = out_dir / f"{xlsx_path.stem}__{safe_name(sheet.title)}.csv"
            with out_file.open("w", newline="", encoding="utf-8-sig") as f:
                writer = csv.writer(f)
                for row in sheet.iter_rows(values_only=True):
                    if all(v is None for v in row):
                        continue
                    writer.writerow(["" if v is None else v for v in row])
            written.append(out_file)
    finally:
        wb.close()
    return written


def collect_excel(source: Path) -> list[Path]:
    if source.is_file():
        return [source]
    exts = {".xlsx", ".xlsm"}
    return sorted(p for p in source.rglob("*") if p.suffix.lower() in exts and not p.name.startswith("~$"))


def main() -> None:
    parser = argparse.ArgumentParser(description="Converte Excel in CSV (un file per foglio).")
    parser.add_argument("input", type=Path, help="File .xlsx o cartella con file Excel")
    parser.add_argument("-o", "--output", type=Path, default=None, help="Cartella di output (default: stessa del file)")
    args = parser.parse_args()

    if not args.input.exists():
        sys.exit(f"Non trovato: {args.input}")

    for xlsx in collect_excel(args.input):
        out_dir = args.output or xlsx.parent
        out_dir.mkdir(parents=True, exist_ok=True)
        for csv_file in excel_to_csvs(xlsx, out_dir):
            print(f"OK  {xlsx} -> {csv_file}")


if __name__ == "__main__":
    main()
