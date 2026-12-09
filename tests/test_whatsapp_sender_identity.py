"""The WhatsApp bridge reports who sent a message in every form WhatsApp gave.

WhatsApp addresses a user either by phone number (``<phone>@s.whatsapp.net``)
or by a privacy ``<random>@lid`` id. The adapter matches ``allowed_users`` and
``owner_users`` against ``senderId``, ``senderPn`` and ``senderLid``, so a user
listed by phone number is recognised only when the bridge forwards the phone
form. Baileys 7 renamed where that form lives (``key.senderPn`` became
``key.remoteJidAlt`` / ``key.participantAlt``), and a bridge still reading the
old name would have dropped every LID-addressed message from an allowlisted
phone number. ``whatsapp-bridge/sender.js`` is the one place that reads it;
these tests run it under Node, on both key shapes, and hand the result to the
adapter's own allowlist.

They also pin ``bridge_dependencies_outdated``: an install that already existed
used to be kept forever, so the Baileys upgrade (a security release) would
have reached a fresh container and never a box that had paired before.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from olano.platforms.config import PlatformConfig
from olano.platforms.whatsapp import WhatsAppAdapter, bridge_dependencies_outdated

SENDER_JS = Path(__file__).resolve().parents[1] / "whatsapp-bridge" / "sender.js"

PHONE = "6591234567@s.whatsapp.net"
LID = "201234567890123@lid"
GROUP = "120363000000000000@g.us"

needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="Node.js not installed")


def _node(script: str) -> Any:
    """Run ``script`` with ``sender`` bound to the bridge module; return its JSON."""
    program = (
        f"const sender = require({json.dumps(str(SENDER_JS))});\n"
        "(async () => {\n"
        f"{script}\n"
        "})().catch((e) => { console.error(e); process.exit(1); });\n"
    )
    out = subprocess.run(
        ["node", "-e", program], capture_output=True, text=True, timeout=30, check=True
    )
    return json.loads(out.stdout)


def _identity(key: dict[str, Any], is_group: bool) -> dict[str, str]:
    return _node(
        f"console.log(JSON.stringify(sender.senderIdentity({json.dumps(key)}, "
        f"{json.dumps(is_group)})));"
    )


# ── Baileys 7 key shapes (decode-wa-message.js) ──────────────────────────────


@needs_node
@pytest.mark.parametrize(
    ("key", "is_group", "expected", "why"),
    [
        (
            {"remoteJid": LID, "remoteJidAlt": PHONE, "addressingMode": "lid"},
            False,
            {"senderId": PHONE, "senderPn": PHONE, "senderLid": LID},
            "LID-addressed direct chat: the phone form is the alternate",
        ),
        (
            {"remoteJid": PHONE, "remoteJidAlt": LID, "addressingMode": "pn"},
            False,
            {"senderId": PHONE, "senderPn": PHONE, "senderLid": LID},
            "phone-addressed direct chat: the LID is the alternate",
        ),
        (
            {"remoteJid": LID, "addressingMode": "lid"},
            False,
            {"senderId": LID, "senderPn": "", "senderLid": LID},
            "no alternate published: the chat is the sender",
        ),
        (
            {
                "remoteJid": GROUP,
                "participant": LID,
                "participantAlt": PHONE,
                "addressingMode": "lid",
            },
            True,
            {"senderId": LID, "senderPn": PHONE, "senderLid": LID},
            "LID group: senderId stays as addressed, the phone rides senderPn",
        ),
        (
            {
                "remoteJid": GROUP,
                "participant": PHONE,
                "participantAlt": LID,
                "addressingMode": "pn",
            },
            True,
            {"senderId": PHONE, "senderPn": PHONE, "senderLid": LID},
            "phone-addressed group",
        ),
        (
            {"remoteJid": LID, "remoteJidAlt": "6591234567:12@s.whatsapp.net"},
            False,
            {"senderId": PHONE, "senderPn": PHONE, "senderLid": LID},
            "device suffix is stripped",
        ),
    ],
)
def test_baileys7_keys(key, is_group, expected, why):
    assert _identity(key, is_group) == expected, why


# ── Baileys 6 key shapes still give the same answer ──────────────────────────


@needs_node
@pytest.mark.parametrize(
    ("key", "is_group", "expected"),
    [
        (
            {"remoteJid": LID, "senderPn": PHONE, "senderLid": LID},
            False,
            {"senderId": PHONE, "senderPn": PHONE, "senderLid": LID},
        ),
        (
            {"remoteJid": GROUP, "participant": LID, "participantPn": PHONE},
            True,
            {"senderId": LID, "senderPn": PHONE, "senderLid": LID},
        ),
        (
            {"remoteJid": PHONE},
            False,
            {"senderId": PHONE, "senderPn": PHONE, "senderLid": ""},
        ),
    ],
)
def test_baileys6_keys(key, is_group, expected):
    assert _identity(key, is_group) == expected


# ── LID → phone lookup ───────────────────────────────────────────────────────


@needs_node
def test_lookup_fills_the_phone_form_without_moving_sender_id():
    got = _node(
        f"const calls = [];\n"
        f"const r = await sender.resolveSenderIdentity({{ remoteJid: {json.dumps(LID)} }}, false,"
        f" async (lid) => {{ calls.push(lid); return '6591234567:0@s.whatsapp.net'; }});\n"
        "console.log(JSON.stringify({ r, calls }));"
    )
    assert got["calls"] == [LID]
    assert got["r"] == {"senderId": LID, "senderPn": PHONE, "senderLid": LID}


@needs_node
@pytest.mark.parametrize(
    ("lookup", "why"),
    [
        ("async () => { throw new Error('no mapping'); }", "a failing lookup"),
        ("async () => null", "an unknown LID"),
        ("async () => '123@hosted'", "an answer that is not a phone JID"),
    ],
)
def test_lookup_never_breaks_the_message(lookup, why):
    got = _node(
        f"console.log(JSON.stringify(await sender.resolveSenderIdentity("
        f"{{ remoteJid: {json.dumps(LID)} }}, false, {lookup})));"
    )
    assert got == {"senderId": LID, "senderPn": "", "senderLid": LID}, why


@needs_node
def test_lookup_is_skipped_when_the_phone_is_already_known():
    got = _node(
        f"let called = false;\n"
        f"const r = await sender.resolveSenderIdentity("
        f"{{ remoteJid: {json.dumps(LID)}, remoteJidAlt: {json.dumps(PHONE)} }}, false,"
        f" async () => {{ called = true; return null; }});\n"
        "console.log(JSON.stringify({ called, r }));"
    )
    assert got["called"] is False
    assert got["r"]["senderPn"] == PHONE


# ── End to end: a Baileys 7 key, through the bridge, into the allowlist ──────


@needs_node
def test_phone_allowlist_admits_a_lid_addressed_sender(tmp_path, monkeypatch):
    monkeypatch.setenv("LIONCLAW_HOME", str(tmp_path))
    adapter = WhatsAppAdapter(
        PlatformConfig(enabled=True, extra={"allowed_users": ["+65 9123 4567"]}),
        agent_name="andrew",
    )
    identity = _identity(
        {"remoteJid": GROUP, "participant": LID, "participantAlt": PHONE}, is_group=True
    )
    event = {"chatId": GROUP, "isGroup": True, **identity}
    assert adapter._is_allowed(event)
    assert adapter._sender_phone_jid(event) == PHONE

    stranger = _identity({"remoteJid": GROUP, "participant": "999@lid"}, is_group=True)
    assert not adapter._is_allowed({"chatId": GROUP, "isGroup": True, **stranger})


def test_bridge_imports_the_sender_module():
    """``index.js`` must take the identity from ``sender.js``, not re-derive it."""
    source = (SENDER_JS.parent / "index.js").read_text(encoding="utf-8")
    assert "require('./sender')" in source
    assert "senderPn ||" not in source  # the Baileys 6 read this module replaced


# ── bridge_dependencies_outdated ─────────────────────────────────────────────


def _bridge(tmp_path: Path, wanted: str, installed: str | None) -> Path:
    bridge = tmp_path / "bridge"
    bridge.mkdir()
    (bridge / "package.json").write_text(
        json.dumps({"dependencies": {"@whiskeysockets/baileys": f"^{wanted}"}})
    )
    (bridge / "package-lock.json").write_text(
        json.dumps(
            {
                "packages": {
                    "": {},
                    "node_modules/@whiskeysockets/baileys": {"version": wanted},
                }
            }
        )
    )
    if installed is not None:
        pkg = bridge / "node_modules" / "@whiskeysockets" / "baileys"
        pkg.mkdir(parents=True)
        (pkg / "package.json").write_text(json.dumps({"version": installed}))
    return bridge


def test_missing_node_modules_needs_an_install(tmp_path):
    assert bridge_dependencies_outdated(_bridge(tmp_path, "7.0.2", None))


def test_matching_install_is_kept(tmp_path):
    assert not bridge_dependencies_outdated(_bridge(tmp_path, "7.0.2", "7.0.2"))


def test_older_install_is_upgraded(tmp_path):
    assert bridge_dependencies_outdated(_bridge(tmp_path, "7.0.2", "6.7.24"))


def test_dependency_missing_from_node_modules_needs_an_install(tmp_path):
    bridge = _bridge(tmp_path, "7.0.2", None)
    (bridge / "node_modules").mkdir()
    assert bridge_dependencies_outdated(bridge)


def test_unreadable_lock_keeps_the_install(tmp_path):
    bridge = _bridge(tmp_path, "7.0.2", "6.7.24")
    (bridge / "package-lock.json").write_text("{not json")
    assert not bridge_dependencies_outdated(bridge)


def test_the_shipped_lock_pins_every_dependency():
    """Each dependency must appear in the lock, or the check above cannot see it."""
    bridge = SENDER_JS.parent
    manifest = json.loads((bridge / "package.json").read_text(encoding="utf-8"))
    lock = json.loads((bridge / "package-lock.json").read_text(encoding="utf-8"))
    for name in manifest["dependencies"]:
        assert lock["packages"].get(f"node_modules/{name}", {}).get("version"), name
