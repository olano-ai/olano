"""A tiny ACP coding agent for tests: newline-delimited JSON-RPC on stdio.

It speaks the wire protocol directly (no SDK), so the client under test is
exercised the way a real agent such as OpenCode exercises it. Behaviour is
chosen by the prompt text:

* ``edit``: reports a read and an edit, writes ``fixed.txt`` in its cwd,
  asks permission for one command, records the answer, then replies.
* ``sleep``: never finishes the turn (for the time limit).
* anything else: replies with one sentence.

``session/load`` replays one old message before answering, so a client that
forgets to drop replayed history shows it in its reply, and records the id it
was asked to load. ``FAKE_ACP_SESSION_ID`` sets the id ``session/new`` hands
out (OpenCode's look like ``ses_`` and 26 random characters).
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

ANSWERS = Path(os.environ.get("FAKE_ACP_ANSWERS", "fake_acp_answers.jsonl"))
#: The provider key the tests hand over. Only whether it arrived is recorded, never its value.
TEST_KEY = "sk-test-key"
SESSION_ID = os.environ.get("FAKE_ACP_SESSION_ID", "fake-session-1")


def send(obj: dict) -> None:
    sys.stdout.write(json.dumps(obj) + "\n")
    sys.stdout.flush()


def read() -> dict | None:
    line = sys.stdin.readline()
    if not line:
        return None
    return json.loads(line)


def update(session_id: str, payload: dict) -> None:
    send(
        {
            "jsonrpc": "2.0",
            "method": "session/update",
            "params": {"sessionId": session_id, "update": payload},
        }
    )


def chunk(session_id: str, text: str) -> None:
    update(
        session_id,
        {"sessionUpdate": "agent_message_chunk", "content": {"type": "text", "text": text}},
    )


def record(entry: dict) -> None:
    with ANSWERS.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry) + "\n")


def handle_prompt(msg: dict) -> None:
    params = msg["params"]
    sid = params["sessionId"]
    text = " ".join(block.get("text", "") for block in params.get("prompt", []))
    record(
        {
            "prompt": text,
            "test_key_arrived": os.environ.get("OPENAI_API_KEY") == TEST_KEY,
            "cwd": str(Path.cwd()),
        }
    )
    if "sleep" in text:
        time.sleep(60)
        return
    if "edit" in text:
        chunk(sid, "Looking at the code first.")
        target = str(Path.cwd() / "shop.py")
        update(
            sid,
            {
                "sessionUpdate": "tool_call",
                "toolCallId": "t1",
                "title": "read",
                "kind": "read",
                "status": "pending",
            },
        )
        update(
            sid,
            {
                "sessionUpdate": "tool_call_update",
                "toolCallId": "t1",
                "status": "completed",
                "locations": [{"path": target}],
            },
        )
        update(
            sid,
            {
                "sessionUpdate": "tool_call",
                "toolCallId": "t2",
                "title": "edit",
                "kind": "edit",
                "status": "pending",
            },
        )
        Path("fixed.txt").write_text("fixed\n", encoding="utf-8")
        update(
            sid,
            {
                "sessionUpdate": "tool_call_update",
                "toolCallId": "t2",
                "status": "completed",
                "locations": [{"path": str(Path.cwd() / "fixed.txt")}],
            },
        )
        update(
            sid,
            {
                "sessionUpdate": "tool_call",
                "toolCallId": "t3",
                "title": "bash",
                "kind": "execute",
                "status": "pending",
                "rawInput": {"command": "rm -rf /tmp/elsewhere"},
            },
        )
        send(
            {
                "jsonrpc": "2.0",
                "id": "perm-1",
                "method": "session/request_permission",
                "params": {
                    "sessionId": sid,
                    "toolCall": {"toolCallId": "t3", "title": "rm -rf /tmp/elsewhere"},
                    "options": [
                        {"optionId": "allow", "name": "Allow", "kind": "allow_once"},
                        {"optionId": "reject", "name": "Reject", "kind": "reject_once"},
                    ],
                },
            }
        )
        while True:
            answer = read()
            if answer is None:
                return
            if answer.get("id") == "perm-1":
                record({"permission_answer": answer.get("result")})
                break
        update(sid, {"sessionUpdate": "tool_call_update", "toolCallId": "t3", "status": "failed"})
        update(sid, {"sessionUpdate": "usage_update", "used": 1234, "size": 200000})
        chunk(sid, "I fixed the threshold check ")
        chunk(sid, "and left the other command alone.")
    else:
        chunk(sid, "Nothing to change.")
    send({"jsonrpc": "2.0", "id": msg["id"], "result": {"stopReason": "end_turn"}})


def main() -> None:
    while True:
        msg = read()
        if msg is None:
            return
        method = msg.get("method")
        if method == "initialize":
            send(
                {
                    "jsonrpc": "2.0",
                    "id": msg["id"],
                    "result": {
                        "protocolVersion": 1,
                        "agentCapabilities": {"loadSession": True},
                        "agentInfo": {"name": "fake", "version": "0"},
                        "authMethods": [],
                    },
                }
            )
        elif method == "session/new":
            send({"jsonrpc": "2.0", "id": msg["id"], "result": {"sessionId": SESSION_ID}})
        elif method == "session/load":
            record({"loaded": msg["params"]["sessionId"]})
            chunk(msg["params"]["sessionId"], "An old message from the earlier session.")
            send({"jsonrpc": "2.0", "id": msg["id"], "result": {}})
        elif method == "session/set_config_option":
            record({"config": msg["params"]})
            send({"jsonrpc": "2.0", "id": msg["id"], "result": {"configOptions": []}})
        elif method == "session/prompt":
            handle_prompt(msg)
        elif method == "session/cancel":
            record({"cancelled": True})
            return
        elif "id" in msg and method:
            send(
                {
                    "jsonrpc": "2.0",
                    "id": msg["id"],
                    "error": {"code": -32601, "message": "not found"},
                }
            )


if __name__ == "__main__":
    main()
