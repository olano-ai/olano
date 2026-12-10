"""Wrackline Sea Kayaks, a small sea-kayak hire: the team in the Kokoro video.

The video is about Kokoro (hexgrad/Kokoro-82M, Apache-2.0, a small open-weight text-to-speech
model) served by Kokoro-FastAPI (remsky/Kokoro-FastAPI, Apache-2.0) behind the OpenAI speech API.
Neither is part of Olano. Config, Speech points Olano's text-to-speech at it with the Custom
(self-hosted) provider, and the agent gets the ``text_to_speech`` tool.

What is real in the take:

- **Kokoro.** ``after_seed`` starts ``ghcr.io/remsky/kokoro-fastapi-cpu:v0.10.0`` (CPU, the model
  inside the image) in Docker on this machine, published on 127.0.0.1:8880 only, and removes it
  when the take ends. ``HF_HUB_OFFLINE=1``: nothing is downloaded while it runs.
- **The speech settings.** Saved through the dashboard's own ``PUT /api/system/config`` before the
  take, the same request Config's Save sends: provider ``custom``, the server's speech URL, model
  ``kokoro``, voice ``af_heart``, Opus. The take shows them and plays the section's own voice
  preview, a real synthesis call to the container.
- **The tool.** Before the turn, the take asks the product whether it would give Tern the
  ``text_to_speech`` tool with these settings (``available_multimodal_tool_names``); if not, the
  turn stops. ``get_current_time`` and ``text_to_speech`` are the product's own tools, run for real
  in Tern's context; ``read_file`` returns the notes file as it is on disk. ``text_to_speech`` is
  given a relative ``output_path`` (``voice/<date>-launch-briefing.ogg``), which it saves inside
  Tern's workspace; the reply names that file on a ``Saved:`` line and the chat shows the player.
- Only the model's wording (the spoken script and the reply around it) is scripted.

Needs Docker with the Kokoro-FastAPI CPU image (about 5 GB). Port 8880 must be free. No network
access and no API key.
"""

from __future__ import annotations

import atexit
import os
import subprocess
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

AGENT = "tern"
IMAGE = "ghcr.io/remsky/kokoro-fastapi-cpu:v0.10.0"
CONTAINER = "olano-demo-kokoro"
SPEECH_URL = "http://localhost:8880/v1/audio/speech"
TTS = {
    "provider": "custom",
    "url": SPEECH_URL,
    "model": "kokoro",
    "voice": "af_heart",
    "audio_format": "opus",
}
DATE = (datetime.now(timezone.utc) + timedelta(days=1)).strftime("%Y-%m-%d")
NOTES = f"trips/{DATE}.md"
CLIP = f"voice/{DATE}-launch-briefing.ogg"
NOTES_BODY = f"""# Trip notes, {DATE}

- Trip: Morning Coast Paddle, two and a half hours
- Meet: 8:45 at the slipway below the harbour wall, Ferry Road (kit and safety talk)
- Launch: 9:15
- Guide: Tomasz, orange buoyancy aid
- Tomasz's note: light westerly, calm in the bay. The water is cold, so a warm layer under the
  cag, nothing cotton.
- Bring: water, a snack, a change of clothes for afterwards (lockers at the hut)
- Parking: pay and display on Quay Street; the slipway lane is for trailers only
"""
SCRIPT = (
    "Good evening, and thanks for booking tomorrow's Morning Coast Paddle with Wrackline. "
    "Please be at the slipway below the harbour wall on Ferry Road by quarter to nine, for your "
    "kit and the safety talk. We launch at quarter past. Your guide is Tomasz, in the orange "
    "buoyancy aid. It should be calm in the bay, but the water is cold, so wear a warm layer, "
    "nothing cotton, and bring a change of clothes. Please park on Quay Street, not the slipway "
    "lane. See you on the water."
)
ASK = "Please record tomorrow's launch briefing for the paddlers."


def _workspace(agent: str) -> Path:
    return Path(os.environ["LIONCLAW_HOME"]) / "agents" / agent / "workspace"


def _as_agent(agent: str) -> Any:
    import contextlib

    from olano.security.request_context import push_request_context
    from olano.tools._credentials import agent_runtime_context

    stack = contextlib.ExitStack()
    stack.enter_context(agent_runtime_context(agent, {}))
    stack.enter_context(push_request_context(metadata={"workspace_root": str(_workspace(agent))}))
    return stack


def _time(ctx: dict[str, Any]) -> str:
    from olano.config.loader import load_agent_config
    from olano.config.multimodal_defaults import available_multimodal_tool_names
    from olano.tools.time_tools import get_current_time

    if "text_to_speech" not in available_multimodal_tool_names(load_agent_config(ctx["agent"])):
        raise RuntimeError(
            "With these speech settings the product would not give Tern text_to_speech."
        )
    with _as_agent(ctx["agent"]):
        return str(get_current_time.invoke({}))


def _read(ctx: dict[str, Any]) -> str:
    return (_workspace(ctx["agent"]) / NOTES).read_text(encoding="utf-8")


def _speak(ctx: dict[str, Any]) -> str:
    from olano.tools.media_tools import text_to_speech

    with _as_agent(ctx["agent"]):
        ctx["spoken"] = str(text_to_speech.invoke({"text": SCRIPT, "output_path": CLIP}))
    return ctx["spoken"]


def _reply(ctx: dict[str, Any]) -> str:
    spoken = ctx.get("spoken", "")
    if not spoken.startswith("Speech saved to "):
        raise RuntimeError(f"text_to_speech did not save the clip: {spoken!r}")
    saved = Path(spoken[len("Speech saved to ") :].split(" (")[0])
    rel = saved.relative_to(_workspace(ctx["agent"])).as_posix()
    return f"Here's the briefing, ready to send to the group:\n\n{SCRIPT}\n\nSaved: {rel}"


# ---- Kokoro, started for the take -------------------------------------------------------------


def _docker(*args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["docker", *args], capture_output=True, text=True, check=check)


def _health() -> bool:
    import httpx

    try:
        with httpx.Client(timeout=5.0, trust_env=False) as client:
            return client.get("http://127.0.0.1:8880/health").json().get("status") == "healthy"
    except Exception:
        return False


def _start_kokoro() -> None:
    _docker("rm", "-f", CONTAINER, check=False)
    _docker(
        "run", "-d", "--name", CONTAINER, "-p", "127.0.0.1:8880:8880",
        "-e", "HF_HUB_OFFLINE=1", IMAGE,
    )  # fmt: skip
    atexit.register(_docker, "rm", "-f", CONTAINER, check=False)
    deadline = time.time() + 180
    while time.time() < deadline:
        if _health():
            return
        time.sleep(2)
    raise RuntimeError("Kokoro-FastAPI did not become healthy within 3 minutes.")


def after_seed(runtime_url: str, **_: object) -> None:
    """Start Kokoro and save Config, Speech the way the dashboard's Save does."""
    import httpx

    _start_kokoro()
    with httpx.Client(base_url=runtime_url, timeout=30.0) as api:
        resp = api.put("/api/system/config", json={"speech": {"tts": dict(TTS)}})
        resp.raise_for_status()


TEAM = {
    "default_agent": AGENT,
    "agents": [
        {
            "name": AGENT,
            "emoji": "🛶",
            "description": "Answers paddlers and records the next day's launch briefing.",
            "title": "Trip Desk",
            "manager": None,
            "reports": ["skua"],
        },
        {
            "name": "skua",
            "emoji": "🧭",
            "description": "Keeps the boats, the kit list and the booking sheet.",
            "title": "Boat Shed",
            "manager": AGENT,
        },
    ],
    "files": {
        AGENT: {
            "AGENTS.md": (
                "# tern\n\nTrip desk at Wrackline Sea Kayaks (made up for an Olano demo).\n\n"
                "Trip notes are in trips/<YYYY-MM-DD>.md. For a launch briefing: read that day's "
                "notes, write a spoken script of 60 to 90 words, call text_to_speech with "
                "output_path voice/<YYYY-MM-DD>-launch-briefing.ogg, and end with a Saved: line.\n"
            ),
            NOTES: NOTES_BODY,
        },
        "skua": {"AGENTS.md": "# skua\n\nBoat shed at Wrackline Sea Kayaks.\n"},
    },
    "turns": {
        AGENT: [
            {
                "steps": [
                    {"wait": 0.4},
                    {"tool": "get_current_time", "args": {}, "result": _time, "took": 0.2},
                    {
                        "tool": "read_file",
                        "args": lambda ctx: {"file_path": str(_workspace(ctx["agent"]) / NOTES)},
                        "result": _read,
                        "took": 0.3,
                    },
                    {"wait": 0.6},
                    {
                        "tool": "text_to_speech",
                        "args": {"text": SCRIPT, "output_path": CLIP},
                        "result": _speak,
                        "took": 0.2,
                    },
                    {"text": _reply, "wps": 24},
                ],
            },
        ],
    },
}
