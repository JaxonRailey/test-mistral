"""
Converte un PDF in Markdown.

Uso:
    python pdf_to_md.py allegato.pdf
    python pdf_to_md.py allegato.pdf -o output/
    python pdf_to_md.py cartella_pdf/ -o output/

Dipendenze:
    pip install pymupdf4llm
"""

import argparse
import sys
from pathlib import Path


def pdf_to_markdown(pdf_path: Path) -> str:
    try:
        import pymupdf4llm
    except ImportError:
        raise ImportError("Libreria mancante: python -m pip install pymupdf4llm") from None

    return pymupdf4llm.to_markdown(str(pdf_path))


def collect_pdfs(source: Path) -> list[Path]:
    if source.is_file():
        return [source]
    return sorted(p for p in source.rglob("*") if p.suffix.lower() == ".pdf")


def main() -> None:
    parser = argparse.ArgumentParser(description="Converte PDF in Markdown.")
    parser.add_argument("input", type=Path, help="File PDF o cartella con PDF")
    parser.add_argument("-o", "--output", type=Path, default=None, help="Cartella di output (default: stessa del file)")
    args = parser.parse_args()

    if not args.input.exists():
        sys.exit(f"Non trovato: {args.input}")

    for pdf in collect_pdfs(args.input):
        out_dir = args.output or pdf.parent
        out_dir.mkdir(parents=True, exist_ok=True)
        out_file = out_dir / f"{pdf.stem}.md"

        markdown = pdf_to_markdown(pdf)
        out_file.write_text(markdown, encoding="utf-8")
        print(f"OK  {pdf} -> {out_file}")


if __name__ == "__main__":
    main()
