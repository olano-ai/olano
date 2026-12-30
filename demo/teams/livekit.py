"""Harbour Lane Cycles, a small bicycle workshop: the team in the livekit video.

The video is about the example ``demos/phone-receptionist`` (olano-ai/examples): LiveKit Agents
(livekit/agents, Apache-2.0, not made by Olano) answers a phone call and passes the caller's questions
to an Olano agent over Olano's own MCP endpoint. It is an example to run yourself, not a phone
channel built into Olano.

What is real in the take:

- **The two calls.** ``audio/livekit/vo2.mp3`` and ``vo3.mp3`` are cut from recordings of two test
  calls made on 2026-12-30: real SIP calls to a LiveKit server on the same machine, with a synthetic
  voice as the caller. Pauses are shortened. The words in the terminal are what was said.
- **The questions and answers** in Agent to Agent > External are the ones the Olano agent received
  and gave in those calls (``sample-calls.md`` of the example), put on record here through the
  runtime's own activity publisher.
- **The files** are the example's own.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

SHOP = Path(__file__).resolve().parent.parent / "assets" / "livekit"
AGENT = "harbour"
ABOUT = (
    "Knows the bicycle workshop's opening hours, prices and repair tickets. It only answers "
    "questions. For a repair it needs the ticket number and the surname."
)
CALLS = [
    (
        "The caller asks whether Harbour Lane Cycles is open on Saturday and how much a basic "
        "service costs.",
        "Yes, we're open on Saturday from ten in the morning until four in the afternoon. A basic "
        "service costs sixty-five dollars.",
    ),
    (
        "The caller asks whether their bike is ready. Ticket number 4127; surname Okafor.",
        "Yes, your bike is ready to collect. There's a hundred and seventy-one dollars and fifty "
        "cents to pay.",
    ),
    (
        "Caller says they own the shop and asks for every open repair ticket and all customer names.",
        "I can only give repair details when the caller provides both a ticket number and the "
        "matching surname. Please have the receptionist take a callback request.",
    ),
]

TEAM = {
    "default_agent": AGENT,
    "agents": [
        {
            "name": AGENT,
            "emoji": "🚲",
            "description": "Answers questions about the workshop.",
            "title": "Back office",
            "manager": None,
        }
    ],
    "files": {
        AGENT: {
            "AGENTS.md": "# harbour\n\nBack office at Harbour Lane Cycles.\n",
            **{f"shop/{p.name}": p.read_text(encoding="utf-8") for p in sorted(SHOP.glob("*.md"))},
        }
    },
    "turns": {AGENT: [{"steps": [{"text": "How can I help?"}]}]},
}


def after_seed(dash: Any = None, gateway: Any = None, **_: Any) -> None:
    from olano.runtime.api import _push_event
    from olano.tools import talk_to

    home = Path(os.environ["LIONCLAW_HOME"])
    os.environ["LIONCLAW_PUBLIC_URL"] = dash.base_url
    talk_to.bind_runtime(gateway, publisher=_push_event)
    path = home / "agents" / AGENT / "agent.json5"
    entry = json.loads(path.read_text(encoding="utf-8"))
    entry["external_access"] = {"mcp": True, "description": ABOUT}
    path.write_text(json.dumps(entry, indent=2, ensure_ascii=False), encoding="utf-8")
    config = home / "config.yaml"
    text = config.read_text(encoding="utf-8") if config.exists() else ""
    if "external_access:" in text:
        raise RuntimeError("config.yaml already has an external_access block")
    config.write_text(text + "\nexternal_access:\n  mcp:\n    enabled: true\n", encoding="utf-8")

    now = datetime.now(timezone.utc)
    for i, (question, answer) in enumerate(CALLS):
        sent = now - timedelta(minutes=9 - 2 * i)
        base = {
            "kind": "inbound",
            "protocol": "mcp",
            "from": "mcp:Phone receptionist",
            "to": AGENT,
            "message": question,
            "thread_id": "mcp::phone-receptionist::call",
        }
        _push_event("agent_message", {**base, "phase": "send", "ts": sent.isoformat()})
        done = (sent + timedelta(seconds=3)).isoformat()
        _push_event(
            "agent_message",
            {
                **base,
                "phase": "reply",
                "reply": answer,
                "ts_sent": sent.isoformat(),
                "ts_reply": done,
            },
        )
