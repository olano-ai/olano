"""Hollin Court, a small block of flats: the team in the documents video.

The video is about the knowledge base reading office files: Word, PowerPoint, Excel, EPUB and email are
turned into text (with MarkItDown, MIT, by Microsoft, not made by Olano) and indexed on the machine that
runs Olano. Corwin, the building's agent, is given five files and then asked about a broken boiler.

What is real in the take: the five files are written at the start in their real formats (a made-up
building), and every ``kb_add_file`` and ``kb_search`` is the product's own tool. The answer is put
together from the passages the search returned; it stops the take if a fact is not in them.

Needs a runtime that reads these formats (olano-ai/olano pull request 148).
"""

from __future__ import annotations

import io
import os
import re
import zipfile
from pathlib import Path
from typing import Any

from teams.memory import _kb

AGENT = "corwin"
FOLDER = "files"
KB_TOOLS = ["kb_add_file", "kb_add_text", "kb_search", "kb_list", "kb_remove"]
NAMES = [
    "lease.docx",
    "house-rules.pptx",
    "service-costs.xlsx",
    "boiler-contract.eml",
    "heating-manual.epub",
]


def _docx() -> bytes:
    from docx import Document

    doc = Document()
    doc.add_heading("Hollin Court: standard lease", 0)
    doc.add_heading("Repairs", 1)
    doc.add_paragraph(
        "The landlord pays for repairs to the boiler, the heating and the pipes. The tenant pays only "
        "if the tenant caused the damage. Report a broken boiler on the day it stops working."
    )
    doc.add_heading("Rent", 1)
    doc.add_paragraph("Rent is due on the first day of each month, by bank transfer.")
    doc.add_heading("Notice", 1)
    doc.add_paragraph("Either side may end the lease with two months of written notice.")
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


def _pptx() -> bytes:
    from pptx import Presentation

    deck = Presentation()
    for title, body in (
        ("Welcome to Hollin Court", "Six flats, one garden, one laundry room."),
        (
            "Bins",
            "Paper goes out on Tuesday evening. Glass goes out on the first Thursday of the month.",
        ),
        ("Quiet hours", "From ten in the evening until seven in the morning."),
    ):
        slide = deck.slides.add_slide(deck.slide_layouts[1])
        slide.shapes.title.text = title
        slide.placeholders[1].text = body
    out = io.BytesIO()
    deck.save(out)
    return out.getvalue()


def _xlsx() -> bytes:
    from openpyxl import Workbook

    book = Workbook()
    sheet = book.active
    sheet.title = "Service costs 2026"
    for row in (
        ["Item", "Cost per year"],
        ["Garden care", 960],
        ["Stair cleaning", 1380],
        ["Lift inspection", 540],
        ["Building insurance", 2150],
    ):
        sheet.append(row)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def _eml() -> str:
    return (
        "From: Priya Lindqvist <service@tamarheating.example>\n"
        "To: office@hollincourt.example\n"
        "Subject: Your boiler service contract\n"
        "Date: Mon, 07 Sep 2026 09:12:00 +0000\n"
        "MIME-Version: 1.0\n"
        "Content-Type: text/plain; charset=utf-8\n\n"
        "Hello,\n\n"
        "Your contract covers all six boilers at Hollin Court until 31 August 2027. "
        "For a broken boiler, call our emergency line on 555-0142, day or night. "
        "We come within 24 hours, and the visit is included in the contract.\n\n"
        "Priya Lindqvist\nTamar Heating\n"
    )


def _epub() -> bytes:
    page = (
        '<?xml version="1.0" encoding="utf-8"?><html xmlns="http://www.w3.org/1999/xhtml">'
        "<head><title>Heating manual</title></head><body><h1>Heating manual</h1>"
        "<h2>Radiators</h2><p>If a radiator is cold at the top, let the air out with the radiator key.</p>"
        "<h2>Thermostat</h2><p>Hold the round button for three seconds to set the night temperature.</p>"
        "</body></html>"
    )
    opf = (
        '<?xml version="1.0"?><package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="id">'
        '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:identifier id="id">hollin-heating</dc:identifier>'
        "<dc:title>Heating manual</dc:title><dc:language>en</dc:language></metadata>"
        '<manifest><item id="p" href="page.xhtml" media-type="application/xhtml+xml"/></manifest>'
        '<spine><itemref idref="p"/></spine></package>'
    )
    container = (
        '<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
        '<rootfiles><rootfile full-path="book.opf" media-type="application/oebps-package+xml"/></rootfiles></container>'
    )
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as book:
        book.writestr("mimetype", "application/epub+zip", zipfile.ZIP_STORED)
        book.writestr("META-INF/container.xml", container)
        book.writestr("book.opf", opf)
        book.writestr("page.xhtml", page)
    return out.getvalue()


def _root() -> Path:
    return Path(os.environ["LIONCLAW_HOME"]) / "agents" / AGENT / "workspace"


def _add(name: str) -> dict[str, Any]:
    def run(ctx: dict[str, Any]) -> str:
        from olano.tools import knowledge_tools as kt

        out = str(kt.kb_add_file.invoke({"path": str(_root() / FOLDER / name)}))
        if out.startswith("Error") or "no text" in out.lower():
            raise RuntimeError(out)
        return out

    return {"tool": "kb_add_file", "args": {"path": f"{FOLDER}/{name}"}, "result": run, "took": 0.5}


QUERIES = {
    "who": "Who to call for a broken boiler, and how soon do they come?",
    "pays": "Who pays for boiler repairs, landlord or tenant?",
}


def _search(key: str) -> dict[str, Any]:
    args = {"query": QUERIES[key], "k": 3}

    def run(ctx: dict[str, Any]) -> str:
        from olano.tools import knowledge_tools as kt

        ctx[key] = str(kt.kb_search.invoke(args))
        return ctx[key]

    return {"tool": "kb_search", "args": args, "result": run, "took": 0.6}


def _passage(out: str, name: str) -> str:
    for hit in re.split(r"\n(?=\[\d+\])", out):
        if name in hit:
            return " ".join(hit.split())
    raise RuntimeError(f"{name} is not among the results:\n{out}")


def _fact(pattern: str, passage: str) -> str:
    found = re.search(pattern, passage)
    if not found:
        raise RuntimeError(f"{pattern!r} not found in: {passage}")
    return found.group(1)


def _answer(ctx: dict[str, Any]) -> str:
    mail = _passage(ctx["who"], "boiler-contract.eml")
    lease = _passage(ctx["pays"], "lease.docx")
    phone = _fact(r"emergency line on ([\d-]+)", mail)
    hours = _fact(r"come within (\d+ hours)", mail)
    until = _fact(r"until (\d+ \w+ \d{4})", mail)
    payer = _fact(r"The (landlord) pays for repairs to the boiler", lease)
    return (
        f"Call Tamar Heating's emergency line on **{phone}**, day or night. They come within **{hours}**, "
        f"and the visit is included in the contract, which runs until {until}.\n\n"
        f"The tenant doesn't pay: the lease says the {payer} covers boiler repairs, unless the tenant "
        "caused the damage.\n\n"
        "From **boiler-contract.eml** and **lease.docx**."
    )


def after_seed(
    home: Path | None = None, runtime_url: str = "", gateway: Any = None, **_: object
) -> None:
    import json

    from olano.memory.rag_memory import RAGMemory
    from olano.tools import knowledge_tools as kt

    cfg_path = _root().parent / "agent.json5"
    entry = json.loads(cfg_path.read_text(encoding="utf-8"))
    entry["tools"] = KB_TOOLS
    cfg_path.write_text(json.dumps(entry, indent=2, ensure_ascii=False), encoding="utf-8")
    if gateway is not None:
        gateway._runners[AGENT].config.tools = list(KB_TOOLS)
    # An empty index: the take fills it. Loading the embedding model happens off camera.
    rag = RAGMemory(persist_dir=_root() / "rag", collection_name="knowledgebase")
    kt.set_rag(rag)
    rag.ingest_text("warm up", source_id="warm-up", collection="scratch")


TEAM = {
    "default_agent": AGENT,
    "agents": [
        {
            "name": AGENT,
            "emoji": "🏠",
            "description": "Answers questions about the building.",
            "title": "Building office",
            "manager": None,
        }
    ],
    "files": {
        AGENT: {
            "AGENTS.md": "# corwin\n\nBuilding office at Hollin Court.\n",
            f"{FOLDER}/lease.docx": _docx(),
            f"{FOLDER}/house-rules.pptx": _pptx(),
            f"{FOLDER}/service-costs.xlsx": _xlsx(),
            f"{FOLDER}/boiler-contract.eml": _eml(),
            f"{FOLDER}/heating-manual.epub": _epub(),
        }
    },
    "turns": {
        AGENT: [
            {"match": "kb_", "steps": [{"text": _kb, "wps": 4000}]},
            {
                "match": "boiler",
                "steps": [
                    {"wait": 0.6},
                    _search("who"),
                    _search("pays"),
                    {"text": _answer, "wps": 16},
                ],
            },
            {
                "steps": [
                    {"wait": 0.5},
                    *[_add(name) for name in NAMES],
                    {
                        "text": "All five are in the knowledge base: the lease, the house rules, the service "
                        "costs, the boiler contract and the heating manual. Ask me anything about them.",
                        "wps": 16,
                    },
                ]
            },
        ]
    },
}
