"""``data_query``: read-only SQL over data files in the workspace (DuckDB).

``document_to_text`` shows an agent the first rows of a spreadsheet; this
answers questions about all of them. Totals, joins between two uploads and "top
ten by month" are computed by a database engine, not by a model adding up a
table it can partly see, and not by a script the agent must first write (an
agent without a shell has no other way at all).

Everything that touches DuckDB runs in a short-lived child process,
``_data_query_worker.py``, which holds the isolation argument. This module
resolves and checks the paths, starts the worker and formats its answer.

The worker is started directly rather than through ``sandboxed_run``: that seam
is for commands an agent composes, while this is one fixed script of ours whose
only agent-supplied input is SQL, evaluated by an engine with no file, network
or extension access. The sandbox image has no DuckDB, and an agent with no
sandbox still needs the tool. The child gets no credentials (a bare
environment, ``-I``).
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from typing import Annotated, Any

from langchain_core.tools import tool

from olano.security.tool_metadata import tool_metadata
from olano.tools._toolkit import make_toolkit_api
from olano.uploads import human_size

logger = logging.getLogger(__name__)

_WORKER = Path(__file__).with_name("_data_query_worker.py")
_TIMEOUT_SECONDS = 90
_MAX_FILES = 20
_MAX_TOTAL_BYTES = 500 * 1024 * 1024
_MAX_EXCEL_BYTES = 50 * 1024 * 1024
_MAX_ROWS = 500
_MAX_CELL_CHARS = 200
_MAX_OUTPUT_CHARS = 20_000

# Each worker may use ~0.5 GB; a burst of parallel tool calls waits its turn.
_SLOTS = threading.BoundedSemaphore(2)

_KINDS = {
    ".csv": "csv",
    ".tsv": "csv",
    ".txt": "csv",
    ".json": "json",
    ".jsonl": "json",
    ".ndjson": "json",
    ".parquet": "parquet",
    ".pq": "parquet",
    ".xlsx": "excel",
    ".xlsm": "excel",
}
_SUPPORTED = ".csv, .tsv, .txt, .json, .jsonl, .ndjson (also .gz), .parquet, .xlsx, .xlsm"


def _split_suffix(path: Path) -> tuple[str, bool]:
    """``(data suffix, gzipped)``: ``sales.csv.gz`` is a gzipped ``.csv``."""
    suffix = path.suffix.lower()
    if suffix == ".gz":
        return Path(path.stem).suffix.lower(), True
    return suffix, False


def _absolute(raw: str, root: Path) -> Path:
    text = raw.strip().removeprefix("file://")
    # The sandbox's alias for the same folder.
    if text == "/workspace" or text.startswith("/workspace/"):
        text = text[len("/workspace") :].lstrip("/")
    path = Path(text).expanduser()
    return path if path.is_absolute() else root / path


def _save_format(path: Path) -> str:
    name = path.name.lower()
    if name.endswith(".chart.json"):
        return "chart"
    return {".csv": "csv", ".json": "json"}.get(path.suffix.lower(), "")


def _table(grid: dict[str, Any]) -> str:
    def cell(value: str | None) -> str:
        text = "" if value is None else " ".join(value.split())
        if len(text) > _MAX_CELL_CHARS:
            text = text[: _MAX_CELL_CHARS - 1] + "…"
        return text.replace("|", "\\|")

    lines = [
        "| " + " | ".join(cell(c) for c in grid["columns"]) + " |",
        "|" + "---|" * len(grid["columns"]),
    ]
    lines.extend("| " + " | ".join(cell(v) for v in row) + " |" for row in grid["rows"])
    return "\n".join(lines)


def _format(answer: dict[str, Any]) -> str:
    parts: list[str] = []
    for item in answer.get("described", []):
        source = next(t["source"] for t in answer["tables"] if t["table"] == item["table"])
        shown = len(item["summary"]["rows"])
        more = f" (first {shown} shown)" if shown < item["column_count"] else ""
        parts.append(
            f"Table `{item['table']}` from {source}: {item['row_count']:,} rows, "
            f"{item['column_count']} columns{more}\n\n{_table(item['summary'])}\n\n"
            f"First rows:\n\n{_table(item['sample'])}"
        )
    result = answer.get("result")
    if result is not None:
        count = len(result["rows"])
        if not count:
            parts.append(f"No rows. Columns: {', '.join(result['columns'])}")
        else:
            parts.append(_table(result))
            parts.append(
                f"First {count} rows only; there are more. Aggregate, filter, raise max_rows "
                f"(up to {_MAX_ROWS}), or use save_path for the full result."
                if result["more"]
                else f"{count} row{'' if count == 1 else 's'}, complete."
            )
    text = "\n\n".join(parts)
    if len(text) > _MAX_OUTPUT_CHARS:
        text = (
            text[:_MAX_OUTPUT_CHARS].rsplit("\n", 1)[0]
            + "\n\n[cut here: the output is too long. Select fewer columns or rows, or use "
            "save_path. Do not total the rows above; let SQL do it.]"
        )
    if answer.get("notes"):
        text += "\n\nAbout the data:\n" + "\n".join(f"- {n}" for n in answer["notes"])
    return text


def _run_worker(job: dict[str, Any], work: Path) -> dict[str, Any]:
    env = {"PATH": os.defpath, "HOME": str(work), "LANG": "C.UTF-8"}
    if "TZ" in os.environ:
        env["TZ"] = os.environ["TZ"]
    try:
        proc = subprocess.run(
            [sys.executable, "-I", str(_WORKER)],
            input=json.dumps(job),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=_TIMEOUT_SECONDS,
            cwd=work,
            env=env,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return {
            "error": f"stopped after {_TIMEOUT_SECONDS} seconds. Query fewer files, or filter "
            "and aggregate earlier."
        }
    try:
        answer = json.loads(proc.stdout)
    except ValueError:
        logger.warning("data_query worker exit %s: %s", proc.returncode, proc.stderr[-2000:])
        return {
            "error": "the query engine stopped unexpectedly, most likely out of memory. Try a "
            "smaller file or a query that keeps fewer rows."
        }
    return answer if isinstance(answer, dict) else {"error": "unreadable answer"}


@tool_metadata(capability="read_only", risk="medium", requires_hitl=False)
@tool
def data_query(
    files: Annotated[
        list[str],
        "Workspace paths of the data files, e.g. ['uploads/sales.csv', 'uploads/targets.xlsx']. "
        "CSV, TSV, JSON, JSON Lines, Parquet or Excel (.xlsx).",
    ],
    sql: Annotated[
        str,
        "DuckDB SQL. Each file is a table named after it (sales.csv is `sales`; a workbook "
        "with several sheets is `<file>_<sheet>`). Leave empty first to get the table names, "
        "columns, types, value ranges and sample rows.",
    ] = "",
    save_path: Annotated[
        str,
        "Optional new file for the full result: .csv, .json (records), or .chart.json (the "
        "data part of a `charts` recipe: first column = categories, other columns = series).",
    ] = "",
    max_rows: Annotated[int, "Rows to show in the reply (up to 500)."] = 50,
) -> str:
    """Query CSV, Excel, Parquet or JSON files with SQL. Read-only.

    Use this for any total, count, average, ranking, join or trend over a data
    file: it reads every row, where document_to_text shows only the first ones.
    Never add up numbers yourself. The source files are never changed.
    """
    from olano.tools._sandbox_exec import handoff_to_sandbox, missing_parents
    from olano.tools.browser import _agent_name, _file_access, _save_check, _workspace_root

    def fail(message: str) -> str:
        return f"[tool-error] data_query: {message}"

    if not files:
        return fail("name at least one file.")
    if len(files) > _MAX_FILES:
        return fail(f"at most {_MAX_FILES} files per query.")
    root, agent = _workspace_root(), _agent_name()
    access = _file_access(root, agent)

    sources: list[tuple[Path, str, bool]] = []
    total = 0
    for raw in files:
        path = _absolute(raw, root)
        if access.refusal_path(path):
            return fail(f"{raw} is outside this agent's workspace and shared folders.")
        if not path.is_file():
            return fail(f"file not found: {raw}")
        suffix, gzipped = _split_suffix(path)
        kind = _KINDS.get(suffix, "")
        if not kind or (gzipped and kind not in ("csv", "json")):
            return fail(
                f"{path.name} is not a data file this tool reads ({_SUPPORTED}). Save an older "
                "or OpenDocument spreadsheet as .xlsx first."
            )
        size = path.stat().st_size
        if kind == "excel" and size > _MAX_EXCEL_BYTES:
            return fail(
                f"{path.name} is {human_size(size)}; Excel files are read up to "
                f"{human_size(_MAX_EXCEL_BYTES)}. Export the sheet as CSV."
            )
        total += size
        sources.append((path, kind, gzipped))
    if total > _MAX_TOTAL_BYTES:
        return fail(
            f"the files add up to {human_size(total)}; the limit is "
            f"{human_size(_MAX_TOTAL_BYTES)} per query."
        )

    target: Path | None = None
    save = ""
    if save_path.strip():
        if not sql.strip():
            return fail("save_path needs a query.")
        target = _absolute(save_path, root)
        save = _save_format(target)
        if not save:
            return fail("save_path must end in .csv, .json or .chart.json.")
        refusal = _save_check(target, root, agent)
        if refusal:
            return fail(refusal)
        # Read-only means no existing file is ever replaced, the source included.
        if target.exists() or target.is_symlink():
            return fail(f"{save_path} already exists and is never overwritten. Use a new name.")

    with _SLOTS, tempfile.TemporaryDirectory(prefix="olano-data-") as tmp:
        work = Path(tmp)
        job_files = []
        for i, (path, kind, gzipped) in enumerate(sources):
            # A neutral name: `[`, `*` and `?` in a real one are glob syntax to DuckDB.
            ext = "xlsx" if kind == "excel" else kind
            link = work / f"source{i}.{ext}{'.gz' if gzipped else ''}"
            link.symlink_to(path.resolve())
            job_files.append({"name": path.name, "kind": kind, "path": str(link)})
        answer = _run_worker(
            {
                "work": tmp,
                "files": job_files,
                "sql": sql,
                "save": save,
                "max_rows": max(1, min(int(max_rows), _MAX_ROWS)),
            },
            work,
        )
        if answer.get("error"):
            return fail(str(answer["error"]))
        text = _format(answer)
        if target is not None:
            created = missing_parents(target)
            target.parent.mkdir(parents=True, exist_ok=True)
            try:
                with (work / "result").open("rb") as src, target.open("xb") as dst:
                    shutil.copyfileobj(src, dst)
            except FileExistsError:
                return fail(f"{save_path} already exists and is never overwritten.")
            handoff_to_sandbox(target, created=created)
            text += f"\n\nWrote {answer['saved_rows']:,} rows to {target}"
            if save == "chart":
                text += (
                    "\nThis is a `charts` recipe with the data filled in: set `title`, `type` "
                    "and the story fields, then render it. Do not retype the numbers."
                )
    return text


get_tools, get_tool = make_toolkit_api(globals())
