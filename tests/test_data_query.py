"""``data_query``: real files through the real worker process, nothing mocked."""

from __future__ import annotations

import datetime as dt
import gzip
import json
import subprocess
import sys
from pathlib import Path

import pytest
from openpyxl import Workbook

from olano.security.request_context import push_request_context
from olano.tools import data_tools
from olano.tools.data_tools import data_query

SALES = (
    "order_id,region,ordered_on,amount\n"
    "1,SG,2026-01-03,100.50\n"
    "2,US,2026-01-09,200\n"
    "3,SG,2026-02-01,50\n"
    "4,,2026-02-02,25\n"
)
CHART = Path(__file__).parents[1] / "olano/skills/built_in/charts/scripts/chart.py"


@pytest.fixture
def ws(tmp_path: Path):
    root = tmp_path / "ws"
    (root / "uploads").mkdir(parents=True)
    (root / "uploads" / "sales.csv").write_text(SALES)
    with push_request_context(metadata={"workspace_root": str(root)}):
        yield root


def run(files, sql="", **kw) -> str:
    return data_query.func(files=files if isinstance(files, list) else [files], sql=sql, **kw)


def book(path: Path, **sheets) -> None:
    wb = Workbook()
    wb.remove(wb.active)
    for name, rows in sheets.items():
        ws = wb.create_sheet(name)
        for row in rows:
            ws.append(row)
    wb.save(path)


# ── Reading ──────────────────────────────────────────────────────────────────


def test_an_empty_query_describes_the_file(ws):
    out = run("uploads/sales.csv")
    assert "Table `sales` from sales.csv: 4 rows, 4 columns" in out
    assert "| ordered_on | DATE | 2026-01-03 | 2026-02-02 |" in out
    assert "First rows:" in out


def test_totals_cover_every_row(ws):
    rows = "".join(f"{i},{i % 3}\n" for i in range(30_000))
    (ws / "uploads/big.csv").write_text("n,g\n" + rows)
    out = run("uploads/big.csv", "SELECT count(*) AS c, sum(n) AS s FROM big")
    assert f"| 30000 | {sum(range(30_000))} |" in out
    assert "1 row, complete." in out


def test_files_of_different_formats_join(ws):
    book(ws / "uploads/targets.xlsx", Q1=[["region", "target"], ["SG", 120], ["US", 300]])
    out = run(
        ["uploads/sales.csv", "/workspace/uploads/targets.xlsx"],
        "SELECT s.region, sum(amount) AS total, any_value(target) AS target "
        "FROM sales s JOIN targets t USING (region) GROUP BY 1 ORDER BY 1",
    )
    assert "| SG | 150.5 | 120 |" in out and "| US | 200.0 | 300 |" in out


def test_parquet_json_lines_and_gzip(ws):
    import duckdb

    duckdb.sql(f"COPY (SELECT 7 AS a) TO '{ws}/uploads/p.parquet' (FORMAT parquet)")
    (ws / "uploads/l.jsonl").write_text('{"a": 1}\n{"a": 2}\n')
    (ws / "uploads/z.csv.gz").write_bytes(gzip.compress(b"a\n5\n6\n"))
    out = run(
        ["uploads/p.parquet", "uploads/l.jsonl", "uploads/z.csv.gz"],
        "SELECT (SELECT sum(a) FROM p) p, (SELECT sum(a) FROM l) l, (SELECT sum(a) FROM z) z",
    )
    assert "| 7 | 3 | 11 |" in out


def test_truncated_results_say_so(ws):
    out = run("uploads/sales.csv", "SELECT order_id FROM sales", max_rows=2)
    assert "First 2 rows only; there are more." in out


def test_a_sql_error_brings_the_schema(ws):
    out = run("uploads/sales.csv", "SELECT nope FROM sales")
    assert out.startswith("[tool-error] data_query:")
    assert 'sales("order_id" BIGINT, "region" VARCHAR' in out


def test_awkward_names(ws):
    for name in ("order.csv", "2026 [final]*.csv", "ORDER.tsv"):
        (ws / "uploads" / name).write_text("a\tb\n1\t2\n")
    out = run([f"uploads/{n}" for n in ("order.csv", "2026 [final]*.csv", "ORDER.tsv")])
    for table in ("order_data", "t_2026_final", "order_data_2"):
        assert f"Table `{table}`" in out


def test_values_a_reader_could_get_wrong_are_kept_or_named(ws):
    (ws / "uploads/z.csv").write_text("zip,day\n00123,03/04/2026\n04567,25/04/2026\n")
    out = run("uploads/z.csv", "SELECT zip, day FROM z")
    assert "| 00123 | 2026-04-03 |" in out
    assert "Dates in z.csv were read with the format %d/%m/%Y." in out


def test_latin1_csv_is_read_and_noted(ws):
    (ws / "uploads/l.csv").write_bytes("name,n\ncafé,1\n".encode("latin-1"))
    out = run("uploads/l.csv", "FROM l")
    assert "| café | 1 |" in out and "Latin-1" in out


# ── Excel ────────────────────────────────────────────────────────────────────


def test_excel_types_title_rows_and_sheets(ws):
    book(
        ws / "uploads/book.xlsx",
        Sales=[
            ["Quarterly report"],
            [],
            ["Code", "When", "Units", "Price", "Code"],
            ["00123", dt.datetime(2026, 1, 2), 3, 1.5, "x"],
            ["00456", dt.datetime(2026, 1, 3), 4, "#N/A", None],
        ],
        Empty=[],
        Notes=[["k", "v"], ["a", 1]],
    )
    out = run("uploads/book.xlsx")
    assert "Table `book_sales` from book.xlsx, sheet 'Sales': 2 rows, 5 columns" in out
    assert "| Code | VARCHAR | 00123 |" in out
    assert "| When | DATE |" in out and "| Units | BIGINT |" in out and "| Price | DOUBLE |" in out
    assert "| Code_2 | VARCHAR |" in out
    assert "column names were taken from row 3" in out
    assert "1 cells hold an Excel error" in out
    assert "sheet 'Empty' is empty and was skipped" in out
    assert "Table `book_notes`" in out


def test_uncalculated_formulas_are_reported_not_summed_as_nothing(ws):
    book(ws / "uploads/f.xlsx", S=[["a", "double"], [1, "=A2*2"], [2, "=A3*2"]])
    assert "formulas with no saved result" in run("uploads/f.xlsx", "SELECT sum(a) FROM f")


# ── Read-only, and nothing but the named files ───────────────────────────────


@pytest.mark.parametrize(
    "sql",
    [
        # Typed SELECT by DuckDB's own parser, and it overwrites a readable file.
        "WITH x AS (COPY (SELECT 1) TO '{src}' (USE_TMP_FILE false)) SELECT * FROM x",
        "EXPLAIN ANALYZE COPY (SELECT 1) TO '{src}' (USE_TMP_FILE false)",
        "COPY sales TO '{src}' (USE_TMP_FILE false)",
        "COPY sales TO '{root}/new.csv'",
        "DELETE FROM sales",
        "DROP TABLE sales",
        "SELECT * FROM read_csv('{src}')",
        "SELECT * FROM read_text('/etc/passwd')",
        "SELECT * FROM glob('/etc/*')",
        "SELECT * FROM 'https://example.com/a.csv'",
        "ATTACH '{root}/x.db' AS x",
        "INSTALL httpfs",
        "LOAD httpfs",
        "SET enable_external_access = true",
        "RESET lock_configuration",
    ],
)
def test_sql_cannot_write_or_reach_other_files(ws, sql):
    src = ws / "uploads/sales.csv"
    before = sorted(p for p in ws.rglob("*") if ".olano" not in p.parts)
    out = run("uploads/sales.csv", sql.format(src=src, root=ws))
    assert out.startswith("[tool-error] data_query:"), out
    assert src.read_text() == SALES
    assert sorted(p for p in ws.rglob("*") if ".olano" not in p.parts) == before


def test_files_outside_the_workspace_are_refused(ws, tmp_path):
    outside = tmp_path / "secret.csv"
    outside.write_text("a\n1\n")
    (ws / "uploads/link.csv").symlink_to(outside)
    for name in (str(outside), "../secret.csv", "uploads/link.csv"):
        assert "outside this agent's workspace" in run(name)


def test_the_worker_gets_no_credentials(ws, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-secret")
    seen = {}
    real = subprocess.run

    def spy(*args, **kw):
        seen.update(kw["env"])
        return real(*args, **kw)

    monkeypatch.setattr(data_tools.subprocess, "run", spy)
    assert "complete" in run("uploads/sales.csv", "SELECT 1")
    assert set(seen) <= {"PATH", "HOME", "LANG", "TZ"}


def test_a_runaway_query_is_stopped(ws, monkeypatch):
    monkeypatch.setattr(data_tools, "_TIMEOUT_SECONDS", 3)
    out = run("uploads/sales.csv", "SELECT count(*) FROM range(10000000000) a, range(1000) b")
    assert "stopped after 3 seconds" in out


def test_a_query_that_outgrows_its_limits_gets_usable_advice(ws):
    out = run(
        "uploads/sales.csv",
        "SELECT len(list(repeat(md5(i::VARCHAR), 100))) FROM range(3000000) t(i)",
    )
    assert "more memory or temporary disk" in out and "PRAGMA" not in out


def test_unsupported_and_oversized_files(ws, monkeypatch):
    (ws / "uploads/old.xls").write_bytes(b"x")
    assert "not a data file this tool reads" in run("uploads/old.xls")
    assert "file not found" in run("uploads/none.csv")
    monkeypatch.setattr(data_tools, "_MAX_TOTAL_BYTES", 10)
    assert "the limit is 10 B" in run("uploads/sales.csv")


# ── Saving, and the charts skill ─────────────────────────────────────────────


def test_save_csv_and_json_hold_the_full_result(ws):
    sql = (
        "SELECT order_id, region, ordered_on, amount::DECIMAL(10,2) AS amount FROM sales ORDER BY 1"
    )
    out = run("uploads/sales.csv", sql, save_path="scratch/r.csv", max_rows=1)
    assert f"Wrote 4 rows to {ws}/scratch/r.csv" in out
    assert (ws / "scratch/r.csv").read_text().splitlines()[1] == "1,SG,2026-01-03,100.50"
    run("uploads/sales.csv", sql, save_path="scratch/r.json")
    rows = json.loads((ws / "scratch/r.json").read_text())
    assert rows[0] == {"order_id": 1, "region": "SG", "ordered_on": "2026-01-03", "amount": 100.5}
    assert rows[3]["region"] is None


def test_save_never_replaces_a_file(ws, tmp_path):
    for target in ("uploads/sales.csv", "scratch/a.csv"):
        run("uploads/sales.csv", "SELECT 1", save_path=target)
        assert "never overwritten" in run("uploads/sales.csv", "SELECT 1", save_path=target)
    assert (ws / "uploads/sales.csv").read_text() == SALES
    out = run("uploads/sales.csv", "SELECT 1", save_path=str(tmp_path / "x.csv"))
    assert "cannot be saved there" in out and not (tmp_path / "x.csv").exists()


def test_chart_json_renders_with_the_charts_skill(ws):
    out = run(
        "uploads/sales.csv",
        "SELECT region, sum(amount) AS Revenue FROM sales GROUP BY 1 ORDER BY 2 DESC",
        save_path="scratch/rev.chart.json",
    )
    assert "`charts` recipe" in out
    path = ws / "scratch/rev.chart.json"
    spec = json.loads(path.read_text())
    assert spec["categories"] == ["US", "SG", "Unspecified"]
    assert spec["series"] == [{"name": "Revenue", "values": [200.0, 150.5, 25.0]}]
    spec["title"] = "The US leads"
    path.write_text(json.dumps(spec))
    html = ws / "rev.html"
    proc = subprocess.run(
        [sys.executable, str(CHART), "render", str(path), "--out", str(html)],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr + proc.stdout
    assert "The US leads" in html.read_text()


@pytest.mark.parametrize(
    ("sql", "why"),
    [
        ("SELECT region, amount FROM sales", "must not repeat"),
        ("SELECT order_id, region FROM sales", "not numeric"),
        ("SELECT order_id FROM sales", "at least two columns"),
        ("SELECT i, i FROM range(600) t(i)", "too many for one chart"),
    ],
)
def test_chart_json_refuses_what_cannot_be_charted(ws, sql, why):
    assert why in run("uploads/sales.csv", sql, save_path="scratch/c.chart.json")
    assert not (ws / "scratch").exists()


# ── Wiring ───────────────────────────────────────────────────────────────────


def test_every_agent_has_it_and_the_runtime_never_imports_duckdb():
    code = (
        "import sys\n"
        "from olano.config.agent_config import AgentConfig\n"
        "from olano.tools.registry import resolve_tools\n"
        "assert 'data_query' in AgentConfig(name='a').tools\n"
        "assert [t.name for t in resolve_tools(['data_query'])] == ['data_query']\n"
        "assert not {'duckdb', 'openpyxl'} & set(sys.modules)\n"
    )
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr


async def test_an_agent_turn_uses_it_end_to_end(ws, monkeypatch):
    """A real agent graph: the model's next prompt holds the computed answer."""
    from langchain_core.messages import ToolMessage

    from olano.config.agent_config import AgentConfig, MemoryConfig
    from olano.config.backend_config import FilesystemBackendConfig
    from olano.core.builder import build_agent_async
    from olano.core.runner import AgentRunner
    from olano.models import fake

    sql = "SELECT region, sum(amount) AS total FROM sales GROUP BY 1 ORDER BY 2 DESC"
    steps = [
        {"tool": "data_query", "args": {"files": ["uploads/sales.csv"], "sql": sql}},
        {"text": "done"},
    ]
    monkeypatch.setenv("LIONCLAW_FAKE_MODEL_SCRIPT", json.dumps(steps))
    seen: list[list] = []
    original = fake.FakeChatModel._next_step

    def spy(self, messages):
        seen.append(list(messages))
        return original(self, messages)

    monkeypatch.setattr(fake.FakeChatModel, "_next_step", spy)
    config = AgentConfig(
        name="analyst",
        model="fake:instant",
        system_prompt="You answer questions about data.",
        workspace=str(ws),
        memory=MemoryConfig(markdown=True, rag=False, self_learning=False),
        backend=FilesystemBackendConfig(root_dir=str(ws), virtual_mode=False),
    )
    runner = AgentRunner(await build_agent_async(config), config)
    async for _ in runner.astream_events("Which region sold most?", thread_id="data-e2e"):
        pass
    (result,) = [m for m in seen[-1] if isinstance(m, ToolMessage)]
    assert result.status != "error"
    assert "| US | 200.0 |" in str(result.content)
    assert "4 rows" not in str(result.content) and "3 rows, complete." in str(result.content)
