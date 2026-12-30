"""The process that runs one ``data_query`` call. Not imported by the runtime.

``olano/tools/data_tools.py`` starts this file with ``python -I``, sends one JSON
job on stdin and reads one JSON answer from stdout. It is its own process for
three reasons: DuckDB is ~65 MB of native code the runtime should not hold for
the life of the process, a crash or an out-of-memory in it must not take every
agent down, and a query that runs too long can simply be killed.

**The SQL never sees the source files.** The files are first copied into a
DuckDB database in this call's temporary folder; the agent's SQL then runs on a
second connection that opens that database read-only, with file and network
access off, extension loading off and the settings locked. Do not "simplify"
this to views over the originals guarded by a statement-type check: DuckDB
accepts ``WITH x AS (COPY ... TO '<file>') SELECT ...`` and reports it as a
SELECT, so any path the SQL may read is a path it may overwrite
(``tests/test_data_query.py`` holds that query).

Standard library plus ``duckdb`` and ``openpyxl`` only: ``-I`` and a bare
environment mean nothing else of Olano is available here, on purpose.
"""

from __future__ import annotations

import csv
import datetime as dt
import decimal
import json
import math
import re
import sys
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

MEMORY_LIMIT = "512MB"
SPILL_LIMIT = "2GB"
THREADS = 2
MAX_SAVE_ROWS = 1_000_000
MAX_CHART_ROWS = 500
MAX_COLUMNS_SHOWN = 100
SAMPLE_ROWS = 5
HEADER_SCAN_ROWS = 20
EXCEL_ERRORS = frozenset(
    {"#N/A", "#DIV/0!", "#REF!", "#VALUE!", "#NAME?", "#NUM!", "#NULL!", "#SPILL!", "#CALC!"}
)
OUT_OF_ROOM = (
    "the query needs more memory or temporary disk than one query may use. Filter or "
    "aggregate before joining and sorting, and check for a join that multiplies rows."
)


class JobError(Exception):
    """A problem to report to the agent in plain words."""


def _quote(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _limit_process() -> None:
    """Make this process, not the runtime, the one that dies under pressure."""
    try:
        Path("/proc/self/oom_score_adj").write_text("1000")
    except OSError:
        pass
    try:
        import resource

        resource.setrlimit(resource.RLIMIT_FSIZE, (4 * 1024**3, 4 * 1024**3))
        if sys.platform == "linux":
            resource.setrlimit(resource.RLIMIT_DATA, (2 * 1024**3, 2 * 1024**3))
    except (ImportError, OSError, ValueError):
        pass


def _connect(database: Path, spill: Path, *, read_only: bool) -> Any:
    import duckdb

    return duckdb.connect(
        str(database),
        read_only=read_only,
        config={
            "memory_limit": MEMORY_LIMIT,
            "threads": str(THREADS),
            "temp_directory": str(spill),
            "max_temp_directory_size": SPILL_LIMIT,
            "autoinstall_known_extensions": "false",
            "autoload_known_extensions": "false",
            "allow_community_extensions": "false",
        },
    )


# ── Loading ──────────────────────────────────────────────────────────────────


class Loader:
    def __init__(self, con: Any, work: Path) -> None:
        self.con = con
        self.work = work
        self.tables: list[dict[str, str]] = []
        self.notes: list[str] = []
        self.reserved = {
            row[0]
            for row in con.execute(
                "SELECT keyword_name FROM duckdb_keywords() WHERE keyword_category <> 'unreserved'"
            ).fetchall()
        }

    def table_name(self, label: str) -> str:
        base = re.sub(r"\W+", "_", label.lower()).strip("_") or "data"
        if base[0].isdigit():
            base = f"t_{base}"
        if base in self.reserved:
            base = f"{base}_data"
        taken = {t["table"] for t in self.tables}
        name, n = base, 2
        while name in taken:
            name, n = f"{base}_{n}", n + 1
        return name

    def add(self, table: str, source: str) -> None:
        self.tables.append({"table": table, "source": source})

    def load(self, file: dict[str, str]) -> None:
        name, kind, path = file["name"], file["kind"], file["path"]
        if kind == "excel":
            self._excel(path, name)
            return
        table = self.table_name(_stem(name))
        if kind == "csv":
            self._csv(path, name, table)
        else:
            reader = {"json": "read_json_auto", "parquet": "read_parquet"}[kind]
            self.con.execute(
                f"CREATE TABLE {_quote(table)} AS SELECT * FROM {reader}({_literal(path)})"
            )
        self.add(table, name)

    def _csv(self, path: str, name: str, table: str) -> None:
        # Every row decides the types (sample_size=-1): a text value far down a
        # column that looked numeric would otherwise fail the load.
        source = f"read_csv({_literal(path)}, sample_size=-1)"
        try:
            self.con.execute(f"CREATE TABLE {_quote(table)} AS SELECT * FROM {source}")
        except Exception as exc:
            if "not utf-8" not in str(exc).lower():
                raise
            source = f"read_csv({_literal(path)}, sample_size=-1, encoding='latin-1')"
            self.con.execute(f"CREATE TABLE {_quote(table)} AS SELECT * FROM {source}")
            self.notes.append(f"{name} is not UTF-8; it was read as Latin-1 (Western European).")
        self._date_note(source, name, table)

    def _date_note(self, source: str, name: str, table: str) -> None:
        """03/04/2026 is two different days; say which one was read."""
        kinds = {row[1] for row in self.con.execute(f"DESCRIBE {_quote(table)}").fetchall()} & {
            "DATE",
            "TIMESTAMP",
        }
        if not kinds:
            return
        row = self.con.execute(
            "SELECT DateFormat, TimestampFormat FROM "
            + source.replace("read_csv(", "sniff_csv(", 1)
        ).fetchone()
        for fmt in dict.fromkeys(str(f) for f in row or () if f):
            if re.search(r"%-?[dm]\D%-?[dm]\D%[yY]", fmt):
                self.notes.append(f"Dates in {name} were read with the format {fmt}.")

    # Excel goes through openpyxl: DuckDB's own reader is an extension it
    # downloads at first use, and nothing is downloaded here.
    def _excel(self, path: str, name: str) -> None:
        import openpyxl

        book = openpyxl.load_workbook(path, read_only=True, data_only=True)
        sheets = [ws for ws in book.worksheets if hasattr(ws, "iter_rows")]
        loaded = 0
        for ws in sheets:
            label = _stem(name) if len(sheets) == 1 else f"{_stem(name)}_{ws.title}"
            source = name if len(sheets) == 1 else f"{name}, sheet '{ws.title}'"
            table = self.table_name(label)
            empty = self._sheet(ws, table, source)
            if empty is None:
                self.notes.append(f"{source} is empty and was skipped.")
                continue
            loaded += 1
            self.add(table, source)
            if empty:
                self._formula_note(path, ws.title, source)
        book.close()
        if not loaded:
            raise JobError(f"{name} has no sheet with data in it.")

    def _formula_note(self, path: str, sheet: str, source: str) -> None:
        """A column can be empty because its formulas were never calculated."""
        import openpyxl

        book = openpyxl.load_workbook(path, read_only=True, data_only=False)
        try:
            for row in book[sheet].iter_rows(max_row=HEADER_SCAN_ROWS * 3, values_only=True):
                if any(isinstance(v, str) and v.startswith("=") for v in row):
                    self.notes.append(
                        f"{source} has formulas with no saved result, so those cells read as "
                        "empty. Open and save the file in Excel, or recalculate it, first."
                    )
                    return
        finally:
            book.close()

    def _sheet(self, ws: Any, table: str, source: str) -> int | None:
        """Load one sheet; the number of all-empty columns, ``None`` for no data."""
        # A stored sheet size can be wrong (some exporters write A1:A1), and
        # read-only mode believes it.
        ws.reset_dimensions()
        rows = (list(r) for r in ws.iter_rows(values_only=True))
        head: list[list[Any]] = []
        for row in rows:
            head.append(row)
            if len(head) >= HEADER_SCAN_ROWS:
                break
        filled = [sum(not _blank(v) for v in row) for row in head]
        if not any(filled):
            return None
        # Titles and dates often sit above the table: the header is the first
        # row at least half as wide as the widest one.
        header_at = next(i for i, n in enumerate(filled) if n * 2 >= max(filled) and n)
        if header_at:
            self.notes.append(f"{source}: column names were taken from row {header_at + 1}.")
        width = max(len(r) for r in head)
        while width > 1 and all(len(r) < width or _blank(r[width - 1]) for r in head):
            width -= 1
        columns = _column_names(head[header_at], width)

        kinds: list[set[str]] = [set() for _ in columns]
        errors = 0
        out = self.work / f"{table}.csv"
        with out.open("w", encoding="utf-8", newline="") as fh:
            writer = csv.writer(fh, quoting=csv.QUOTE_ALL)
            for row in _chain(head[header_at + 1 :], rows):
                cells = [*row[:width], *([None] * (width - len(row)))]
                if all(_blank(v) for v in cells):
                    continue
                line = []
                for i, value in enumerate(cells):
                    if isinstance(value, str) and value in EXCEL_ERRORS:
                        errors += 1
                        value = None
                    if _blank(value):
                        line.append("")
                        continue
                    kinds[i].add(_kind(value))
                    line.append(_plain(value))
                writer.writerow(line)
        types = [_column_type(k) for k in kinds]
        spec = ", ".join(
            f"{_literal(c)}: {_literal(t)}" for c, t in zip(columns, types, strict=True)
        )
        self.con.execute(
            f"CREATE TABLE {_quote(table)} AS SELECT * FROM read_csv({_literal(str(out))}, "
            f"header=false, delim=',', quote='\"', escape='\"', nullstr='', "
            f"allow_quoted_nulls=true, auto_detect=false, columns={{{spec}}})"
        )
        out.unlink()
        if errors:
            self.notes.append(f"{source}: {errors} cells hold an Excel error and read as empty.")
        return sum(not k for k in kinds)


def _chain(first: Iterable[list[Any]], rest: Iterable[list[Any]]) -> Iterator[list[Any]]:
    yield from first
    yield from rest


def _stem(name: str) -> str:
    base = name.rsplit("/", 1)[-1]
    if base.lower().endswith(".gz"):
        base = base[:-3]
    return base.rsplit(".", 1)[0] or base


def _blank(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _column_names(header: list[Any], width: int) -> list[str]:
    names: list[str] = []
    seen: set[str] = set()
    for i in range(width):
        value = header[i] if i < len(header) else None
        base = f"column_{i + 1}" if _blank(value) else " ".join(_plain(value).split())
        name, n = base, 2
        while name.lower() in seen:
            name, n = f"{base}_{n}", n + 1
        seen.add(name.lower())
        names.append(name)
    return names


def _kind(value: Any) -> str:
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, int):
        return "int" if abs(value) < 2**63 else "float"
    if isinstance(value, float):
        return "float"
    if isinstance(value, dt.datetime):
        return "date" if value.time() == dt.time() else "timestamp"
    if isinstance(value, dt.date):
        return "date"
    return "text"


def _column_type(kinds: set[str]) -> str:
    """The narrowest type that holds the cells as Excel stored them. Text stays
    text ("00123" is not 123), and a mixed column is text rather than a guess."""
    if kinds == {"bool"}:
        return "BOOLEAN"
    if kinds == {"int"}:
        return "BIGINT"
    if kinds and kinds <= {"int", "float"}:
        return "DOUBLE"
    if kinds == {"date"}:
        return "DATE"
    if kinds and kinds <= {"date", "timestamp"}:
        return "TIMESTAMP"
    return "VARCHAR"


# ── Values out ───────────────────────────────────────────────────────────────


def _plain(value: Any) -> str:
    """One value as text, for a CSV cell or the table the agent reads."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, dt.datetime):
        if value.time() == dt.time() and value.tzinfo is None:
            return value.date().isoformat()
        return value.isoformat(sep=" ")
    if isinstance(value, dt.date | dt.time):
        return value.isoformat()
    if isinstance(value, bytes):
        return value.hex()
    if isinstance(value, list | tuple | dict):
        return json.dumps(_jsonable(value), ensure_ascii=False)
    return str(value)


def _jsonable(value: Any) -> Any:
    if value is None or isinstance(value, bool | int | str):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, decimal.Decimal):
        if not value.is_finite():
            return None
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, dict):
        return {str(_jsonable(k)): _jsonable(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_jsonable(v) for v in value]
    return _plain(value)


def _chart(columns: list[str], rows: list[tuple[Any, ...]]) -> dict[str, Any]:
    """The data half of a `charts` skill recipe: first column = categories."""
    if len(columns) < 2:
        raise JobError(
            "a .chart.json needs at least two columns: the category first, then one "
            "numeric column per series."
        )
    if not rows:
        raise JobError("the query returned no rows, so there is nothing to chart.")
    if len(rows) > MAX_CHART_ROWS:
        raise JobError(
            f"more than {MAX_CHART_ROWS} rows is too many for one chart. Group the data, or "
            "keep the top N and sum the rest as 'Other'."
        )
    categories = ["Unspecified" if r[0] is None else _plain(r[0]) for r in rows]
    if len(set(categories)) != len(categories):
        raise JobError(
            f"the first column ('{columns[0]}') is the chart's category and must not repeat. "
            "GROUP BY it, and use PIVOT to turn a second dimension into columns."
        )
    series = []
    for i, name in enumerate(columns[1:], start=1):
        values = [_jsonable(r[i]) for r in rows]
        if any(isinstance(v, bool) or not isinstance(v, int | float | None) for v in values):
            raise JobError(f"column '{name}' is not numeric, so it cannot be a chart series.")
        series.append({"name": name, "values": values})
    return {"type": "bar", "title": "", "categories": categories, "series": series}


def _save(cursor: Any, columns: list[str], out: Path, fmt: str) -> int:
    if fmt == "chart":
        rows = cursor.fetchmany(MAX_CHART_ROWS + 1)
        out.write_text(
            json.dumps(_chart(columns, rows), ensure_ascii=False, indent=1), encoding="utf-8"
        )
        return len(rows)
    if fmt == "json" and len(set(columns)) != len(columns):
        raise JobError("two result columns share a name; give each one its own alias.")
    count = 0
    with out.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        if fmt == "csv":
            writer.writerow(columns)
        else:
            fh.write("[")
        while batch := cursor.fetchmany(5000):
            if count + len(batch) > MAX_SAVE_ROWS:
                raise JobError(
                    f"the result has more than {MAX_SAVE_ROWS:,} rows. Aggregate or filter it."
                )
            for row in batch:
                if fmt == "csv":
                    writer.writerow([_plain(v) for v in row])
                else:
                    fh.write(",\n" if count else "\n")
                    record = dict(zip(columns, map(_jsonable, row), strict=True))
                    fh.write(json.dumps(record, ensure_ascii=False))
                count += 1
        if fmt == "json":
            fh.write("\n]\n")
    return count


def _grid(cursor: Any, limit: int) -> dict[str, Any]:
    columns = [d[0] for d in cursor.description or []]
    rows = cursor.fetchmany(limit + 1)
    return {
        "columns": columns,
        "rows": [[None if v is None else _plain(v) for v in r] for r in rows[:limit]],
        "more": len(rows) > limit,
    }


def _describe(con: Any, table: str) -> dict[str, Any]:
    quoted = _quote(table)
    total = con.execute(f"SELECT count(*) FROM {quoted}").fetchone()[0]
    names = [r[0] for r in con.execute(f"DESCRIBE {quoted}").fetchall()]
    shown = ", ".join(_quote(n) for n in names[:MAX_COLUMNS_SHOWN])
    summary = con.execute(
        "SELECT column_name AS column, column_type AS type, min, max, "
        "approx_unique AS distinct_approx, null_percentage AS empty_pct "
        f"FROM (SUMMARIZE SELECT {shown} FROM {quoted})"
    )
    return {
        "table": table,
        "row_count": total,
        "column_count": len(names),
        "summary": _grid(summary, MAX_COLUMNS_SHOWN),
        "sample": _grid(con.execute(f"SELECT {shown} FROM {quoted}"), SAMPLE_ROWS),
    }


# ── One job ──────────────────────────────────────────────────────────────────


def run(job: dict[str, Any]) -> dict[str, Any]:
    work = Path(job["work"])
    # Nothing but scratch may live in these two: DuckDB always lets SQL reach
    # its own database file and its spill folder.
    database, spill = work / "db" / "data.duckdb", work / "spill"
    database.parent.mkdir()
    spill.mkdir()

    con = _connect(database, spill, read_only=False)
    loader = Loader(con, work)
    for file in job["files"]:
        try:
            loader.load(file)
        except JobError:
            raise
        except Exception as exc:
            text = str(exc).replace(file["path"], file["name"])
            raise JobError(f"could not read {file['name']}: {text}") from exc
    con.close()

    con = _connect(database, spill, read_only=True)
    con.execute("SET enable_external_access = false")
    con.execute("SET lock_configuration = true")
    answer: dict[str, Any] = {"tables": loader.tables, "notes": loader.notes}
    sql = job["sql"].strip()
    try:
        if not sql:
            answer["described"] = [_describe(con, t["table"]) for t in loader.tables]
            return answer
        cursor = con.execute(sql)
        if cursor is None or not cursor.description:
            raise JobError("the statement returned no result. Write a SELECT.")
        if job["save"]:
            columns = [d[0] for d in cursor.description]
            answer["saved_rows"] = _save(cursor, columns, work / "result", job["save"])
            cursor = con.execute(sql)
        answer["result"] = _grid(cursor, job["max_rows"])
        return answer
    except JobError:
        raise
    except Exception as exc:
        if type(exc).__name__ == "OutOfMemoryException":
            # DuckDB's own advice is to raise limits the agent cannot raise.
            raise JobError(OUT_OF_ROOM) from exc
        # The agent has to rewrite the query: give it the schema with the error.
        schema = "; ".join(
            f"{t['table']}("
            + ", ".join(
                f"{_quote(r[0])} {r[1]}"
                for r in con.execute(f"DESCRIBE {_quote(t['table'])}").fetchall()[:60]
            )
            + ")"
            for t in loader.tables
        )
        raise JobError(f"{exc}\n\nTables: {schema}") from exc


def main() -> None:
    _limit_process()
    job = json.load(sys.stdin)
    try:
        answer = run(job)
    except JobError as exc:
        answer = {"error": str(exc)}
    except MemoryError:
        answer = {"error": OUT_OF_ROOM}
    except Exception as exc:
        answer = {"error": f"{type(exc).__name__}: {exc}"}
    json.dump(answer, sys.stdout)


if __name__ == "__main__":
    main()
