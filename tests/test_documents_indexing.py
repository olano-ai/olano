"""Office, EPUB and email files in the knowledge base and the document readers.

The files are real ones built here, and they go through the real converters.
Before ``olano/documents.py`` the loader fell through to "read it as text" for
all of these, so a Word file was indexed as the raw bytes of its zip container.
"""

from __future__ import annotations

import zipfile
from email.message import EmailMessage
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from olano.documents import MAX_INDEXED_ROWS, document_text, workbook_blocks
from olano.memory.rag_memory import RAGMemory, _load_documents
from olano.tools.media_tools import document_to_text


def _docx(path: Path) -> Path:
    import docx

    d = docx.Document()
    d.add_heading("Refund policy", 1)
    table = d.add_table(2, 2)
    for i, value in enumerate(["Plan", "Days", "Pro", "45"]):
        table.cell(i // 2, i % 2).text = value
    d.add_heading("Exceptions", 2)
    d.add_paragraph("Hardware is excluded.")
    d.save(str(path))
    return path


def _pptx(path: Path) -> Path:
    from pptx import Presentation
    from pptx.chart.data import CategoryChartData
    from pptx.enum.chart import XL_CHART_TYPE
    from pptx.util import Inches

    deck = Presentation()
    slide = deck.slides.add_slide(deck.slide_layouts[5])
    slide.shapes.title.text = "Q3 review"
    data = CategoryChartData()
    data.categories = ["APAC", "EMEA"]
    data.add_series("Revenue", (19.2, 21.4))
    box = (Inches(1), Inches(2), Inches(4), Inches(3))
    slide.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, *box, data)
    group = slide.shapes.add_group_shape()
    group.shapes.add_textbox(0, 0, Inches(2), Inches(1)).text_frame.text = "Churn fell to 2.1%"
    slide.notes_slide.notes_text_frame.text = "Mention the Osaka launch."
    deck.save(str(path))
    return path


def _xlsx(path: Path, rows: int = 200) -> Path:
    import openpyxl

    book = openpyxl.Workbook()
    sheet = book.active
    sheet.title = "Orders"
    sheet.append(["Order", "Customer", "Total"])
    for i in range(rows):
        sheet.append([f"SO-{1000 + i}", f"Customer {i}", i * 2])
    book.create_sheet("Notes").append(["Freight is billed separately"])
    book.save(path)
    return path


def _epub(path: Path) -> Path:
    opf = (
        '<package xmlns="http://www.idpf.org/2007/opf" version="3.0">'
        '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>Field manual</dc:title>'
        '</metadata><manifest><item id="b" href="two.xhtml"/><item id="a" href="one.xhtml"/>'
        '</manifest><spine><itemref idref="a"/><itemref idref="b"/></spine></package>'
    )
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("mimetype", "application/epub+zip")
        z.writestr(
            "META-INF/container.xml",
            '<container><rootfiles><rootfile full-path="OEBPS/c.opf"/></rootfiles></container>',
        )
        z.writestr("OEBPS/c.opf", opf)
        z.writestr("OEBPS/two.xhtml", "<html><body><p>Torque to 14 Nm.</p></body></html>")
        z.writestr("OEBPS/one.xhtml", "<html><body><p>Bleed the valve.</p></body></html>")
    return path


def _eml(path: Path, *, html_only: bool = False) -> Path:
    m = EmailMessage()
    m["From"], m["To"] = "Ana <ana@example.com>", "ops@example.com"
    m["Subject"] = "Renewal terms – 2027"
    if html_only:
        m.set_content("<style>p{color:red}</style><p>We accept <b>12%</b>.</p>", subtype="html")
    else:
        m.set_content("We accept the 12% discount.")
        m.add_attachment(
            b"PK\x00\x01" * 50, maintype="application", subtype="zip", filename="q.zip"
        )
    path.write_bytes(bytes(m))
    return path


def _indexed(path: Path) -> str:
    return "\n".join(d.page_content for d in _load_documents(path))


def test_word_keeps_headings_and_tables_in_place(tmp_path: Path) -> None:
    text = _indexed(_docx(tmp_path / "policy.docx"))
    order = [text.index(s) for s in ("# Refund policy", "| Pro | 45 |", "## Exceptions")]
    assert order == sorted(order)


def test_powerpoint_includes_charts_groups_and_notes(tmp_path: Path) -> None:
    text = _indexed(_pptx(tmp_path / "deck.pptx"))
    for part in ("[Slide 1]", "Q3 review", "| APAC | 19.2 |", "Churn fell", "Osaka launch"):
        assert part in text


def test_every_workbook_block_names_its_sheet_and_columns(tmp_path: Path) -> None:
    blocks = workbook_blocks(_xlsx(tmp_path / "orders.xlsx"), 1500)
    orders = [b for b in blocks if b.startswith("Sheet: Orders\n")]
    assert len(orders) > 1
    assert all("| Order | Customer | Total |" in b and len(b) <= 1500 for b in orders)
    joined = "\n".join(orders)
    assert all(joined.count(f"| SO-{1000 + i} |") == 1 for i in range(200))
    assert any("Freight is billed separately" in b for b in blocks)


def test_a_long_sheet_stops_at_the_cap_and_says_so(tmp_path: Path) -> None:
    text = "\n".join(workbook_blocks(_xlsx(tmp_path / "big.xlsx", MAX_INDEXED_ROWS + 50), 1500))
    # The header is row 1, so the last indexed order is the cap minus two.
    assert f"| SO-{1000 + MAX_INDEXED_ROWS - 2} |" in text
    assert f"| SO-{1000 + MAX_INDEXED_ROWS - 1} |" not in text
    assert f"rows after {MAX_INDEXED_ROWS} are not indexed" in text


def test_epub_reads_in_spine_order(tmp_path: Path) -> None:
    text = _indexed(_epub(tmp_path / "book.epub"))
    assert "Field manual" in text
    assert text.index("Bleed the valve") < text.index("Torque to 14 Nm")


def test_email_reads_as_a_message_not_as_mime_source(tmp_path: Path) -> None:
    text = _indexed(_eml(tmp_path / "renewal.eml"))
    assert "Subject: Renewal terms – 2027" in text
    assert "We accept the 12% discount." in text
    assert "Attachments: q.zip" in text
    assert "Content-Transfer-Encoding" not in text


def test_html_only_email_loses_its_markup(tmp_path: Path) -> None:
    text = document_text(_eml(tmp_path / "html.eml", html_only=True))
    assert "12%" in text
    assert "<" not in text.split("\n\n", 1)[1] and "color" not in text


@pytest.mark.parametrize(
    ("make", "name", "expected"),
    [(_epub, "book.epub", "Torque to 14 Nm"), (_eml, "mail.eml", "12% discount")],
)
def test_document_to_text_reads_the_new_formats(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, make, name: str, expected: str
) -> None:
    monkeypatch.setenv("LIONCLAW_WORKSPACE", str(tmp_path))
    make(tmp_path / name)
    assert expected in document_to_text.func(file_path=name)


@pytest.mark.parametrize(
    ("name", "data"),
    [
        ("broken.docx", b"PK\x03\x04 not a zip"),
        ("broken.msg", b"not an outlook file"),
        ("old.doc", b"\xd0\xcf\x11\xe0junk"),
        ("letter.rtf", rb"{\rtf1 hello}"),
        ("broken.pdf", b"%PDF-1.7 truncated"),
        ("table.parquet", b"PAR1\x00\x00\x01"),
    ],
)
def test_unreadable_files_are_refused_not_indexed_as_bytes(
    tmp_path: Path, name: str, data: bytes
) -> None:
    (tmp_path / name).write_bytes(data)
    with pytest.raises(ValueError, match="annot"):
        _load_documents(tmp_path / name)


def test_latin1_text_is_still_text(tmp_path: Path) -> None:
    (tmp_path / "notes.txt").write_bytes("café policy".encode("latin-1"))
    assert "policy" in _indexed(tmp_path / "notes.txt")


def test_files_indexed_as_bytes_by_an_older_release_are_read_again(tmp_path: Path) -> None:
    """The bytes did not change, so only the reader version can trigger it."""
    import hashlib

    good, bad = _docx(tmp_path / "policy.docx"), tmp_path / "old.doc"
    bad.write_bytes(b"\xd0\xcf\x11\xe0junk")
    store = MagicMock()
    store.get.return_value = {"ids": ["stale"]}
    with patch.object(RAGMemory, "_init_store", return_value=store):
        rag = RAGMemory(persist_dir=tmp_path / "rag")
        for p in (good, bad):
            rag._hash_index[str(p.resolve())] = hashlib.md5(p.read_bytes()).hexdigest()
        assert rag.ingest_file(good) > 0
        with pytest.raises(ValueError):
            rag.ingest_file(bad)
        assert rag.ingest_file(good) == 0
    assert store.delete.call_count == 2
    assert str(bad.resolve()) not in rag._hash_index


def test_markitdown_front_door_is_not_used(tmp_path: Path) -> None:
    """``MarkItDown()`` loads a model and can fetch URLs; only converters run."""
    with patch("markitdown.MarkItDown", side_effect=AssertionError("must not be built")):
        assert "Refund policy" in document_text(_docx(tmp_path / "policy.docx"))


def test_importing_the_loader_does_not_import_markitdown() -> None:
    import subprocess
    import sys

    code = (
        "import sys, olano.memory.rag_memory, olano.documents; print('markitdown' in sys.modules)"
    )
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert out.stdout.strip().endswith("False")
