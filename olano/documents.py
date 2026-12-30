"""Office, EPUB and email files as text, for indexing and for the readers.

One place decides how these formats become text, so the knowledge base
(``memory/rag_memory.py``), ``document_to_text`` and inbound attachments cannot
disagree about what an ``.epub`` or an ``.eml`` says.

Word, PowerPoint, EPUB and Outlook ``.msg`` go through Microsoft's markitdown,
which keeps headings, tables in place, chart data and grouped shapes. Its
**converters** are called directly, never the ``MarkItDown`` front door: that
class loads a file-type model, can fetch URLs and can load plugins, and here the
extension already decides the format. The import is lazy (about 40 MB the first
time a process converts one of these files, nothing otherwise).

Two formats are ours. markitdown reads an ``.eml`` as raw MIME source, so email
uses the standard library. And it renders a sheet as one long table, which the
text splitter then cuts into rows with no column names, so a workbook is
rendered here in blocks that each repeat the sheet name and the header row.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

#: Formats :func:`document_text` reads.
MARKITDOWN_EXTENSIONS = frozenset({".docx", ".pptx", ".epub", ".msg"})
EMAIL_EXTENSIONS = frozenset({".eml", ".msg"})
WORKBOOK_EXTENSIONS = frozenset({".xlsx", ".xlsm"})

#: Rows indexed per sheet. A knowledge base answers questions about what a
#: sheet says; a data dump past this size is a job for a query tool, and
#: embedding it would hold the background ingest for a very long time.
MAX_INDEXED_ROWS = 5_000

_SLIDE_MARK = re.compile(r"<!-- Slide number: (\d+) -->")
_MD_IMAGE = re.compile(r"!\[([^\]]*)\]\([^)]*\)")


def document_text(path: Path) -> str:
    """The text of a ``.docx``, ``.pptx``, ``.epub``, ``.msg`` or ``.eml`` file.

    Empty when the file holds none. Raises when the file cannot be parsed.
    """
    ext = path.suffix.lower()
    if ext == ".eml":
        return _eml_text(path)

    from markitdown import StreamInfo
    from markitdown.converters import (
        DocxConverter,
        EpubConverter,
        OutlookMsgConverter,
        PptxConverter,
    )

    converter: Any = {
        ".docx": DocxConverter,
        ".pptx": PptxConverter,
        ".epub": EpubConverter,
        ".msg": OutlookMsgConverter,
    }[ext]()
    with path.open("rb") as fh:
        text = str(converter.convert(fh, StreamInfo(extension=ext, filename=path.name)).markdown)
    # Pictures come back as links to files that do not exist; keep the alt text.
    text = _MD_IMAGE.sub(r"\1", text)
    return _SLIDE_MARK.sub(r"[Slide \1]", text).strip()


def _html_text(html: str) -> str:
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "head"]):
        tag.decompose()
    return str(soup.get_text("\n", strip=True))


def _eml_text(path: Path) -> str:
    """Headers, body and attachment names of an RFC 822 message."""
    from email import message_from_bytes, policy
    from email.message import EmailMessage

    msg = message_from_bytes(path.read_bytes(), policy=policy.default)
    assert isinstance(msg, EmailMessage)  # what policy.default builds
    lines = [
        f"{name}: {msg[name]}" for name in ("From", "To", "Cc", "Date", "Subject") if msg[name]
    ]

    body = msg.get_body(preferencelist=("plain", "html"))
    text = ""
    if body is not None:
        try:
            text = str(body.get_content())
        except LookupError:  # a charset Python does not know
            payload = body.get_payload(decode=True)
            text = payload.decode("utf-8", "replace") if isinstance(payload, bytes) else ""
        if body.get_content_subtype() == "html":
            text = _html_text(text)

    names = [a.get_filename() for a in msg.iter_attachments()] if msg.is_multipart() else []
    attached = ", ".join(n for n in names if n)
    if attached:
        lines.append(f"Attachments: {attached}")
    return "\n".join(lines) + (f"\n\n{text.strip()}" if text.strip() else "")


def workbook_blocks(path: Path, block_chars: int) -> list[str]:
    """A workbook as blocks of about ``block_chars``, each readable on its own."""
    import openpyxl

    workbook = openpyxl.load_workbook(str(path), read_only=True, data_only=True)
    try:
        return [b for sheet in workbook.worksheets for b in _sheet_blocks(sheet, block_chars)]
    finally:
        workbook.close()


def _sheet_blocks(sheet: Any, block_chars: int) -> Iterator[str]:
    from olano.tools.media_tools import _markdown_table

    # One row past the cap tells whether anything was left out.
    scanned = [list(r) for r in sheet.iter_rows(max_row=MAX_INDEXED_ROWS + 1, values_only=True)]
    rows = [
        r for r in scanned[:MAX_INDEXED_ROWS] if any(v is not None and str(v).strip() for v in r)
    ]
    if not rows:
        return
    header, body = rows[0], rows[1:]
    if len(scanned) > MAX_INDEXED_ROWS:
        logger.warning("Sheet %r: rows after %d are not indexed", sheet.title, MAX_INDEXED_ROWS)
        body.append([f"(rows after {MAX_INDEXED_ROWS} are not indexed)"])

    base = len(sheet.title) + 20 + 2 * _row_chars(header)
    batch: list[list[object]] = []
    size = base
    for row in body:
        chars = _row_chars(row)
        if batch and size + chars > block_chars:
            yield f"Sheet: {sheet.title}\n{_markdown_table([header, *batch])}"
            batch, size = [], base
        batch.append(row)
        size += chars
    yield f"Sheet: {sheet.title}\n{_markdown_table([header, *batch])}"


def _row_chars(row: list[object]) -> int:
    return sum(len(str(v)) + 3 for v in row if v is not None) + 3 * row.count(None) + 2
