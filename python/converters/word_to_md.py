"""
Converte un documento Word (.docx) in Markdown.
Mantiene l'ordine di paragrafi e tabelle, titoli (Heading -> #) ed elenchi puntati.

Uso:
    python word_to_md.py documento.docx
    python word_to_md.py documento.docx -o output/
    python word_to_md.py cartella_word/ -o output/

Dipendenze:
    pip install python-docx

Nota: i file .doc (Word 97-2003) non sono supportati: vanno salvati come .docx.
"""

import argparse
import sys
from pathlib import Path


def iter_block_items(doc):
    """Restituisce paragrafi e tabelle nell'ordine in cui compaiono nel documento."""
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    body = doc.element.body
    for child in body.iterchildren():
        tag = child.tag.split("}")[-1]
        if tag == "p":
            yield Paragraph(child, doc)
        elif tag == "tbl":
            yield Table(child, doc)


def paragraph_to_md(paragraph) -> str:
    text = paragraph.text.strip()
    if not text:
        return ""

    style = (paragraph.style.name or "").lower()
    if style.startswith("heading"):
        level = "".join(ch for ch in style if ch.isdigit()) or "1"
        return f"{'#' * min(int(level), 6)} {text}"
    if "list" in style:
        return f"- {text}"
    return text


def table_to_md(table) -> str:
    rows = []
    for row in table.rows:
        cells = [cell.text.replace("\n", " ").replace("|", "\\|").strip() for cell in row.cells]
        rows.append(cells)

    if not rows:
        return ""

    width = max(len(r) for r in rows)
    rows = [r + [""] * (width - len(r)) for r in rows]

    lines = ["| " + " | ".join(rows[0]) + " |", "|" + "---|" * width]
    for r in rows[1:]:
        lines.append("| " + " | ".join(r) + " |")
    return "\n".join(lines)


def docx_to_markdown(docx_path: Path) -> str:
    try:
        from docx import Document
    except ImportError:
        raise ImportError("Libreria mancante: python -m pip install python-docx") from None

    doc = Document(str(docx_path))
    parts = []
    for block in iter_block_items(doc):
        if block.__class__.__name__ == "Table":
            md = table_to_md(block)
        else:
            md = paragraph_to_md(block)
        if md:
            parts.append(md)
    return "\n\n".join(parts) + "\n"


def collect_docx(source: Path) -> list[Path]:
    if source.is_file():
        return [source]
    return sorted(p for p in source.rglob("*") if p.suffix.lower() == ".docx" and not p.name.startswith("~$"))


def main() -> None:
    parser = argparse.ArgumentParser(description="Converte Word (.docx) in Markdown.")
    parser.add_argument("input", type=Path, help="File .docx o cartella con .docx")
    parser.add_argument("-o", "--output", type=Path, default=None, help="Cartella di output (default: stessa del file)")
    args = parser.parse_args()

    if not args.input.exists():
        sys.exit(f"Non trovato: {args.input}")

    for docx in collect_docx(args.input):
        out_dir = args.output or docx.parent
        out_dir.mkdir(parents=True, exist_ok=True)
        out_file = out_dir / f"{docx.stem}.md"

        out_file.write_text(docx_to_markdown(docx), encoding="utf-8")
        print(f"OK  {docx} -> {out_file}")


if __name__ == "__main__":
    main()
