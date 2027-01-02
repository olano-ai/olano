"""Approval requests an agent writes itself, and the answers to them.

``security/hitl.py`` holds the other kind of approval: a gated tool call the
runtime paused, whose turn is blocked on an in-memory future for a few minutes.
This module holds the requests an agent makes on purpose with
``ask_user``: "I want to do X because Y, may I?". Nothing is blocked
on one. The turn that asked ends, the request stays in the Approvals inbox
until a person answers (a restart included), and the answer starts a new turn
of the agent (``runtime/approval_followups.py``).

So the store is a small SQLite file, ``<home>/approval_requests.db``, and not
the PULSE queue: that queue is rewritten whole by whoever saves last, is cut to
a few items per listing, and is swept by Fully Autonomous, none of which may
happen to a question addressed to a person.

What is recorded about the asking turn is exactly what the follow-up turn needs
to run with the SAME authority and no more: an approval answers the question
that was asked, it never widens what the agent may do on its own.

Every request and answer is also in the approval record
(``audit/approvals.jsonl``), like every other approval.
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from olano.config.home import get_olano_paths

#: The ``action`` an agent's own request carries in the inbox and the record.
ACTION = "ask_user"
ID_PREFIX = "req-"

MAX_TITLE_CHARS = 140
MAX_DETAILS_CHARS = 4000
#: Open requests one agent may have waiting. Past it the agent is told to wait:
#: an inbox nobody can read through is the same as no inbox.
MAX_OPEN_PER_AGENT = 20
#: How long a declined request is held against an identical new one.
DECLINED_WINDOW = timedelta(days=7)
#: Times a follow-up turn may be started. The second is for a restart that cut
#: the first one off; a follow-up that takes the runtime down never loops.
MAX_FOLLOWUP_ATTEMPTS = 2
#: Answered rows are kept this long (the approval record keeps them for good).
KEEP_ANSWERED = timedelta(days=30)

_BUSY_TIMEOUT_MS = 30_000

_SCHEMA = """
CREATE TABLE IF NOT EXISTS approval_requests (
    id          TEXT PRIMARY KEY,
    agent       TEXT NOT NULL,
    title       TEXT NOT NULL,
    details     TEXT NOT NULL DEFAULT '',
    thread_id   TEXT NOT NULL DEFAULT '',
    context     TEXT NOT NULL DEFAULT '{}',
    status      TEXT NOT NULL DEFAULT 'pending',
    created_at  TEXT NOT NULL,
    decided_at  TEXT,
    decided_by  TEXT NOT NULL DEFAULT '',
    note        TEXT NOT NULL DEFAULT '',
    followup    TEXT NOT NULL DEFAULT '',
    attempts    INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS approval_requests_open ON approval_requests (status, agent);
"""


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _db_path() -> Path:
    return get_olano_paths().root / "approval_requests.db"


@contextmanager
def _conn() -> Iterator[sqlite3.Connection]:
    path = _db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=_BUSY_TIMEOUT_MS / 1000)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute(f"PRAGMA busy_timeout = {_BUSY_TIMEOUT_MS}")
        conn.executescript(_SCHEMA)
        # One writer at a time from the first read on, so "is one like it
        # already open?" and the insert cannot interleave between two turns.
        conn.execute("BEGIN IMMEDIATE")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _row(row: sqlite3.Row) -> dict[str, Any]:
    out = dict(row)
    try:
        out["context"] = json.loads(out.get("context") or "{}")
    except ValueError:
        out["context"] = {}
    return out


def is_request_id(value: str) -> bool:
    return str(value or "").startswith(ID_PREFIX)


def _key(title: str) -> str:
    return " ".join(title.lower().split())


def create(
    *,
    agent: str,
    title: str,
    details: str = "",
    thread_id: str = "",
    context: dict[str, Any] | None = None,
    ask_again: bool = False,
) -> tuple[str, dict[str, Any] | None]:
    """File a request. Returns ``(outcome, row)``.

    ``created`` with the new row; ``open`` with the identical request already
    waiting; ``declined`` with the identical one a person recently said no to
    (``ask_again`` files it anyway); ``full`` when too many are waiting.
    """
    from olano.security.output_scrub import scrub_text

    title = scrub_text(" ".join(title.split()))[0][:MAX_TITLE_CHARS]
    details = scrub_text(details.strip())[0][:MAX_DETAILS_CHARS]
    with _conn() as conn:
        cutoff = (datetime.now(UTC) - KEEP_ANSWERED).isoformat()
        conn.execute(
            "DELETE FROM approval_requests WHERE status != 'pending' AND decided_at < ? "
            "AND followup NOT IN ('due', 'running')",
            (cutoff,),
        )
        rows = [
            _row(r)
            for r in conn.execute(
                "SELECT * FROM approval_requests WHERE agent = ? ORDER BY created_at DESC",
                (agent,),
            )
        ]
        same = [r for r in rows if _key(r["title"]) == _key(title)]
        for r in same:
            if r["status"] == "pending":
                return "open", r
        recent = (datetime.now(UTC) - DECLINED_WINDOW).isoformat()
        if not ask_again:
            # The latest answer to this question is the one that counts.
            last = next((r for r in same if r["status"] in ("approved", "declined")), None)
            if last and last["status"] == "declined" and str(last["decided_at"]) >= recent:
                return "declined", last
        if sum(r["status"] == "pending" for r in rows) >= MAX_OPEN_PER_AGENT:
            return "full", None
        req_id = ID_PREFIX + uuid.uuid4().hex[:10]
        conn.execute(
            "INSERT INTO approval_requests (id, agent, title, details, thread_id, context, "
            "created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (req_id, agent, title, details, thread_id, json.dumps(context or {}), _now()),
        )
        row = _row(
            conn.execute("SELECT * FROM approval_requests WHERE id = ?", (req_id,)).fetchone()
        )
    _record(row, "requested")
    return "created", row


def get(req_id: str) -> dict[str, Any] | None:
    with _conn() as conn:
        row = conn.execute("SELECT * FROM approval_requests WHERE id = ?", (req_id,)).fetchone()
    return _row(row) if row else None


def list_open(agent: str | None = None) -> list[dict[str, Any]]:
    """Requests waiting for a person, newest first."""
    if not _db_path().exists():
        return []
    sql = "SELECT * FROM approval_requests WHERE status = 'pending'"
    args: tuple[str, ...] = ()
    if agent is not None:
        sql, args = sql + " AND agent = ?", (agent,)
    with _conn() as conn:
        return [_row(r) for r in conn.execute(sql + " ORDER BY created_at DESC", args)]


def _close(
    req_id: str, status: str, *, decided_by: str, note: str, followup: str
) -> dict[str, Any] | None:
    """Close an open request; None when it is not open (the first answer wins)."""
    with _conn() as conn:
        changed = conn.execute(
            "UPDATE approval_requests SET status = ?, decided_at = ?, decided_by = ?, note = ?, "
            "followup = ? WHERE id = ? AND status = 'pending'",
            (status, _now(), decided_by, note, followup, req_id),
        ).rowcount
        if not changed:
            return None
        return _row(
            conn.execute("SELECT * FROM approval_requests WHERE id = ?", (req_id,)).fetchone()
        )


def answer(
    req_id: str, *, approved: bool, decided_by: str, via: str, note: str = ""
) -> dict[str, Any] | None:
    """A person's yes or no. Queues the agent's follow-up turn."""
    row = _close(
        req_id,
        "approved" if approved else "declined",
        decided_by=decided_by,
        note=note.strip()[:MAX_DETAILS_CHARS],
        followup="due",
    )
    if row:
        _record(row, "decided", via=via)
    return row


def withdraw(req_id: str, *, agent: str) -> bool:
    """The agent takes its own request back: no answer, no follow-up turn."""
    row = get(req_id)
    if row is None or row["agent"] != agent:
        return False
    closed = _close(req_id, "withdrawn", decided_by=f"ai-{agent}", note="", followup="")
    if closed:
        _record(closed, "decided", via="withdrawn")
    return closed is not None


def claim_followup(agents: set[str]) -> dict[str, Any] | None:
    """Take the oldest answered request whose agent is running, or None."""
    if not agents or not _db_path().exists():
        return None
    with _conn() as conn:
        for raw in conn.execute(
            "SELECT * FROM approval_requests WHERE followup = 'due' ORDER BY decided_at"
        ).fetchall():
            if raw["agent"] not in agents:
                continue
            conn.execute(
                "UPDATE approval_requests SET followup = 'running', attempts = attempts + 1 "
                "WHERE id = ?",
                (raw["id"],),
            )
            return _row(
                conn.execute(
                    "SELECT * FROM approval_requests WHERE id = ?", (raw["id"],)
                ).fetchone()
            )
    return None


def finish_followup(req_id: str, outcome: str) -> None:
    """``done``, ``failed``, or ``due`` to put it back in the queue."""
    with _conn() as conn:
        conn.execute("UPDATE approval_requests SET followup = ? WHERE id = ?", (outcome, req_id))


def requeue_interrupted() -> list[dict[str, Any]]:
    """At boot: re-queue follow-ups the last process left running.

    Returns the ones that used up their attempts, now ``failed``, so the
    caller can tell a person.
    """
    if not _db_path().exists():
        return []
    with _conn() as conn:
        lost = [
            _row(r)
            for r in conn.execute(
                "SELECT * FROM approval_requests WHERE followup = 'running' AND attempts >= ?",
                (MAX_FOLLOWUP_ATTEMPTS,),
            )
        ]
        conn.execute(
            "UPDATE approval_requests SET followup = CASE WHEN attempts >= ? THEN 'failed' "
            "ELSE 'due' END WHERE followup = 'running'",
            (MAX_FOLLOWUP_ATTEMPTS,),
        )
    return lost


def forget_agent(agent: str) -> None:
    """A deleted agent's requests leave the inbox with it."""
    if not _db_path().exists():
        return
    with _conn() as conn:
        conn.execute("DELETE FROM approval_requests WHERE agent = ?", (agent,))


def _record(row: dict[str, Any], event: str, *, via: str = "") -> None:
    from olano.security import hitl

    base = {
        "event": event,
        "id": row["id"],
        "agent": row["agent"],
        "action": ACTION,
        # No process is blocked on it, so a dead one does not abandon it.
        "durable": True,
    }
    if event == "requested":
        origin = (row["context"] or {}).get("origin") or {}
        hitl._audit(
            {
                **base,
                "description": row["title"],
                "root_source": origin.get("root_source", ""),
                "args": {"details": row["details"]} if row["details"] else None,
            }
        )
        return
    hitl._audit(
        {
            **base,
            "approved": row["status"] == "approved",
            "decided_by": row["decided_by"],
            "via": via,
            "note": row["note"],
        }
    )
