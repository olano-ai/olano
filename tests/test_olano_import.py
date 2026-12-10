"""The OpenClaw / Hermes Agent importer behind the ``olano-import`` skill.

The planner (``olano/skills/built_in/olano-import/scripts/olano_import.py``) is
a stdlib-only script an agent runs from its own workspace. These tests build
OpenClaw and Hermes Agent homes from the projects' real templates (copied into
``tests/fixtures/agent_import/``, see the README there) plus made-up content,
run the planner on them as a folder, a zip and an OpenClaw backup archive, and
check three promises: everything mappable is mapped, everything else is
reported, and no secret value ever reaches a file the planner writes. The last
test applies a plan through the real admin tools in a throwaway home.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import importlib.util
import json
import shlex
import sqlite3
import tarfile
import zipfile
from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "olano" / "skills" / "built_in" / "olano-import" / "scripts" / "olano_import.py"
FIXTURES = Path(__file__).parent / "fixtures" / "agent_import"
TEMPLATES = FIXTURES / "openclaw_templates"
NOW = "2026-12-10T09:00:00+00:00"

# Credential-shaped values, built at runtime so no literal ever sits in the repo.
FAKE_ANTHROPIC = "sk-ant-api03-" + "Q7" * 24
FAKE_OPENAI = "sk-proj-" + "Zx" * 24
FAKE_TELEGRAM = "7512345678:" + "AAH" + "k" * 32
FAKE_STRIPE = "sk_" + "live_" + "51Hc" * 6
FAKE_OPENROUTER = "sk-or-v1-" + "ab12" * 16
FAKE_WEATHER = "wx" + "9f3c" * 8
FAKES = (FAKE_ANTHROPIC, FAKE_OPENAI, FAKE_TELEGRAM, FAKE_STRIPE, FAKE_OPENROUTER, FAKE_WEATHER)


def _load_script() -> Any:
    spec = importlib.util.spec_from_file_location("olano_import_script", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


oi = _load_script()


def write(path: Path, content: str | bytes) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, bytes):
        path.write_bytes(content)
    else:
        path.write_text(content, encoding="utf-8")
    return path


def seeded(name: str) -> str:
    """A template exactly as OpenClaw writes it into a workspace (no frontmatter)."""
    text = (TEMPLATES / name).read_text("utf-8")
    end = text.index("\n---", 4)
    return text[end + 4 :].lstrip()


def hermes_default_soul() -> str:
    return (
        (FIXTURES / "hermes" / "default_soul.md").read_text("utf-8").replace("{EM_DASH}", "\u2014")
    )


def ms(stamp: str) -> int:
    return int(dt.datetime.fromisoformat(stamp).timestamp() * 1000)


# ── an OpenClaw home: Kittiwake Bindery (made up) ────────────────────────────

OPENCLAW_CONFIG = """// Kittiwake Bindery: Ines's assistants
{
  $include: "./agents.json5",
  env: { vars: { AIRTABLE_TOKEN: "${AIRTABLE_TOKEN}" } },
  auth: { profiles: { "anthropic:default": { provider: "anthropic", mode: "api_key" } } },
  channels: {
    telegram: { enabled: true, botToken: '<TELEGRAM>', allowFrom: ["482910377"], dmPolicy: "allowlist" },
    whatsapp: { enabled: true, allowFrom: ["+351912000111"] },
    irc: { enabled: true, server: "irc.example.org" },
    discord: { enabled: false, token: "unused" },
  },
  mcp: {
    servers: {
      airtable: {
        url: "https://mcp.airtable.example/mcp",
        transport: "streamable-http",
        headers: { Authorization: "Bearer ${AIRTABLE_TOKEN}" },
      },
      clock: { command: "uvx", args: ["mcp-server-time"] },
      retired: { url: "https://old.example/mcp", enabled: false },
    },
  },
  skills: { entries: { "invoice-drafts": { env: { STRIPE_API_KEY: '<STRIPE>' } } } },
}
"""

OPENCLAW_AGENTS = """{
  agents: {
    defaults: {
      workspace: "~/.openclaw/workspace",
      userTimezone: "Europe/Lisbon",
      model: { primary: "sonnet", fallbacks: ["openai/gpt-5.4-mini"] },
      models: { "anthropic/claude-sonnet-4-6": { alias: "sonnet" } },
    },
    entries: {
      main: {
        default: true,
        identity: { name: "Quire", emoji: "\\u{1F4DA}", theme: "a patient bookbinder's apprentice" },
      },
      orders: {
        workspace: "~/.openclaw/workspace-orders",
        identity: { name: "Tally" },
        model: "openai/gpt-5.4-mini",
        skills: ["invoice-drafts", "weather"],
      },
    },
  },
}
"""


def make_openclaw(root: Path) -> Path:
    home = root / ".openclaw"
    write(
        home / "openclaw.json",
        OPENCLAW_CONFIG.replace("<TELEGRAM>", FAKE_TELEGRAM).replace("<STRIPE>", FAKE_STRIPE),
    )
    write(home / "agents.json5", OPENCLAW_AGENTS.replace("\\u{1F4DA}", "\U0001f4da"))
    write(home / ".env", f"ANTHROPIC_API_KEY={FAKE_ANTHROPIC}\nOPENAI_API_KEY={FAKE_OPENAI}\n")

    ws = home / "workspace"
    write(
        ws / "AGENTS.md",
        seeded("AGENTS.md") + "\n## Bindery rules\n\n- Quote every repair in euros, VAT included.\n"
        "- Never promise a turnaround under ten working days in December.\n",
    )
    write(
        ws / "SOUL.md",
        "# SOUL.md - Who You Are\n\nYou are Quire, the front desk of Kittiwake Bindery in "
        "Porto. Warm, exact about prices, never pushy.\n",
    )
    write(
        ws / "USER.md",
        "# USER.md - User Model\n\n## Directives\n\n- Always call Ines by her first name.\n"
        "- Prefer short replies on Telegram.\n- Never book repairs on Sundays.\n",
    )
    for stock in ("IDENTITY.md", "TOOLS.md", "BOOTSTRAP.md"):
        write(ws / stock, seeded(stock))
    write(ws / "HEARTBEAT.md", "# Checks\n\n- Look at the repair queue for jobs due tomorrow.\n")
    write(
        ws / "MEMORY.md",
        "# MEMORY.md\n\n- Leather comes from Couros do Norte; order on Tuesdays.\n"
        f"- An old key pasted here by mistake: {FAKE_ANTHROPIC}\n",
    )
    write(ws / "memory" / "2026-12-09.md", "- Rebacked the 1911 atlas for Mr Sousa.\n")
    write(ws / "memory" / "2026-12-01.md", "- Ordered 40 sheets of marbled paper.\n")
    write(ws / "memory" / "2026-10-14.md", "- Closed for the Feira do Livro.\n")
    write(ws / "memory" / "main.sqlite", b"SQLite format 3\x00" + b"\x00" * 64)
    write(ws / "memory" / "dreaming" / "2026-12-08.md", "- Idea: a December gift-wrap service.\n")
    write(ws / ".learnings" / "LEARNINGS.md", "- Customers ask for photos before and after.\n")
    write(ws / "quotes" / "2026-q4.csv", "customer,item,eur\nSousa,atlas reback,180\n")
    write(ws / "CORE_VIBES.md", "Keep it calm.\n")
    write(ws / ".env", f"TELEGRAM_BOT_TOKEN={FAKE_TELEGRAM}\nSHOP_NAME=Kittiwake\n")
    write(ws / ".openclaw" / "workspace-state.json", "{}")
    write(
        ws / "skills" / "repair-quotes" / "SKILL.md",
        "---\nname: repair-quotes\ndescription: Price a binding repair: cloth, leather or a new"
        " spine\n---\n\nUse the table.\n",
    )
    write(ws / "skills" / "repair-quotes" / "scripts" / "estimate.py", "print('estimate')\n")
    write(ws / "skills" / "sizes" / "SKILL.md", "# Paper sizes\n\nA4, A5, octavo, quarto.\n")

    orders = home / "workspace-orders"
    write(orders / "SOUL.md", "# SOUL.md - Who You Are\n\nYou are Tally. You keep the books.\n")
    write(orders / "MEMORY.md", "- Invoices go out on the 1st and the 15th.\n")
    write(orders / "memory" / "2026-12-08.md", "- Sent 6 invoices.\n")
    write(
        home / "skills" / "invoice-drafts" / "SKILL.md",
        "---\nname: invoice-drafts\ndescription: Draft an invoice\n---\n\nDraft it.\n",
    )
    jobs = {
        "version": 1,
        "jobs": [
            {
                "id": "j1",
                "agentId": "main",
                "name": "Morning queue",
                "enabled": True,
                "schedule": {"kind": "cron", "expr": "0 8 * * 1-5", "tz": "Europe/Lisbon"},
                "payload": {"kind": "agentTurn", "message": "List the repairs due this week."},
                "delivery": {"mode": "announce", "channel": "telegram", "to": "482910377"},
            },
            {
                "id": "j2",
                "agentId": "orders",
                "name": "Invoice sweep",
                "schedule": {
                    "kind": "every",
                    "everyMs": 7_200_000,
                    "anchorMs": ms("2026-12-01T09:15:00+00:00"),
                },
                "payload": {"kind": "agentTurn", "message": "Draft invoices for finished repairs."},
            },
            {
                "id": "j3",
                "agentId": "main",
                "name": "Fair reminder",
                "schedule": {"kind": "at", "at": "2027-01-15T10:00:00Z"},
                "payload": {"kind": "systemEvent", "text": "Remind Ines about the book fair."},
            },
            {
                "id": "j4",
                "agentId": "main",
                "name": "Past one-off",
                "schedule": {"kind": "at", "at": "2026-11-01T10:00:00Z"},
                "payload": {"kind": "agentTurn", "message": "Old."},
            },
            {
                "id": "j5",
                "agentId": "main",
                "name": "Nightly backup",
                "schedule": {"kind": "cron", "expr": "0 3 * * *"},
                "payload": {"kind": "command", "argv": ["tar", "czf", "backup.tgz", "."]},
            },
        ],
    }
    write(home / "cron" / "jobs.json", json.dumps(jobs))
    state = home / "state" / "openclaw.sqlite"
    state.parent.mkdir(parents=True)
    con = sqlite3.connect(state)
    con.execute(
        "CREATE TABLE cron_jobs (job_id TEXT PRIMARY KEY, name TEXT, enabled INTEGER, "
        "agent_id TEXT, payload_kind TEXT, job_json TEXT, state_json TEXT, sort_order INTEGER)"
    )
    for order, (job_id, enabled, expr, message) in enumerate(
        [
            ("s1", 0, "0 30 9 * * 1", "Count the stock of book cloth."),
            ("s2", 1, "0 9 L * *", "Month-end summary."),
        ]
    ):
        job = {
            "id": job_id,
            "name": f"State job {job_id}",
            "schedule": {"kind": "cron", "expr": expr},
            "payload": {"kind": "agentTurn", "message": message},
        }
        con.execute(
            "INSERT INTO cron_jobs VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (job_id, job["name"], enabled, "main", "agentTurn", json.dumps(job), "{}", order),
        )
    con.commit()
    con.close()
    write(home / "credentials" / "whatsapp" / "default" / "creds.json", '{"me": "x"}')
    write(home / "agents" / "main" / "agent" / "auth-profiles.json", '{"profiles": {}}')
    write(home / "agents" / "main" / "sessions" / "s1.jsonl", '{"role": "user"}\n')
    return home


def run_plan(export: Path, out: Path, *extra: str) -> dict[str, Any]:
    code = oi.main(["plan", str(export), "--out", str(out), "--now", NOW, "--quiet", *extra])
    assert code == 0
    return json.loads((out / "plan.json").read_text("utf-8"))


def staged_files(out: Path, agent: str) -> set[str]:
    base = out / "agents" / agent / "workspace"
    return {p.relative_to(base).as_posix() for p in base.rglob("*") if p.is_file()}


def assert_no_secret_values(out: Path) -> None:
    for path in out.rglob("*"):
        if path.is_file():
            data = path.read_bytes()
            for fake in FAKES:
                assert fake.encode() not in data, f"{fake[:12]}... leaked into {path}"


@pytest.fixture
def openclaw_home(tmp_path: Path) -> Path:
    return make_openclaw(tmp_path / "export")


def test_openclaw_plan_maps_agents_models_and_identity(openclaw_home, tmp_path):
    plan = run_plan(openclaw_home, tmp_path / "out", "--connected", "anthropic")

    assert plan["generator"] == "olano-import"
    assert plan["source"]["kind"] == "openclaw"
    agents = {a["source_id"]: a for a in plan["agents"]}
    assert agents["main"]["name"] == "quire"
    assert agents["orders"]["name"] == "tally"
    # The alias "sonnet" resolves through agents.defaults.models.
    assert agents["main"]["model"] == "anthropic:claude-sonnet-4-6"
    # openai is not connected and no default was given: Olano picks.
    assert agents["orders"]["model"] == ""
    assert "openai" in agents["orders"]["model_note"]
    identity = (tmp_path / "out" / "agents" / "quire" / "workspace" / "IDENTITY.md").read_text()
    assert "**Name:** Quire" in identity
    assert "\U0001f4da" in identity


def test_openclaw_persona_and_memory_land_where_olano_reads_them(openclaw_home, tmp_path):
    out = tmp_path / "out"
    run_plan(openclaw_home, out, "--connected", "anthropic")

    files = staged_files(out, "quire")
    assert {"SOUL.md", "USER.md", "AGENTS.md", "IDENTITY.md", "MEMORY.md"} <= files
    # Stock templates carry no intent of the person's and are left behind.
    assert "TOOLS.md" not in files and "BOOTSTRAP.md" not in files
    # Daily notes: the last two weeks where the prompt reads them, older ones searchable.
    assert {"memories/2026-12-09.md", "memories/2026-12-01.md"} <= files
    kb = "knowledgebase/imported-openclaw"
    assert f"{kb}/memory/2026-10-14.md" in files
    assert f"{kb}/memory/dreaming/2026-12-08.md" in files
    assert f"{kb}/learnings/LEARNINGS.md" in files
    assert f"{kb}/HEARTBEAT.md" in files
    assert f"{kb}/AGENTS.md" in files
    # A name Olano gives its own meaning moves one folder down.
    assert "imported-openclaw/CORE_VIBES.md" in files and "CORE_VIBES.md" not in files
    assert "quotes/2026-q4.csv" in files
    # Never copied: the search index, credentials, OpenClaw's own state, skills as files.
    assert not any(f.endswith(".sqlite") for f in files)
    assert ".env" not in files
    assert not any(f.startswith((".openclaw/", "skills/")) for f in files)
    # The orders agent gets its own workspace, not the main one's files; its
    # identity comes from openclaw.json.
    assert staged_files(out, "tally") == {
        "SOUL.md",
        "MEMORY.md",
        "IDENTITY.md",
        "memories/2026-12-08.md",
    }


def test_customized_agents_md_keeps_only_what_the_person_wrote(openclaw_home, tmp_path):
    out = tmp_path / "out"
    run_plan(openclaw_home, out)

    kept = (out / "agents" / "quire" / "workspace" / "AGENTS.md").read_text()
    assert "## Bindery rules" in kept
    assert "## Red Lines" not in kept and "## Memory" not in kept
    original = out / "agents" / "quire" / "workspace" / "knowledgebase/imported-openclaw/AGENTS.md"
    assert "## Red Lines" in original.read_text()


def test_openclaw_schedules_keep_their_timezone_and_standard_cron(openclaw_home, tmp_path):
    plan = run_plan(openclaw_home, tmp_path / "out", "--connected", "anthropic")
    agents = {a["source_id"]: a for a in plan["agents"]}
    jobs = {j["name"]: j for j in agents["main"]["schedules"]}

    morning = jobs["Morning queue"]
    assert morning["schedule"] == "0 8 * * 1-5"
    assert morning["timezone"] == "Europe/Lisbon"
    assert any("telegram" in note for note in morning["notes"])
    assert jobs["Fair reminder"]["run_at"].startswith("2027-01-15T10:00:00")
    # Six-field cron loses its seconds; the user timezone fills in; paused stays paused.
    stock = jobs["State job s1"]
    assert stock["schedule"] == "30 9 * * 1"
    assert stock["timezone"] == "Europe/Lisbon"
    assert stock["paused"] is True
    sweep = agents["orders"]["schedules"][0]
    assert sweep["schedule"] == "15 */2 * * *"

    reported = "\n".join(plan["not_imported"])
    assert "Past one-off" in reported
    assert "Nightly backup" in reported
    assert "State job s2" in reported  # "L" has no standard-cron equivalent

    steps = plan["steps"]
    pause = next(s for s in steps if s["tool"] == "olano_scheduler_update")
    creator = steps[pause["uses_result_of"] - 1]
    assert creator["tool"] == "olano_scheduler_create"
    assert creator["args"]["name"] == "State job s1"
    assert pause["args"] == {"task_id": f"<id from step {creator['n']}>", "enabled": False}


def test_openclaw_steps_are_ordered_and_use_the_staged_folder(openclaw_home, tmp_path):
    out = tmp_path / "out"
    plan = run_plan(openclaw_home, out, "--connected", "anthropic")
    tools = [s["tool"] for s in plan["steps"]]

    assert tools[0] == "olano_create_agent"
    assert tools[-1] == "olano_start_agent"
    first_start = tools.index("olano_start_agent")
    assert set(tools[:first_start]) >= {
        "olano_create_agent",
        "olano_write_agent_file",
        "olano_install_skill",
        "olano_add_mcp_server",
        "olano_scheduler_create",
    }
    write_step = next(s for s in plan["steps"] if s["tool"] == "olano_write_agent_file")
    assert write_step["args"]["path"] == ""
    assert Path(write_step["args"]["source"]).is_dir()
    for step in plan["steps"]:
        if step["tool"] == "olano_install_skill":
            skill_md = Path(step["args"]["source_dir"]) / "SKILL.md"
            assert skill_md.is_file()
            assert oi.frontmatter(skill_md.read_text())["name"] == skill_md.parent.name
            assert step["args"]["overwrite"] is False
            # Strict YAML, the way the agent's skill loader reads it: a skill it
            # cannot parse is skipped without a word.
            meta = yaml.safe_load(skill_md.read_text().split("---\n")[1])
            assert meta["name"] == skill_md.parent.name
            if meta["name"] == "repair-quotes":
                assert meta["description"] == (
                    "Price a binding repair: cloth, leather or a new spine"
                )
    skills = {s["name"] for a in plan["agents"] for s in a["skills"]}
    assert skills == {"repair-quotes", "sizes", "invoice-drafts"}
    assert "weather" in "\n".join(plan["not_imported"])  # an OpenClaw built-in


def test_openclaw_channels_mcp_and_secrets(openclaw_home, tmp_path):
    out = tmp_path / "out"
    plan = run_plan(openclaw_home, out, "--connected", "anthropic")
    create = next(s for s in plan["steps"] if s["tool"] == "olano_create_agent")

    assert create["args"]["extra"]["channels"] == [
        {"type": "telegram", "allowed_users": [482910377]}
    ]
    afters = [(a["tool"], a["args"]) for a in plan["after"]]
    assert (
        "magic_link_request_secret",
        {
            "name": "TELEGRAM_BOT_TOKEN",
            "agent": "quire",
            "reason": "Connects quire to Telegram.",
        },
    ) in afters
    assert ("magic_link_connect_channels", {"platforms": "whatsapp", "agent": "quire"}) in afters
    assert "Channel 'irc'" in "\n".join(plan["not_imported"])

    servers = {
        s["args"]["url"]: s["args"] for s in plan["steps"] if s["tool"] == "olano_add_mcp_server"
    }
    airtable = servers["https://mcp.airtable.example/mcp"]
    assert airtable["transport"] == "http"
    assert airtable["headers"] == {"Authorization": "Bearer ${vault:AIRTABLE_TOKEN}"}
    assert servers["clock"]["transport"] == "stdio"
    assert "https://old.example/mcp" not in servers

    names = {s["name"] for s in plan["credentials_to_enter"]}
    assert {"TELEGRAM_BOT_TOKEN", "AIRTABLE_TOKEN", "STRIPE_API_KEY", "OPENAI_API_KEY"} <= names
    # A value both agents use is asked for once, for all of them.
    stripe = [s for s in plan["credentials_to_enter"] if s["name"] == "STRIPE_API_KEY"]
    assert len(stripe) == 1 and "agent" not in stripe[0]
    # anthropic is connected here, so its key is not asked for again.
    assert not any(a["args"].get("provider") == "anthropic" for a in plan["after"] if a["args"])
    assert ("magic_link_request_secret", {"provider": "openai"}) in afters
    assert_no_secret_values(out)
    redacted = {r["file"]: r["kinds"] for r in plan["redactions"]}
    assert redacted["MEMORY.md"] == ["anthropic key"]


def test_plan_markdown_lists_what_moves_and_what_does_not(openclaw_home, tmp_path):
    out = tmp_path / "out"
    run_plan(openclaw_home, out, "--connected", "anthropic")
    text = (out / "plan.md").read_text()

    assert text.startswith("# Import plan: OpenClaw export")
    assert "## quire (from OpenClaw 'main')" in text
    assert "## Secrets to enter again (never copied)" in text
    assert "## Not imported" in text
    assert text.rstrip().endswith("Reply yes to apply, or tell me what to change.")
    assert "\u2014" not in text


def test_zip_and_folder_exports_plan_the_same(openclaw_home, tmp_path):
    archive = tmp_path / "openclaw-export.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        for path in openclaw_home.rglob("*"):
            if path.is_file():
                zf.write(path, Path(".openclaw") / path.relative_to(openclaw_home))
    from_zip = run_plan(archive, tmp_path / "zip-out", "--connected", "anthropic")
    from_dir = run_plan(openclaw_home, tmp_path / "dir-out", "--connected", "anthropic")

    def shape(plan: dict[str, Any]) -> list[Any]:
        return [(a["name"], a["model"], a["files"], len(a["schedules"])) for a in plan["agents"]]

    assert shape(from_zip) == shape(from_dir)
    assert staged_files(tmp_path / "zip-out", "quire") == staged_files(
        tmp_path / "dir-out", "quire"
    )


def test_openclaw_backup_archive_is_read_through_its_manifest(openclaw_home, tmp_path):
    archive = tmp_path / "2026-12-10-openclaw-backup.tar.gz"
    root = "2026-12-10T08-00-00.000Z-openclaw-backup"
    manifest = {
        "schemaVersion": 1,
        "paths": {
            "stateDir": "/home/ines/.openclaw",
            "configPath": "/home/ines/.openclaw/openclaw.json",
            "workspaceDirs": ["/home/ines/.openclaw/workspace"],
        },
    }
    manifest_file = write(tmp_path / "manifest.json", json.dumps(manifest))
    with tarfile.open(archive, "w:gz") as tf:
        tf.add(manifest_file, f"{root}/manifest.json")
        for path in openclaw_home.rglob("*"):
            if path.is_file():
                rel = path.relative_to(openclaw_home).as_posix()
                tf.add(path, f"{root}/payload/posix/home/ines/.openclaw/{rel}")
    plan = run_plan(archive, tmp_path / "out", "--connected", "anthropic")

    assert {a["name"] for a in plan["agents"]} == {"quire", "tally"}
    assert "SOUL.md" in staged_files(tmp_path / "out", "quire")


def test_unsafe_archive_members_are_skipped_and_reported(tmp_path):
    archive = tmp_path / "bad.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr(".openclaw/openclaw.json", "{}")
        zf.writestr(".openclaw/workspace/SOUL.md", "# Soul\n\nCustom soul.\n")
        zf.writestr("../escape.md", "outside")
        zf.writestr("/etc/absolute.md", "absolute")
        link = zipfile.ZipInfo(".openclaw/workspace/link.md")
        link.external_attr = (0o120777 << 16) | 0x10
        zf.writestr(link, "/etc/passwd")
    out = tmp_path / "out"
    plan = run_plan(archive, out)

    reported = "\n".join(plan["not_imported"])
    assert "../escape.md: unsafe path" in reported
    assert "/etc/absolute.md: unsafe path" in reported
    assert ".openclaw/workspace/link.md: symlink" in reported
    assert staged_files(out, "openclaw") == {"SOUL.md"}
    assert not (tmp_path / "escape.md").exists()


def test_every_upstream_template_is_recognised_as_stock():
    for path in TEMPLATES.glob("*.md"):
        raw = path.read_text("utf-8")
        assert oi.is_stock(path.name, raw), path.name
        assert oi.is_stock(path.name, seeded(path.name)), path.name
    assert oi.is_stock("SOUL.md", hermes_default_soul())
    assert not oi.is_stock("SOUL.md", seeded("SOUL.md") + "\nAlso: speak Portuguese.\n")


def test_a_bare_workspace_with_only_templates_imports_nothing_personal(tmp_path):
    ws = tmp_path / "workspace"
    for name in ("AGENTS.md", "SOUL.md", "USER.md", "IDENTITY.md"):
        write(ws / name, seeded(name))
    write(ws / "memory" / "2026-12-09.md", "- First day.\n")
    plan = run_plan(ws, tmp_path / "out")

    assert plan["agents"][0]["name"] == "openclaw"
    assert plan["agents"][0]["persona"] == []
    assert staged_files(tmp_path / "out", "openclaw") == {"memories/2026-12-09.md"}


@pytest.mark.parametrize(
    ("expr", "expected"),
    [
        ("0 9 * * 1-5", "0 9 * * 1-5"),
        ("0 0 9 * * 1-5", "0 9 * * 1-5"),
        ("@daily", "0 0 * * *"),
        ("@weekly", "0 0 * * 0"),
        ("0 9 ? * MON", "0 9 * * MON"),
        ("0 0 9 * * MON *", "0 9 * * MON"),
        ("0 9 L * *", None),
        ("0 9 * * 5#3", None),
        ("@reboot", None),
        ("not a cron", None),
    ],
)
def test_cron_expressions_become_standard_five_field_cron(expr, expected):
    assert oi.standard_cron(expr)[0] == expected


def test_cron_naming_both_day_fields_is_flagged():
    cron, notes = oi.standard_cron("0 9 1 * 1")
    assert cron == "0 9 1 * 1"
    assert any("both" in note for note in notes)


def test_intervals_become_cron_only_when_cron_can_say_it():
    anchor = dt.datetime(2026, 12, 6, 7, 30, tzinfo=dt.timezone.utc)  # a Sunday
    assert oi.interval_cron(15, anchor) == "*/15 * * * *"
    assert oi.interval_cron(1, anchor) == "* * * * *"
    assert oi.interval_cron(120, anchor) == "30 */2 * * *"
    assert oi.interval_cron(60, anchor) == "30 * * * *"
    assert oi.interval_cron(1440, anchor) == "30 7 * * *"
    assert oi.interval_cron(10080, anchor) == "30 7 * * 0"
    assert oi.interval_cron(90, anchor) is None
    assert oi.interval_cron(0.5, anchor) is None


def test_json5_reader_handles_openclaw_syntax(tmp_path):
    text = """// comment
    {
      unquoted: 'single',
      "double": "a\\"b",
      hex: 0x1F, neg: -2, frac: .5,
      list: [1, 2, ],  /* block */
      url: "https://example.org//path",
    }"""
    assert oi.parse_json5(text) == {
        "unquoted": "single",
        "double": 'a"b',
        "hex": 31,
        "neg": -2,
        "frac": 0.5,
        "list": [1, 2],
        "url": "https://example.org//path",
    }
    with pytest.raises(ValueError):
        oi.parse_json5("{a: }")


def test_names_avoid_existing_agents_and_follow_renames(openclaw_home, tmp_path):
    plan = run_plan(
        openclaw_home,
        tmp_path / "out",
        "--existing",
        "Quire,agentfather",
        "--rename",
        "orders=books",
        "--model",
        "orders=anthropic:claude-haiku-4-5",
    )
    agents = {a["source_id"]: a for a in plan["agents"]}
    assert agents["main"]["name"] == "quire-2"
    assert agents["orders"]["name"] == "books"
    assert agents["orders"]["model"] == "anthropic:claude-haiku-4-5"


def test_staging_folder_rules_and_cleanup(openclaw_home, tmp_path):
    busy = write(tmp_path / "busy" / "notes.txt", "mine").parent
    assert oi.main(["plan", str(openclaw_home), "--out", str(busy), "--quiet"]) == 2
    assert oi.main(["plan", str(openclaw_home), "--out", str(openclaw_home / "x"), "--quiet"]) == 2

    out = tmp_path / "out"
    run_plan(openclaw_home, out)
    run_plan(openclaw_home, out)  # a planner's own staging folder may be reused
    assert oi.main(["cleanup", str(busy)]) == 2
    assert busy.exists()
    assert oi.main(["cleanup", str(out), "--export", str(tmp_path / "other")]) == 2
    assert not out.exists()  # the staging folder goes first, the wrong export stays
    run_plan(openclaw_home, out)
    assert oi.main(["cleanup", str(out), "--export", str(openclaw_home)]) == 0
    assert not out.exists() and not openclaw_home.exists()


def test_the_plan_says_how_the_import_ends(openclaw_home, tmp_path):
    """The model applying a plan follows the file in front of it, so the plan
    carries the end of the import too: which file each check reads (by its path
    inside the agent's workspace), the last message, and the cleanup command."""
    out = tmp_path / "my out"
    plan = run_plan(openclaw_home, out, "--connected", "anthropic")
    finish = plan["finish"]

    checks = {c["agent"]: c for c in finish["check"]}
    assert set(checks) == {a["name"] for a in plan["agents"]}
    for name, check in checks.items():
        assert check["then"].startswith("olano_test_agent")
        if "read" in check:
            path = check["read"]["args"]["path"]
            assert check["read"]["tool"] == "olano_read_agent_file"
            assert check["read"]["args"]["agent"] == name
            assert path in staged_files(out, name)
    main = next(a["name"] for a in plan["agents"] if a["source_id"] == "main")
    assert checks[main]["read"]["args"]["path"] == "MEMORY.md"
    assert "delete the staging folder and the uploaded export" in finish["last_message"]

    md = (out / "plan.md").read_text("utf-8")
    assert "ask whether to delete the import's working folder and the uploaded export" in md
    assert md.rstrip().endswith("Reply yes to apply, or tell me what to change.")

    # Ready to run once the person says yes, spaces in paths included.
    argv = shlex.split(finish["cleanup_once_they_say_yes"])
    assert argv[:2] == ["python3", str(SCRIPT.resolve())]
    assert argv[2:] == ["cleanup", str(out.resolve()), "--export", str(openclaw_home.resolve())]
    assert oi.main(argv[2:]) == 0
    assert not out.exists() and not openclaw_home.exists()


def test_a_check_falls_back_to_the_newest_daily_note(tmp_path):
    home = tmp_path / "export"
    write(home / "openclaw.json", "{}")
    write(home / "workspace" / "memory" / "2026-12-08.md", "- Gate code changed.\n")
    write(home / "workspace" / "memory" / "2026-12-09.md", "- Van booked for its MOT.\n")
    plan = run_plan(home, tmp_path / "out")

    (check,) = plan["finish"]["check"]
    assert check["read"]["args"]["path"] == "memories/2026-12-09.md"


# ── a Hermes Agent home: Coralline Dive Co. (made up) ────────────────────────


def hermes_skill_digest(skill_dir: Path) -> str:
    """Hermes Agent's own rule (tools/skills_sync.py), written out independently."""
    digest = hashlib.md5(usedforsecurity=False)
    for path in sorted(p for p in skill_dir.rglob("*") if p.is_file()):
        rel = path.relative_to(skill_dir)
        digest.update(str(rel).encode("utf-8"))
        digest.update(path.read_bytes())
    return digest.hexdigest()


def make_hermes(root: Path) -> Path:
    home = root / ".hermes"
    config = (FIXTURES / "hermes" / "cli-config.yaml").read_text("utf-8")
    write(home / "config.yaml", config)
    write(
        home / ".env",
        f"OPENROUTER_API_KEY={FAKE_OPENROUTER}\n"
        f"TELEGRAM_BOT_TOKEN={FAKE_TELEGRAM}\n"
        "TELEGRAM_ALLOWED_USERS=5550001,5550002\n"
        "TELEGRAM_HOME_CHANNEL=5550001\n"
        "SIGNAL_HTTP_URL=http://127.0.0.1:8080\n"
        "SIGNAL_ACCOUNT=+639170000000\n"
        "YUANBAO_APP_ID=abc123\n"
        "HERMES_TIMEZONE=Asia/Manila\n"
        f"WEATHER_API_KEY={FAKE_WEATHER}\n",
    )
    write(
        home / "SOUL.md",
        "You are Reefnote, the booking desk of Coralline Dive Co. in Moalboal. "
        "Safety first, then fun. Quote prices in pesos.\n",
    )
    write(
        home / "memories" / "MEMORY.md",
        "Boat Sardina seats 12 divers.\n§\nNitrox fills need 24 hours notice.\n§\n"
        "Priya prefers voice notes after 6pm.\nKeep them under a minute.\n",
    )
    write(
        home / "memories" / "USER.md",
        "Priya Lindqvist owns Coralline Dive Co.\n§\nTomas Achterberg runs the morning boat.\n",
    )
    skills = home / "skills"
    bundled = write(
        skills / "diving" / "dive-log" / "SKILL.md",
        "---\nname: dive-log\ndescription: Log a dive\n---\n\nLog it.\n",
    ).parent
    write(bundled / "references" / "table.md", "| depth | time |\n")
    changed = write(
        skills / "productivity" / "notes" / "SKILL.md",
        "---\nname: notes\ndescription: Notes\n---\n\nEdited by Priya.\n",
    ).parent
    write(skills / "weather" / "SKILL.md", "---\nname: weather\ndescription: Weather\n---\n")
    write(
        skills / "bookings" / "tide-check" / "SKILL.md",
        "---\nname: tide-check\ndescription: Check tides\n---\n\nRead the tide table.\n",
    )
    write(skills / ".hub" / "lock.json", "{}")
    write(
        skills / ".bundled_manifest",
        f"dive-log:{hermes_skill_digest(bundled)}\nweather\nnotes:{'0' * 32}\n",
    )
    assert hermes_skill_digest(changed) != "0" * 32
    jobs = [
        {
            "id": "h1",
            "name": "Tide report",
            "prompt": "Post tomorrow's tides for Pescador Island.",
            "skills": ["tide-check"],
            "schedule": {"kind": "cron", "expr": "0 18 * * *", "display": "0 18 * * *"},
            "enabled": True,
            "state": "scheduled",
            "deliver": "telegram:5550001",
        },
        {
            "id": "h2",
            "name": "Gear check",
            "prompt": "Ask Tomas for the gear count.",
            "schedule": {"kind": "interval", "minutes": 30},
            "next_run_at": "2026-12-10T09:00:00+08:00",
        },
        {
            "id": "h3",
            "name": "Season opener",
            "prompt": "Announce the whale shark season.",
            "schedule": {"kind": "once", "run_at": "2027-03-01T08:00:00+08:00"},
            "repeat": {"times": 1, "completed": 0},
        },
        {
            "id": "h4",
            "name": "Weekly digest",
            "prompt": "Write the weekly digest.",
            "schedule": {"kind": "cron", "expr": "0 9 * * 1"},
            "enabled": False,
            "state": "paused",
            "timezone": "Asia/Manila",
        },
        {
            "id": "h5",
            "name": "Disk monitor",
            "script": "check_disk.sh",
            "no_agent": True,
            "schedule": {"kind": "interval", "minutes": 60},
        },
        {
            "id": "h6",
            "name": "Refresher reminders",
            "prompt": "Remind the instructors about the refresher course.",
            "schedule": {"kind": "cron", "expr": "0 10 * * 3"},
            "repeat": {"times": 3, "completed": 1},
        },
        {
            "id": "h7",
            "name": "Finished run",
            "prompt": "Done already.",
            "schedule": {"kind": "cron", "expr": "0 10 * * 3"},
            "repeat": {"times": 2, "completed": 2},
        },
    ]
    write(home / "cron" / "jobs.json", json.dumps({"jobs": jobs, "updated_at": NOW}))
    write(home / "auth.json", '{"providers": {"nous": {"token": "x"}}}')
    write(home / "sessions" / "20261209.jsonl", "{}\n")
    write(home / "state.db", b"SQLite format 3\x00")
    profile = home / "profiles" / "bookings"
    write(
        profile / "config.yaml",
        'model:\n  default: "gemini-3-flash"\n  provider: "gemini"\ntimezone: Asia/Manila\n',
    )
    write(profile / "SOUL.md", hermes_default_soul())
    write(profile / "memories" / "MEMORY.md", "Bookings open at 7am.\n")
    return home


@pytest.fixture
def hermes_home(tmp_path: Path) -> Path:
    return make_hermes(tmp_path / "export")


def test_yaml_reader_matches_pyyaml_on_the_hermes_example_config():
    text = (FIXTURES / "hermes" / "cli-config.yaml").read_text("utf-8")
    assert oi.parse_yaml(text) == yaml.safe_load(text)


def test_yaml_reader_block_text_and_flow_collections():
    text = (
        "a: |\n  line one\n  line two\nb: >-\n  folded\n  text\n"
        "c: {x: 1, y: [true, ~]}\nd:\n  - k: v\n    w: 2\n  - plain\n"
    )
    assert oi.parse_yaml(text) == yaml.safe_load(text)


def test_hermes_plan_maps_profiles_persona_and_memory(hermes_home, tmp_path):
    out = tmp_path / "out"
    plan = run_plan(
        hermes_home,
        out,
        "--connected",
        "openrouter,anthropic",
        "--default-model",
        "anthropic:claude-haiku-4-5",
    )
    agents = {a["source_id"]: a for a in plan["agents"]}

    # The default profile takes the name its SOUL.md gives ("You are Reefnote, ...").
    assert agents["default"]["name"] == "reefnote"
    assert agents["default"]["display_name"] == "Reefnote"
    assert agents["bookings"]["name"] == "bookings"
    # provider "auto" with an OpenRouter key keeps the OpenRouter route.
    assert agents["default"]["model"] == "openrouter:anthropic/claude-opus-4.6"
    # gemini is not connected here, so the default stands in and the note says why.
    assert agents["bookings"]["model"] == "anthropic:claude-haiku-4-5"
    assert "google_genai" in agents["bookings"]["model_note"]

    files = staged_files(out, "reefnote")
    assert {"SOUL.md", "MEMORY.md", "USER.md"} <= files
    memory = (out / "agents" / "reefnote" / "workspace" / "MEMORY.md").read_text()
    assert "## Moved from Hermes Agent" in memory
    assert "- Nitrox fills need 24 hours notice." in memory
    assert "  Keep them under a minute." in memory
    assert agents["default"]["memory"]["entries"] == 3
    # The stock Hermes persona is left behind, and a profile without its own
    # .env brings no channels (Hermes never shares the root's with it).
    assert "SOUL.md" not in staged_files(out, "bookings")
    assert agents["bookings"]["channels"] == [] and agents["bookings"]["channel_notes"] == []


def test_plan_warns_when_the_provider_values_look_guessed(hermes_home, tmp_path):
    # The real run's first plan passed a default model the box could not run.
    guessed = run_plan(
        hermes_home,
        tmp_path / "a",
        "--connected",
        "openai",
        "--default-model",
        "olano:turbo",
    )
    assert any("olano:turbo is from olano" in w for w in guessed["warnings"])

    none_given = run_plan(hermes_home, tmp_path / "b")
    assert any("No connected providers were given" in w for w in none_given["warnings"])

    right = run_plan(
        hermes_home,
        tmp_path / "c",
        "--connected",
        "openai",
        "--default-model",
        "openai:gpt-6-luna",
    )
    assert not any("connected" in w for w in right["warnings"])


def test_hermes_system_prompt_names_only_the_persona_files_present(hermes_home, tmp_path):
    plan = run_plan(hermes_home, tmp_path / "out")
    prompt = plan["agents"][0]["system_prompt"]

    # Hermes has no IDENTITY.md, so the prompt must not point at one.
    assert "Your persona is in SOUL.md." in prompt
    assert "IDENTITY.md" not in prompt


def test_hermes_default_profile_without_a_named_persona_stays_hermes(tmp_path):
    home = tmp_path / "export" / ".hermes"
    write(home / "config.yaml", "model:\n  default: gpt-6-luna\n  provider: openai\n")
    write(home / "SOUL.md", "Be brief. Quote prices in pesos.\n")
    plan = run_plan(home, tmp_path / "out")

    assert plan["agents"][0]["name"] == "hermes"
    assert plan["agents"][0]["display_name"] == "Hermes"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("You are Tock, the front counter of a repair shop.", "Tock"),
        ("# Soul\n\nYou're Marigold. Keep it short.", "Marigold"),
        ("**Your name is Pip-2.** Answer in English.", "Pip-2"),
        ("You are a helpful assistant.", ""),
        ("You are Hermes, made by Nous Research.", ""),
        ("Be brief.\nYou are Tock.", ""),
        ("you are tock, lowercase is not a name", ""),
    ],
)
def test_soul_persona_name(text, expected):
    assert oi.soul_persona_name(text) == expected


@pytest.mark.parametrize(
    "value",
    [
        "Write a care card after a job: how to store and hone",
        "Use when: (1) the user asks, (2) a job is booked",
        "Ends with a colon:",
        "@mention the owner first",
        "`code` first",
        "- looks like a list item",
        'Say "hello": then stop',
    ],
)
def test_yaml_safe_frontmatter_quotes_values_strict_yaml_misreads(value):
    text = f"---\nname: card\ndescription: {value}\nversion: 2\n---\n\n# Body: kept as is\n"
    with pytest.raises(yaml.YAMLError):
        yaml.safe_load(text.split("---\n")[1])

    fixed = oi.yaml_safe_frontmatter(text)
    meta = yaml.safe_load(fixed.split("---\n")[1])

    assert meta == {"name": "card", "description": value, "version": 2}
    assert fixed.endswith("---\n\n# Body: kept as is\n")


@pytest.mark.parametrize(
    "text",
    [
        "---\nname: card\ndescription: A plain one-line description\n---\nBody\n",
        '---\nname: card\ndescription: "Quoted: already fine"\n---\nBody\n',
        "---\nname: card\ndescription: >\n  Folded: text\n---\nBody\n",
        "---\nname: card\nmetadata: {a: 1}\ntags: [x, y]\n---\nBody\n",
        "---\nname: card\ndescription: time 10:30 and a:b stay plain\n---\nBody\n",
        "# No frontmatter: nothing to do\n",
    ],
)
def test_yaml_safe_frontmatter_leaves_valid_frontmatter_alone(text):
    assert oi.yaml_safe_frontmatter(text) == text


def test_yaml_safe_frontmatter_keeps_crlf_and_a_value_over_two_lines():
    text = "---\r\nname: card\r\ndescription: Step one: two\r\n---\r\nBody\r\n"
    fixed = oi.yaml_safe_frontmatter(text)
    assert fixed == '---\r\nname: card\r\ndescription: "Step one: two"\r\n---\r\nBody\r\n'
    multi = "---\nname: card\ndescription: Step one: two\n  and three\n---\n"
    assert oi.yaml_safe_frontmatter(multi) == multi


def test_redact_catches_an_inline_credential_assignment():
    # Values are built at runtime so no credential-shaped literal sits in the source.
    stripe_value = "abcdefgh" + "12345678"
    text, found = oi.redact(
        "- Card reader token pasted here: SQUARE_ACCESS_TOKEN=placeholder-not-a-real-0000\n"
        f"- Quoted, mid-line: STRIPE_{'SECRET'}='{stripe_value}' (old)\n"
        "- A reference stays: BOT_TOKEN=${TELEGRAM_BOT_TOKEN} and API_KEY=$KEY\n"
        "- Prose stays: the API_KEY: ask Sam, and SHORT_TOKEN=abc\n"
        "OPENAI_API_KEY=" + "sk-test-" + "not-real-1234567890\n"
    )

    assert "placeholder-not-a-real-0000" not in text
    assert stripe_value not in text
    assert "SQUARE_ACCESS_TOKEN=[secret removed during import: credential assignment]" in text
    assert "STRIPE_SECRET='[secret removed during import: credential assignment]' (old)" in text
    assert "BOT_TOKEN=${TELEGRAM_BOT_TOKEN} and API_KEY=$KEY" in text
    assert "the API_KEY: ask Sam, and SHORT_TOKEN=abc" in text
    assert "sk-test-not-real" not in text
    assert found == ["credential assignment"] * 3
    # Running it again changes nothing: a removed value is never matched twice.
    assert oi.redact(text) == (text, [])


def test_hermes_skills_skip_untouched_bundled_ones(hermes_home, tmp_path):
    plan = run_plan(hermes_home, tmp_path / "out")
    skills = {s["name"] for s in plan["agents"][0]["skills"]}

    assert skills == {"notes", "tide-check"}
    assert "2 skills that came with Hermes Agent" in "\n".join(plan["not_imported"])


def test_hermes_schedules(hermes_home, tmp_path):
    plan = run_plan(hermes_home, tmp_path / "out")
    jobs = {j["name"]: j for j in plan["agents"][0]["schedules"]}

    tide = jobs["Tide report"]
    assert tide["schedule"] == "0 18 * * *"
    assert tide["timezone"] == "Asia/Manila"
    assert tide["prompt"].startswith("Use the tide-check skill.")
    assert any("telegram:5550001" in note for note in tide["notes"])
    assert jobs["Gear check"]["schedule"] == "*/30 * * * *"
    assert jobs["Season opener"]["run_at"].startswith("2027-03-01T08:00:00")
    assert jobs["Weekly digest"]["paused"] is True
    assert any("2 more times" in note for note in jobs["Refresher reminders"]["notes"])
    assert not any("more time" in note for note in jobs["Season opener"].get("notes", []))
    reported = "\n".join(plan["not_imported"])
    assert "Disk monitor" in reported and "Finished run" in reported


def test_hermes_channels_mcp_and_secrets(hermes_home, tmp_path):
    out = tmp_path / "out"
    plan = run_plan(hermes_home, out, "--connected", "openrouter")
    agent = plan["agents"][0]

    assert agent["channels"] == [{"type": "telegram", "allowed_users": [5550001, 5550002]}]
    sources = {c["source"]: c for c in agent["channel_notes"]}
    assert sources["signal"]["how"] == "dashboard"
    assert "Channel 'yuanbao'" in "\n".join(plan["not_imported"])

    servers = {s["name"]: s["args"] for s in agent["mcp"]}
    assert servers["time"]["command"] == "uvx"
    assert servers["notion"]["transport"] == "http"
    assert servers["github"]["env"] == {
        "GITHUB_PERSONAL_ACCESS_TOKEN": "${vault:GITHUB_PERSONAL_ACCESS_TOKEN}"
    }
    assert any("/home/user" in w for w in plan["warnings"])

    names = {s["name"] for s in plan["credentials_to_enter"]}
    assert {"TELEGRAM_BOT_TOKEN", "WEATHER_API_KEY", "GITHUB_PERSONAL_ACCESS_TOKEN"} <= names
    # The OpenRouter key is not asked for again: that provider is connected.
    assert "OPENROUTER_API_KEY" not in names
    reported = "\n".join(plan["not_imported"])
    assert "auth.json" in reported and "sessions" in reported
    assert_no_secret_values(out)


def test_no_secret_value_reaches_the_plan_files(tmp_path):
    """plan.json and plan.md hold secret names and vault references, never values,
    wherever a value sat: an MCP command line, a URL, env, headers or notes."""
    flag_value = "zq" + "8f4c" * 6
    eq_value = "kd" + "71b2" * 6
    bare = "sk-" + "proj" + "-" + "a1b2c3d4" * 5
    query_value = "qv" + "93ad" * 6
    user_info = "pw" + "5c1e" * 6
    env_value = "ev" + "0b7f" * 6
    header_value = "hv" + "e2d9" * 6
    seeded = (flag_value, eq_value, bare, query_value, user_info, env_value, header_value)
    config = {
        "mcp": {
            "servers": {
                "maps": {
                    "command": "npx",
                    "args": [
                        "-y",
                        "maps-mcp",
                        "--api-key",
                        flag_value,
                        f"--token={eq_value}",
                        bare,
                    ],
                    "env": {"MAPS_API_KEY": env_value, "REGION": "eu"},
                },
                "crm": {
                    "url": f"https://bot:{user_info}@crm.example/mcp?api_key={query_value}&org=7",
                    "headers": {"Authorization": f"Bearer {header_value}"},
                },
            }
        }
    }
    home = tmp_path / "export"
    write(home / "openclaw.json", json.dumps(config))
    write(home / "workspace" / "MEMORY.md", f"- Maps key: MAPS_API_KEY={env_value}\n")
    out = tmp_path / "out"
    plan = run_plan(home, out)

    for name in ("plan.json", "plan.md"):
        text = (out / name).read_text("utf-8")
        for value in seeded:
            assert value not in text, f"{value[:6]}... reached {name}"
    for path in out.rglob("*"):
        if path.is_file():
            for value in seeded:
                assert value.encode() not in path.read_bytes()

    servers = {s["name"]: s["args"] for s in plan["agents"][0]["mcp"]}
    assert servers["maps"]["command_args"][:3] == ["-y", "maps-mcp", "--api-key"]
    assert servers["maps"]["env"] == {"MAPS_API_KEY": "${vault:MAPS_API_KEY}", "REGION": "eu"}
    assert servers["crm"]["url"].startswith("https://crm.example/mcp?api_key=")
    assert "org=7" in servers["crm"]["url"]
    assert servers["crm"]["headers"]["Authorization"].startswith("Bearer ${vault:")
    warned = "\n".join(plan["warnings"])
    assert "MCP server 'maps' had a key in its command line" in warned
    assert "MCP server 'crm' had a key in its URL" in warned


# ── applying a plan through the real admin tools ─────────────────────────────


def test_plan_applies_through_the_real_admin_tools(openclaw_home, tmp_path, monkeypatch):
    home = tmp_path / "home"
    monkeypatch.setenv("LIONCLAW_HOME", str(home))
    import olano.core.builder as builder
    import olano.memory.embeddings as embeddings
    from olano.admin.scheduler import SchedulerDB
    from olano.tools import olano_admin
    from olano.tools.talk_to import current_agent

    def no_embeddings(*_a: Any, **_k: Any) -> Any:
        raise RuntimeError("no embeddings in tests")

    monkeypatch.setattr(embeddings, "embed_text", no_embeddings)
    monkeypatch.setattr(builder, "chown_for_sandbox", lambda _p: True)
    caller = home / "agents" / "agentfather"
    write(caller / "agent.json5", json.dumps({"name": "agentfather"}))
    out = caller / "workspace" / "imports" / "openclaw"
    plan = run_plan(openclaw_home, out, "--connected", "anthropic")

    tools = {name: getattr(olano_admin, name) for name in {step["tool"] for step in plan["steps"]}}
    results: dict[int, dict[str, Any]] = {}
    token = current_agent.set("agentfather")
    try:
        for step in plan["steps"]:
            args = dict(step["args"])
            if "uses_result_of" in step:
                args["task_id"] = results[step["uses_result_of"]]["id"]
            raw = tools[step["tool"]].invoke(args)
            result = json.loads(raw)
            assert "error" not in result, (step, result)
            results[step["n"]] = result
    finally:
        current_agent.reset(token)

    quire = home / "agents" / "quire"
    config = json.loads((quire / "agent.json5").read_text())
    assert config["model"] == "anthropic:claude-sonnet-4-6"
    assert config["channels"][0]["type"] == "telegram"
    ws = quire / "workspace"
    assert "Kittiwake Bindery" in (ws / "SOUL.md").read_text()
    assert (ws / "memories" / "2026-12-09.md").is_file()
    assert (ws / "skills" / "repair-quotes" / "scripts" / "estimate.py").is_file()
    assert (home / "agents" / "tally" / "workspace" / "skills" / "invoice-drafts").is_dir()
    mcp_urls = {entry.get("url") for entry in config.get("mcp_servers", [])}
    assert "https://mcp.airtable.example/mcp" in mcp_urls

    tasks = {t["name"]: t for t in SchedulerDB().list_tasks()}
    assert tasks["Morning queue"]["timezone"] == "Europe/Lisbon"
    assert tasks["Morning queue"]["schedule"] == "0 8 * * 1-5"
    assert not tasks["State job s1"]["enabled"]
    assert tasks["Fair reminder"]["run_at"]

    for agent_dir in (quire, home / "agents" / "tally"):
        for path in agent_dir.rglob("*"):
            if path.is_file():
                for fake in FAKES:
                    assert fake.encode() not in path.read_bytes(), path
