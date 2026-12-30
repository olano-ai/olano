"""Larkfield Toys, a toy wholesaler: the team in the dataquery video.

The video is about ``data_query``, Olano's read-only SQL tool over CSV, Excel, Parquet and JSON files
(built on DuckDB, MIT, not made by Olano). Tally is asked which regions missed their yearly target; the
orders are in a CSV with tens of thousands of rows and the targets in an Excel sheet.

What is real in the take: both files are written at the start (a made-up shop, the same numbers every
time) and every step runs the product's own tool: ``data_query`` to describe the tables, to join them,
and to save the chart's data, then the ``charts`` skill's script and ``render_html_image`` for the
picture. The reply is built from the rows that came back.

Needs a runtime with ``data_query`` (olano-ai/olano pull request 147).
"""

from __future__ import annotations

import csv
import io
import json
import random
import re
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Any

AGENT = "tally"
FILES = ["uploads/orders.csv", "uploads/targets.xlsx"]
SHARE = {"North": 0.24, "South": 0.17, "East": 0.22, "West": 0.14, "Central": 0.23}
TARGET = {"North": 580000, "South": 450000, "East": 530000, "West": 370000, "Central": 540000}
ROWS = 48210
CHART = "reports/targets-by-region"

SQL = """SELECT t.region, t.target, round(sum(o.quantity * o.unit_price)) AS sales,
       round(sum(o.quantity * o.unit_price)) - t.target AS gap
FROM orders o JOIN targets t USING (region)
GROUP BY t.region, t.target ORDER BY gap"""
CHART_SQL = """SELECT t.region, round(sum(o.quantity * o.unit_price)) AS "Sales", t.target AS "Target"
FROM orders o JOIN targets t USING (region)
GROUP BY t.region, t.target ORDER BY 2 DESC"""


def _orders() -> str:
    rng = random.Random(20261230)
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["order_id", "date", "region", "product", "quantity", "unit_price"])
    toys = [
        ("Wooden train", 24.5),
        ("Kite", 11.9),
        ("Puzzle, 500 pieces", 14.0),
        ("Plush fox", 9.75),
    ]
    regions, weights = list(SHARE), list(SHARE.values())
    for i in range(ROWS):
        toy, price = rng.choice(toys)
        day = date(2026, 1, 2) + timedelta(days=rng.randrange(360))
        writer.writerow(
            [
                100001 + i,
                day.isoformat(),
                rng.choices(regions, weights)[0],
                toy,
                rng.randint(1, 6),
                price,
            ]
        )
    return out.getvalue()


def _targets() -> bytes:
    from openpyxl import Workbook

    book = Workbook()
    sheet = book.active
    sheet.title = "targets"
    sheet.append(["region", "target"])
    for region, target in TARGET.items():
        sheet.append([region, target])
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def _root(ctx: dict[str, Any]) -> Path:
    import os

    return Path(os.environ["LIONCLAW_HOME"]) / "agents" / AGENT / "workspace"


def _run(tool: Any, ctx: dict[str, Any], args: dict[str, Any]) -> str:
    """The product's own tool, in the agent's workspace."""
    from olano.security.request_context import push_request_context
    from olano.tools._credentials import agent_runtime_context

    with (
        agent_runtime_context(AGENT, {}),
        push_request_context(metadata={"workspace_root": str(_root(ctx))}),
    ):
        out = str(tool.invoke(args))
    if out.startswith("Error") or "[blocked]" in out:
        raise RuntimeError(out)
    return out


def _query(args: dict[str, Any], key: str) -> dict[str, Any]:
    def run(ctx: dict[str, Any]) -> str:
        from olano.tools.data_tools import data_query

        ctx[key] = _run(data_query, ctx, args)
        return ctx[key]

    return {"tool": "data_query", "args": args, "result": run, "took": 0.4}


STORY = {
    "type": "grouped_bar",
    "title": "Two regions missed their target",
    "value_format": {"kind": "currency", "currency": "USD", "decimals": 0, "compact": True},
}


def _story(ctx: dict[str, Any]) -> str:
    """The chart's type and title, set in the saved recipe; its numbers are not touched."""
    path = _root(ctx) / f"{CHART}.chart.json"
    path.write_text(json.dumps({**json.loads(path.read_text()), **STORY}, indent=1))
    return f"Updated file {CHART}.chart.json"


def _draw(ctx: dict[str, Any]) -> str:
    """The charts skill's own script turns the saved recipe into a page."""
    import olano

    script = Path(olano.__file__).parent / "skills" / "built_in" / "charts" / "scripts" / "chart.py"
    done = subprocess.run(
        [
            sys.executable,
            str(script),
            "render",
            f"{CHART}.chart.json",
            "--theme",
            "clean",
            "--size",
            "1200x675",
        ]
        + ["--out", f"{CHART}.html"],
        cwd=_root(ctx),
        capture_output=True,
        text=True,
        check=False,
    )
    if done.returncode:
        raise RuntimeError(done.stdout + done.stderr)
    return done.stdout or "ok"


IMAGE = {
    "html": f"{CHART}.html",
    "width": 1200,
    "height": 675,
    "save_path": f"{CHART}.png",
    "wait_for": ".render-done",
}


def _image(ctx: dict[str, Any]) -> str:
    from olano.tools.render_tools import render_html_image

    return _run(render_html_image, ctx, IMAGE)


def _rows(out: str) -> list[tuple[str, float, float, float]]:
    rows = []
    for region in TARGET:
        line = next((x for x in out.splitlines() if re.search(rf"\b{region}\b", x)), "")
        nums = [float(n.replace(",", "")) for n in re.findall(r"-?\d[\d,]*(?:\.\d+)?", line)]
        if len(nums) != 3:
            raise RuntimeError(f"no row for {region} in:\n{out}")
        rows.append((region, *nums))
    return sorted(rows, key=lambda r: r[3])


def _reply(ctx: dict[str, Any]) -> str:
    rows = _rows(ctx["join"])
    missed = [r for r in rows if r[3] < 0]
    if len(missed) != 2:
        raise RuntimeError(f"expected two regions under target: {rows}")
    names = " and ".join(f"**{r[0]}**" for r in missed)
    table = "\n".join(
        f"| {r} | ${s:,.0f} | ${t:,.0f} | {'-' if g < 0 else '+'}${abs(g):,.0f} |"
        for r, t, s, g in rows
    )
    return (
        f"{names} missed the target. I counted all {ROWS:,} orders.\n\n"
        f"| Region | Sales | Target | Gap |\n|---|---:|---:|---:|\n{table}\n\n"
        f"Saved: {CHART}.png"
    )


TEAM = {
    "default_agent": AGENT,
    "agents": [
        {
            "name": AGENT,
            "emoji": "🧮",
            "description": "Answers questions about the numbers.",
            "title": "Sales analyst",
            "manager": None,
        }
    ],
    "files": {
        AGENT: {
            "AGENTS.md": "# tally\n\nSales analyst at Larkfield Toys.\n",
            "uploads/orders.csv": _orders(),
            "uploads/targets.xlsx": _targets(),
        }
    },
    "turns": {
        AGENT: [
            {
                "steps": [
                    {"wait": 0.4},
                    _query({"files": FILES}, "tables"),
                    {"wait": 3.0},
                    _query({"files": FILES, "sql": SQL}, "join"),
                    {"wait": 1.5},
                    _query(
                        {"files": FILES, "sql": CHART_SQL, "save_path": f"{CHART}.chart.json"},
                        "saved",
                    ),
                    {
                        "tool": "edit_file",
                        "args": {"file_path": f"{CHART}.chart.json", "new_string": STORY["title"]},
                        "result": _story,
                        "took": 0.3,
                    },
                    {
                        "tool": "execute",
                        "args": {
                            "command": f"python3 chart.py render {CHART}.chart.json --theme clean"
                        },
                        "result": _draw,
                        "took": 0.3,
                    },
                    {"tool": "render_html_image", "args": IMAGE, "result": _image, "took": 0.3},
                    {"text": _reply, "wps": 22},
                ]
            }
        ]
    },
}
