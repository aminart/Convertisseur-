"""Conversion of office / web documents (MarkItDown), draw.io diagrams and .mapline files to Markdown.

Taken from SpecGen (backend/markdown_converter.py), with CSV files added.

The file type is always known from its extension, so each document goes straight to the matching MarkItDown
converter. This skips MarkItDown's content sniffing (Magika, an AI model running on onnxruntime + numpy), which
weighed tens of MB in the exe for nothing. Excel workbooks are read with openpyxl directly (MarkItDown's own
converter needs pandas + numpy, and wrote "NaN" / "Unnamed: 0" in empty cells).
"""
from __future__ import annotations

import io
import sys
import types

try:  # Magika is left out of the exe (app.spec): MarkItDown imports it but it is never called here
    import magika  # noqa: F401
except ImportError:
    sys.modules["magika"] = types.ModuleType("magika")

from markitdown import StreamInfo
from markitdown.converters import DocxConverter, HtmlConverter, PdfConverter, PptxConverter

from .drawio_markdown import DRAWIO_EXTENSIONS, convert_drawio
from .mapline_markdown import MAPLINE_EXTENSIONS, convert_mapline
from .tableurs import csv_rows, decode_text

OFFICE_EXTENSIONS = {".docx", ".pdf", ".pptx", ".xlsx", ".html", ".htm", ".txt", ".md", ".csv"}
# PNG and SVG are only accepted when they embed a draw.io diagram.
SUPPORTED_EXTENSIONS = OFFICE_EXTENSIONS | DRAWIO_EXTENSIONS | MAPLINE_EXTENSIONS | {".png", ".svg"}

_CONVERTERS = {
    ".docx": DocxConverter(),
    ".pdf": PdfConverter(),
    ".pptx": PptxConverter(),
    ".html": HtmlConverter(),
    ".htm": HtmlConverter(),
}


def convert_to_markdown(content: bytes, extension: str, title: str = "Schéma") -> str:
    if extension in MAPLINE_EXTENSIONS:
        return convert_mapline(content, title)
    if extension in DRAWIO_EXTENSIONS or extension in (".png", ".svg"):
        # PNG and SVG: only when draw.io embedded the diagram (a clear error otherwise)
        return convert_drawio(content, extension, title)
    if extension in (".txt", ".md"):
        return decode_text(content).strip() + "\n"
    if extension == ".xlsx":
        return _xlsx_to_markdown(content)
    if extension == ".csv":
        return _table_markdown(csv_rows(content), f"# {title}")
    converter = _CONVERTERS[extension]
    result = converter.convert(io.BytesIO(content), StreamInfo(extension=extension))
    return result.text_content.strip() + "\n"


def _cell(value) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).replace("|", "\\|").replace("\r", " ").replace("\n", " ").strip()


def _xlsx_to_markdown(content: bytes) -> str:
    """One Markdown table per sheet: first non-empty row as header, empty rows and columns dropped."""
    from openpyxl import load_workbook

    workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    parts = []
    try:
        for sheet in workbook.worksheets:
            parts.append(_table_markdown(list(sheet.iter_rows(values_only=True)), f"## {sheet.title}").strip())
    finally:
        workbook.close()
    return "\n\n".join(parts).strip() + "\n"


def _table_markdown(raw_rows: list, heading: str) -> str:
    """A Markdown table: first non-empty row as header, empty rows and columns dropped."""
    rows = [[_cell(v) for v in row] for row in raw_rows]
    rows = [r for r in rows if any(r)]
    if not rows:
        return f"{heading}\n\n_(feuille vide)_\n"
    width = max(len(r) for r in rows)
    rows = [r + [""] * (width - len(r)) for r in rows]
    used = [i for i in range(width) if any(r[i] for r in rows)]
    rows = [[r[i] for i in used] for r in rows]
    lines = ["| " + " | ".join(rows[0]) + " |", "| " + " | ".join("---" for _ in used) + " |"]
    lines += ["| " + " | ".join(r) + " |" for r in rows[1:]]
    return heading + "\n\n" + "\n".join(lines) + "\n"
