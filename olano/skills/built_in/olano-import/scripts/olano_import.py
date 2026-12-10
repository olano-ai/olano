#!/usr/bin/env python3
"""Plan a move from OpenClaw or Hermes Agent to Olano.

Reads an export without running anything from it: a folder, a .zip, or an
OpenClaw backup archive (.tar.gz). Writes a staging folder holding plan.json,
plan.md and, per new agent, the workspace files and skills it should receive.
Nothing outside the staging folder is written. The plan is applied step by
step through Olano's own tools, and only after the person has said yes (see
the olano-import skill).

Secrets are never copied. Credential files are skipped, configuration values
under secret-looking keys are read for their names only, and credential-shaped
strings inside copied text are replaced with a marker. The plan lists every
secret by name so it can be collected through a secure link instead.

Standard library only, Python 3.10 or newer.

    python3 olano_import.py plan EXPORT [--out DIR] [--connected p1,p2]
        [--default-model provider:model] [--existing name1,name2]
        [--rename SRC=NAME] [--model SRC=provider:model] [--only SRC,SRC]
    python3 olano_import.py cleanup STAGING_DIR [--export EXPORT]
"""

from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import hashlib
import json
import os
import re
import shlex
import shutil
import sqlite3
import stat
import sys
import tarfile
import tempfile
import zipfile
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

GENERATOR = "olano-import"
PLAN_VERSION = 1

MAX_MEMBERS = 20_000
MAX_READ = 25 * 1024 * 1024
MAX_PARSE = 5 * 1024 * 1024
MAX_DB = 512 * 1024 * 1024
MAX_STAGE_FILES = 4_000
MAX_STAGE_BYTES = 280 * 1024 * 1024
RECENT_DAYS = 14
ZIP_RATIO_LIMIT = 200

# Dependency and cache folders: never part of what a person wants moved.
PRUNE_DIRS = {
    ".git",
    "node_modules",
    ".venv",
    "venv",
    "__pycache__",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".tox",
    ".nox",
    "site-packages",
    ".cache",
}

SECRET_FILE_RE = re.compile(
    r"(^|/)(\.env(\..*)?|\.netrc|\.npmrc|\.pypirc|id_(rsa|dsa|ecdsa|ed25519)(\.pub)?|"
    r"[^/]*\.(pem|key|p12|pfx|keystore|jks)|credentials?[^/]*\.json|auth-profiles\.json|"
    r"auth\.json|token[s]?\.json|[^/]*secret[^/]*\.json)$",
    re.IGNORECASE,
)
SECRET_KEY_RE = re.compile(
    r"(api[_-]?key|apikey|token|secret|password|passwd|private[_-]?key|access[_-]?key|"
    r"client[_-]?secret|signing|webhook[_-]?url|cookie|session[_-]?key)",
    re.IGNORECASE,
)
ENV_REF_RE = re.compile(r"^\$\{([A-Za-z_][A-Za-z0-9_]*)\}$")

REDACTIONS: list[tuple[str, re.Pattern[str]]] = [
    (
        "private key",
        re.compile(
            r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----.*?-----END [A-Z0-9 ]*PRIVATE KEY-----",
            re.DOTALL,
        ),
    ),
    ("anthropic key", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}")),
    ("openrouter key", re.compile(r"\bsk-or-v1-[A-Za-z0-9]{32,}")),
    ("openai key", re.compile(r"\bsk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{32,}")),
    ("slack token", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}")),
    ("slack app token", re.compile(r"\bxapp-[A-Za-z0-9-]{10,}")),
    ("github token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})")),
    ("aws key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("google key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}")),
    ("telegram bot token", re.compile(r"\b\d{8,10}:[A-Za-z0-9_-]{35}\b")),
    ("hugging face token", re.compile(r"\bhf_[A-Za-z0-9]{30,}")),
    ("gitlab token", re.compile(r"\bglpat-[A-Za-z0-9_-]{20,}")),
    ("stripe key", re.compile(r"\b(?:sk|rk)_live_[A-Za-z0-9]{20,}")),
    ("xai key", re.compile(r"\bxai-[A-Za-z0-9]{40,}")),
]
ENV_ASSIGN_RE = re.compile(
    r"^(?P<lead>[ \t]*(?:export[ \t]+)?[A-Z][A-Z0-9_]*(?:API_KEY|TOKEN|SECRET|PASSWORD|PASSWD|"
    r"PRIVATE_KEY|ACCESS_KEY)[ \t]*[=:][ \t]*)(?P<value>\S[^\n]*)$",
    re.MULTILINE,
)
# The same assignment in the middle of a line ("pasted here: SHOP_TOKEN=..."),
# which the line-start rule above cannot see. Only "=" and a value without
# spaces, so prose such as "the API_KEY: ask Sam" is left alone.
ENV_INLINE_RE = re.compile(
    r"(?P<lead>(?<![A-Za-z0-9_])[A-Z][A-Z0-9_]*(?:API_KEY|TOKEN|SECRET|PASSWORD|PASSWD|"
    r"PRIVATE_KEY|ACCESS_KEY)=[\"']?)(?P<value>[^\s\"'`]+)"
)
# A SOUL.md that names its persona in its first sentence ("You are Tock, ...").
SOUL_NAME_RE = re.compile(
    r"^(?i:you are|you're|your name is|i am|i'm)[ \t]+(?P<name>[A-Z][A-Za-z0-9-]{1,39})"
    r"(?![A-Za-z0-9-])"
)
SOUL_NAME_SKIP = {"A", "An", "The", "Hermes", "Your", "My", "Our", "Not", "Here", "Now"}

TEXT_EXTS = {
    ".md",
    ".markdown",
    ".txt",
    ".json",
    ".json5",
    ".jsonl",
    ".yaml",
    ".yml",
    ".toml",
    ".ini",
    ".cfg",
    ".conf",
    ".csv",
    ".tsv",
    ".py",
    ".js",
    ".mjs",
    ".cjs",
    ".ts",
    ".sh",
    ".bash",
    ".zsh",
    ".html",
    ".htm",
    ".xml",
    ".css",
    ".sql",
    ".rb",
    ".go",
    ".rs",
    ".java",
    ".php",
    ".lua",
    ".ics",
    ".vcf",
}

# --------------------------------------------------------------- model mapping

OPENCLAW_PROVIDERS = {
    "anthropic": "anthropic",
    "openai": "openai",
    "openai-codex": "openai-codex",
    "codex": "openai-codex",
    "google": "google_genai",
    "gemini": "google_genai",
    "google-gemini": "google_genai",
    "google-vertex": "google_vertexai",
    "vertex": "google_vertexai",
    "amazon-bedrock": "bedrock",
    "bedrock": "bedrock",
    "mistral": "mistralai",
    "moonshot": "moonshot",
    "kimi": "moonshot",
    "xai": "xai",
    "deepseek": "deepseek",
    "together": "together",
    "fireworks": "fireworks",
    "nvidia": "nvidia",
    "perplexity": "perplexity",
    "cohere": "cohere",
    "huggingface": "huggingface",
    "litellm": "litellm",
    "groq": "groq",
    "openrouter": "openrouter",
    "ollama": "ollama",
    "vercel-ai-gateway": "vercel",
    "azure": "azure_openai",
    "azure-openai": "azure_openai",
    "qwen": "qwq",
}
HERMES_PROVIDERS = {
    "openrouter": "openrouter",
    "anthropic": "anthropic",
    "openai": "openai",
    "openai-codex": "openai-codex",
    "gemini": "google_genai",
    "kimi-coding": "moonshot",
    "huggingface": "huggingface",
    "nvidia": "nvidia",
    "ai-gateway": "vercel",
    "azure-foundry": "azure_openai",
    "deepseek": "deepseek",
    "xai": "xai",
    "mistral": "mistralai",
    "groq": "groq",
}
PROVIDER_KEYS = {
    "anthropic": "ANTHROPIC_API_KEY",
    "openai": "OPENAI_API_KEY",
    "google_genai": "GOOGLE_API_KEY",
    "groq": "GROQ_API_KEY",
    "mistralai": "MISTRAL_API_KEY",
    "deepseek": "DEEPSEEK_API_KEY",
    "xai": "XAI_API_KEY",
    "qwq": "DASHSCOPE_API_KEY",
    "moonshot": "MOONSHOT_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
    "cohere": "COHERE_API_KEY",
    "fireworks": "FIREWORKS_API_KEY",
    "together": "TOGETHER_API_KEY",
    "huggingface": "HUGGINGFACEHUB_API_TOKEN",
    "azure_openai": "AZURE_OPENAI_API_KEY",
    "nvidia": "NVIDIA_API_KEY",
    "perplexity": "PPLX_API_KEY",
    "vercel": "AI_GATEWAY_API_KEY",
}
# Environment names each provider is known by in an OpenClaw or Hermes .env.
ENV_PROVIDER_HINTS = {
    "ANTHROPIC_API_KEY": "anthropic",
    "OPENAI_API_KEY": "openai",
    "OPENROUTER_API_KEY": "openrouter",
    "GOOGLE_API_KEY": "google_genai",
    "GEMINI_API_KEY": "google_genai",
    "GROQ_API_KEY": "groq",
    "MISTRAL_API_KEY": "mistralai",
    "DEEPSEEK_API_KEY": "deepseek",
    "XAI_API_KEY": "xai",
    "MOONSHOT_API_KEY": "moonshot",
    "KIMI_API_KEY": "moonshot",
    "TOGETHER_API_KEY": "together",
    "FIREWORKS_API_KEY": "fireworks",
    "NVIDIA_API_KEY": "nvidia",
    "HF_TOKEN": "huggingface",
    "PERPLEXITY_API_KEY": "perplexity",
    "COHERE_API_KEY": "cohere",
}

# --------------------------------------------------------------- channels

# (olano channel type, how it is reconnected, token names it needs)
CHANNELS = {
    "telegram": ("telegram", "token", ["TELEGRAM_BOT_TOKEN"]),
    "discord": ("discord", "token", ["DISCORD_BOT_TOKEN"]),
    "slack": ("slack", "token", ["SLACK_BOT_TOKEN", "SLACK_APP_TOKEN"]),
    "whatsapp": ("whatsapp", "link", []),
    "weixin": ("platform:weixin", "link", []),
    "wechat": ("platform:weixin", "link", []),
    "signal": ("platform:signal", "dashboard", []),
    "matrix": ("platform:matrix", "dashboard", []),
    "mattermost": ("platform:mattermost", "dashboard", []),
    "bluebubbles": ("platform:bluebubbles", "dashboard", []),
    "imessage": ("platform:bluebubbles", "dashboard", []),
    "email": ("email", "dashboard", []),
    "sms": ("platform:sms", "dashboard", []),
    "feishu": ("platform:feishu", "dashboard", []),
    "lark": ("platform:feishu", "dashboard", []),
    "dingtalk": ("platform:dingtalk", "dashboard", []),
    "wecom": ("platform:wecom", "dashboard", []),
    "qq": ("platform:qqbot", "dashboard", []),
    "qqbot": ("platform:qqbot", "dashboard", []),
    "homeassistant": ("platform:homeassistant", "dashboard", []),
    "webhook": ("platform:webhook", "dashboard", []),
}
# Adapters that read an `allowed_users` list from their channel entry.
ALLOW_LIST_CHANNELS = {"telegram", "discord", "whatsapp"}
LINK_PLATFORM = {"whatsapp": "whatsapp", "platform:weixin": "wechat"}
HERMES_ENV_PLATFORMS = {
    "TELEGRAM": "telegram",
    "DISCORD": "discord",
    "SLACK": "slack",
    "WHATSAPP": "whatsapp",
    "SIGNAL": "signal",
    "MATRIX": "matrix",
    "MATTERMOST": "mattermost",
    "BLUEBUBBLES": "bluebubbles",
    "EMAIL": "email",
    "SMS": "sms",
    "FEISHU": "feishu",
    "DINGTALK": "dingtalk",
    "WECOM": "wecom",
    "WEIXIN": "weixin",
    "QQ": "qq",
    "QQBOT": "qq",
    "HASS": "homeassistant",
    "YUANBAO": "yuanbao",
}

# --------------------------------------------------------------- stock files

# SHA-256 of the normalized text (see _norm) of files the upstream projects
# seed and that carry no intent of the person's: importing them would only
# replace Olano's own defaults with another product's boilerplate. OpenClaw:
# docs/reference/templates/*.md at 6160db0 plus the retired generations it
# lists in RETIRED_GENERATED_TEMPLATE_SHA256 (those are hashes of the exact
# file, checked as such). Hermes: hermes_cli/default_soul.py at e6c951e.
STOCK_NORMALIZED = {
    "AGENTS.md": {"783344c37073274ece3784e54677058247a882a4e0d1d5aa4066794edc7294dc"},
    "SOUL.md": {
        "5cb3115c697890c368f2ef73306ca30f8507092bfbefb1d4f95f8665b2bb8523",
        # Hermes: the default persona and the earlier seeded variants.
        "36c1f5a2e92cd1d018311eaf4c8f1e8886672eae78212e033c681d0e3d5d506f",
        "82fa3438d86f8b95c6e96be89d853c8b561b3e6973ed61c90e70e0231dd24a7e",
        "6bc146a50e8fe3bd555e89a77e93af1f781cece8cf549f0d7a02ee2389811c72",
        "2765a846e1bb371d78d3b93b403dfb0f8d1ba1a9895edb5f608367abfe81194d",
        "731f9a403cdc6a5c5c0e5c956a9238f54dae8b6e253bc29f9e47efb38eb6081a",
    },
    "USER.md": {"67815203cc2a04f186f20f2ad7a127632735719c2fa0e5137f46815239aa6803"},
    "IDENTITY.md": {"b73f3161ff3341e31f9ba3581286b5e8d2982528cab682e9389f18470ba02482"},
    "TOOLS.md": {"78b9555b5ebfeeb68c839579eecd8d6059849c4368ac37cb3440e16a9b8d14fe"},
    "BOOTSTRAP.md": {"2d84037a829c73244e8068dc17bbd905a9052feed9a03e845d6238e99eb2aaa7"},
    "HEARTBEAT.md": {"00dcbcd36e239beaa7acf717f082a48a0cbbee130f5435c93e24352906d79247"},
    "BOOT.md": {"6ed5d8bf2f1106d240fc1ba070f9268e2020a44a2b0dc5f781a22890f0eaf8da"},
}
STOCK_EXACT = {
    "AGENTS.md": {
        "1e17784e422c0e47e44c5214d0b37092f7b378bb2d3746976032be3075203c88",
        "490fc2b32865dd310a3af1225a409ac5c942d89ba456167feb0fd95e2807aaff",
        "58ad1695f7b327adeb3a0f4e7b1ee3d5d3eb1aa6e3b89e5006ca94876f30da43",
    },
    "BOOTSTRAP.md": {
        "bd4a143499ab626d4c8b664086c3fcdfe32e8d1df77d2dea757059015fd558c0",
        "204b441f369bb8ae932deefc13835f639a1eae2eb5e6a4facebfe784893b09de",
        "fefee87a497fe4af9d8b6123ed4ac62c0eceb1a51786e7ef7d4095df6ea1ddde",
        "5743df065658a002025a52190f114c57b0883b71c84a55670b9b3fbdaaed3c1b",
        "ff595d938404965476c98ac591c78a05db950aeccaec17b1d77e9185c8b2c705",
        "0d417b8945f73c65701362ee75beecdfd92c717caf09909e91691044624dbd43",
        "c6eb0f06a061f3797a56d8e3810f9c47549da5b2c1c5123774a6bb229446624b",
        "0bcb8c9187e32c87bc31dc3e2fa83c4569bfd13267c0bf9766a635dac3df33a3",
    },
    "SOUL.md": {
        "4f9042f259b076e429d0f01ce39340030f47ea5b7f5befe306296c36baf1f60f",
        "f1ca0312afae15dee389671c566cb25c11290ccc344f4a97d306f7d9af85a438",
    },
    "IDENTITY.md": {
        "59b223766c8dd978162044e333a684c72e22af753d1ba3dc3bff4b2d915c54e2",
        "d1b9cea71ba4214fdd266b2b2a28adcada0489b2845858aaaae23eb4aaf4c981",
    },
    "USER.md": {"258f2d17167a3d4574d7c540e89ff598a705504fc16b3b081ece1bcc508438a5"},
}
# The sections of OpenClaw's current AGENTS.md template, so a customized file
# keeps only what the person wrote (normalized-text SHA-256 per section).
STOCK_AGENTS_SECTIONS = {
    "0a08baebc89e8be30d349285ced445c90623e408cc9ca465a04d81d6bfca3633",  # title + preamble
    "175dffe9c34bab71d3e7e50698503f864be4e5dc0196a97e7a208fa5c378133e",  # Red Lines
    "80f201c23a6a4b9385dc0ac68a1b71c087e08cc1f264e8bf85a529cd6caedef8",  # Memory
    "61e803b55ed22e90aec2d766aaaa1e5cef97a9045b1a03859db29ff5d12d8cde",  # Tools
}

# Workspace names Olano gives a meaning of its own: imported files with these
# names are kept, one folder down, instead of changing how the agent behaves.
RESERVED_TOP = {
    "memories",
    "system",
    ".olano",
    ".lionclaw",
    "shared",
    "extensions",
    "uploads",
    "CORE_VIBES.md",
    "SAFETY_BOUNDARIES.md",
    "EXECUTION_BIAS.md",
    "PULSE.md",
    "CORTEX.md",
}


class ImportProblem(Exception):
    """A problem with the export that stops planning (shown to the person)."""


# =============================================================== utilities


def _norm(text: str) -> str:
    """Comparable form of a markdown file: no BOM, no frontmatter, no edge space."""
    text = text.lstrip("﻿").replace("\r\n", "\n").replace("\r", "\n")
    if text.startswith("---\n"):
        end = text.find("\n---", 4)
        if end != -1:
            text = text[end + 4 :]
            text = text[1:] if text.startswith("\n") else text
    return "\n".join(line.rstrip() for line in text.strip().split("\n"))


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def is_stock(name: str, text: str) -> bool:
    """True when ``text`` is a file the upstream project seeded and nobody edited."""
    if not _norm(text):
        return True
    if _sha(_norm(text)) in STOCK_NORMALIZED.get(name, set()):
        return True
    exact = STOCK_EXACT.get(name, set())
    return _sha(text) in exact or _sha(text.strip()) in exact


def slugify(value: str, fallback: str = "agent") -> str:
    """Olano's agent-name rule: lowercase, [a-z0-9_-], at most 64 characters."""
    slug = re.sub(r"[^a-z0-9_-]+", "-", value.strip().lower())
    slug = slug.lstrip("-_").rstrip("-")[:64].rstrip("-")
    return slug or fallback


def unique_name(desired: str, taken: set[str]) -> str:
    lowered = {t.lower() for t in taken}
    if desired.lower() not in lowered:
        return desired
    n = 2
    while True:
        suffix = f"-{n}"
        candidate = desired[: 64 - len(suffix)] + suffix
        if candidate.lower() not in lowered:
            return candidate
        n += 1


def redact(text: str) -> tuple[str, list[str]]:
    """Replace credential-shaped strings; return the text and the kinds found."""
    found: list[str] = []
    for kind, pattern in REDACTIONS:

        def _sub(_m: re.Match[str], kind: str = kind) -> str:
            found.append(kind)
            return f"[secret removed during import: {kind}]"

        text = pattern.sub(_sub, text)

    def _env(m: re.Match[str]) -> str:
        value = m.group("value").strip().strip("\"'")
        if (
            not value
            or ENV_REF_RE.match(value)
            or value.startswith(("$", "<", "["))
            or value.lower() in {"...", "xxx", "changeme", "your-key-here", "none", "null"}
            or len(value) < 8
        ):
            return m.group(0)
        found.append("credential assignment")
        return m.group("lead") + "[secret removed during import: credential assignment]"

    text = ENV_ASSIGN_RE.sub(_env, text)
    text = ENV_INLINE_RE.sub(_env, text)
    return text, found


REMOVED = "[secret removed during import]"


def scrub_command_args(argv: list[str]) -> tuple[list[str], list[str]]:
    """An MCP command line without the keys in it, and the flags that held them.

    `--api-key sk-...`, `--token=...` and a bare credential-shaped argument all
    go: plan.json is plain text, and Olano reads keys from the vault only
    through an env variable or a header, never from a command line.
    """
    out: list[str] = []
    found: list[str] = []
    take_next = ""
    for arg in argv:
        if take_next:
            out.append(arg if ENV_REF_RE.match(arg) else REMOVED)
            if not ENV_REF_RE.match(arg):
                found.append(take_next)
            take_next = ""
            continue
        flag, eq, value = arg.partition("=")
        if flag.startswith("-") and SECRET_KEY_RE.search(flag):
            if eq:
                if value and not ENV_REF_RE.match(value):
                    out.append(f"{flag}={REMOVED}")
                    found.append(flag)
                else:
                    out.append(arg)
            else:
                out.append(arg)
                take_next = flag
            continue
        clean, kinds = redact(arg)
        if kinds:
            found.append("a credential-shaped argument")
            out.append(REMOVED)
        else:
            out.append(clean)
    return out, found


def scrub_url(url: str) -> tuple[str, list[str]]:
    """An MCP URL without user info or keys in its query, and what was removed."""
    from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

    parts = urlsplit(url)
    found: list[str] = []
    netloc = parts.netloc
    if "@" in netloc:
        netloc = netloc.rsplit("@", 1)[1]
        found.append("user info")
    query = []
    for key, value in parse_qsl(parts.query, keep_blank_values=True):
        if (
            value
            and (SECRET_KEY_RE.search(key) or redact(value)[1])
            and not ENV_REF_RE.match(value)
        ):
            query.append((key, REMOVED))
            found.append(key)
        else:
            query.append((key, value))
    if not found:
        return url, []
    return urlunsplit(parts._replace(netloc=netloc, query=urlencode(query, safe="[]"))), found


def soul_persona_name(text: str) -> str:
    """The name a SOUL.md gives its persona in its first prose line, or ""."""
    for line in _norm(text).split("\n")[:12]:
        line = line.strip().lstrip("*_>").strip()
        if not line or line.startswith("#"):
            continue
        m = SOUL_NAME_RE.match(line)
        return m.group("name") if m and m.group("name") not in SOUL_NAME_SKIP else ""
    return ""


def looks_text(name: str, data: bytes) -> bool:
    if Path(name).suffix.lower() in TEXT_EXTS:
        return True
    if b"\x00" in data[:8192]:
        return False
    try:
        data[:65536].decode("utf-8")
    except UnicodeDecodeError:
        return False
    return True


def _clean(name: str) -> str | None:
    """A safe relative POSIX path, or None for an absolute or escaping one."""
    name = name.replace("\\", "/")
    if name.startswith("/") or re.match(r"^[A-Za-z]:", name):
        return None
    parts = [p for p in name.split("/") if p not in ("", ".")]
    if any(p == ".." for p in parts):
        return None
    return "/".join(parts)


def _join(*parts: str) -> str:
    return "/".join(p.strip("/") for p in parts if p and p.strip("/"))


def _parent(rel: str) -> str:
    return rel.rpartition("/")[0]


def _base(rel: str) -> str:
    return rel.rpartition("/")[2]


# =============================================================== export trees


class Tree:
    """A read-only view of an export: relative POSIX paths of regular files."""

    kind = "folder"

    def __init__(self, label: str) -> None:
        self.label = label
        self.files: dict[str, int] = {}
        self.dirs: set[str] = {""}
        self.skipped: list[dict[str, str]] = []
        self._pruned: set[str] = set()

    def _add_dir(self, rel: str) -> None:
        while rel and rel not in self.dirs:
            self.dirs.add(rel)
            rel = _parent(rel)

    def _add(self, rel: str, size: int) -> None:
        if len(self.files) >= MAX_MEMBERS:
            raise ImportProblem(
                f"The export holds more than {MAX_MEMBERS} files. Export only the "
                "agent's home folder (without caches or code checkouts) and try again."
            )
        self.files[rel] = size
        self._add_dir(_parent(rel))

    def _prune(self, rel: str) -> bool:
        parts = rel.split("/")
        for i, part in enumerate(parts[:-1]):
            if part in PRUNE_DIRS:
                top = "/".join(parts[: i + 1])
                if top not in self._pruned:
                    self._pruned.add(top)
                    self.skip(top + "/", "dependency or cache folder")
                return True
        return False

    def skip(self, rel: str, reason: str) -> None:
        self.skipped.append({"path": rel, "reason": reason})

    def is_file(self, rel: str) -> bool:
        return rel in self.files

    def is_dir(self, rel: str) -> bool:
        return rel in self.dirs

    def children(self, rel: str) -> list[str]:
        prefix = f"{rel}/" if rel else ""
        names: set[str] = set()
        for path in (*self.files, *self.dirs):
            if path and path.startswith(prefix) and len(path) > len(prefix):
                names.add(path[len(prefix) :].split("/", 1)[0])
        return sorted(names)

    def walk(self, rel: str) -> list[str]:
        prefix = f"{rel}/" if rel else ""
        return sorted(p for p in self.files if p.startswith(prefix))

    def read_bytes(self, rel: str, limit: int = MAX_READ) -> bytes:
        raise NotImplementedError

    def read_text(self, rel: str, limit: int = MAX_PARSE) -> str:
        return self.read_bytes(rel, limit).decode("utf-8", errors="replace")

    def open_stream(self, rel: str) -> Any:
        raise NotImplementedError

    def copy_to(self, rel: str, target: Path, limit: int = MAX_DB) -> None:
        """Copy one member to ``target`` without holding it in memory."""
        self._check_size(rel, limit)
        copied = 0
        with self.open_stream(rel) as src, target.open("wb") as dst:
            while True:
                chunk = src.read(1024 * 1024)
                if not chunk:
                    break
                copied += len(chunk)
                if copied > limit:
                    raise ImportProblem(f"'{rel}' is larger than {limit // (1024 * 1024)} MB.")
                dst.write(chunk)

    @contextlib.contextmanager
    def sqlite(self, rel: str) -> Iterator[sqlite3.Connection]:
        """A read-only connection to a copy of a SQLite file (and its WAL).

        Always a copy: opening a database in place, even read-only, can leave
        -shm files behind, and the export is never written to.
        """
        with tempfile.TemporaryDirectory(prefix="olano-import-") as tmp:
            target = Path(tmp) / "state.sqlite"
            self.copy_to(rel, target)
            if self.is_file(rel + "-wal"):
                self.copy_to(rel + "-wal", Path(tmp) / "state.sqlite-wal")
            con = sqlite3.connect(f"{target.as_uri()}?mode=ro", uri=True)
            try:
                yield con
            finally:
                con.close()

    def close(self) -> None:
        return None

    def _check_size(self, rel: str, limit: int) -> None:
        if self.files[rel] > limit:
            raise ImportProblem(f"'{rel}' is larger than {limit // (1024 * 1024)} MB.")


class FolderTree(Tree):
    kind = "folder"

    def __init__(self, root: Path) -> None:
        super().__init__(str(root))
        self.root = root
        for dirpath, dirnames, filenames in os.walk(root):
            base = Path(dirpath)
            rel_dir = base.relative_to(root).as_posix()
            rel_dir = "" if rel_dir == "." else rel_dir
            keep = []
            for name in sorted(dirnames):
                rel = _join(rel_dir, name)
                if (base / name).is_symlink():
                    self.skip(rel, "symlink, not followed")
                elif name in PRUNE_DIRS:
                    self.skip(rel + "/", "dependency or cache folder")
                else:
                    keep.append(name)
                    self._add_dir(rel)
            dirnames[:] = keep
            for name in sorted(filenames):
                rel = _join(rel_dir, name)
                mode = (base / name).lstat().st_mode
                if stat.S_ISLNK(mode):
                    self.skip(rel, "symlink, not followed")
                elif not stat.S_ISREG(mode):
                    self.skip(rel, "special file")
                else:
                    self._add(rel, (base / name).lstat().st_size)

    def open_stream(self, rel: str) -> Any:
        fd = os.open(self.root / rel, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        return os.fdopen(fd, "rb")

    def read_bytes(self, rel: str, limit: int = MAX_READ) -> bytes:
        self._check_size(rel, limit)
        with self.open_stream(rel) as fh:
            data: bytes = fh.read(limit + 1)
        if len(data) > limit:
            raise ImportProblem(f"'{rel}' is larger than {limit // (1024 * 1024)} MB.")
        return data


class ZipTree(Tree):
    kind = "zip"

    def __init__(self, path: Path) -> None:
        super().__init__(str(path))
        try:
            self.zf = zipfile.ZipFile(path)
        except zipfile.BadZipFile as exc:
            raise ImportProblem(f"'{path.name}' is not a readable zip file.") from exc
        infos = self.zf.infolist()
        if len(infos) > MAX_MEMBERS:
            raise ImportProblem(f"The zip holds more than {MAX_MEMBERS} entries.")
        self.info: dict[str, zipfile.ZipInfo] = {}
        for info in infos:
            rel = _clean(info.filename)
            if rel is None:
                self.skip(info.filename, "unsafe path (absolute or outside the archive)")
                continue
            if not rel:
                continue
            if info.is_dir():
                if not self._prune(rel + "/x"):
                    self._add_dir(rel)
                continue
            mode = (info.external_attr >> 16) & 0xFFFF
            if stat.S_ISLNK(mode):
                self.skip(rel, "symlink, not followed")
            elif info.flag_bits & 0x1:
                self.skip(rel, "encrypted entry")
            elif self._prune(rel):
                continue
            elif info.file_size > 10 * 1024 * 1024 and info.file_size > ZIP_RATIO_LIMIT * max(
                info.compress_size, 1
            ):
                self.skip(rel, "suspicious compression ratio")
            else:
                self._add(rel, info.file_size)
                self.info[rel] = info

    def open_stream(self, rel: str) -> Any:
        return self.zf.open(self.info[rel])

    def read_bytes(self, rel: str, limit: int = MAX_READ) -> bytes:
        self._check_size(rel, limit)
        with self.open_stream(rel) as fh:
            data: bytes = fh.read(limit + 1)
        if len(data) > limit:
            raise ImportProblem(f"'{rel}' is larger than {limit // (1024 * 1024)} MB.")
        return data

    def close(self) -> None:
        self.zf.close()


class TarTree(Tree):
    kind = "tar"

    def __init__(self, path: Path) -> None:
        super().__init__(str(path))
        try:
            self.tf = tarfile.open(path, "r:*")  # noqa: SIM115 - closed in close()
        except tarfile.TarError as exc:
            raise ImportProblem(f"'{path.name}' is not a readable archive.") from exc
        self.members: dict[str, tarfile.TarInfo] = {}
        count = 0
        for member in self.tf:
            count += 1
            if count > MAX_MEMBERS:
                raise ImportProblem(f"The archive holds more than {MAX_MEMBERS} entries.")
            rel = _clean(member.name)
            if rel is None:
                self.skip(member.name, "unsafe path (absolute or outside the archive)")
                continue
            if not rel:
                continue
            if member.isdir():
                if not self._prune(rel + "/x"):
                    self._add_dir(rel)
            elif member.issym() or member.islnk():
                self.skip(rel, "link, not followed")
            elif not member.isfile():
                self.skip(rel, "special file")
            elif not self._prune(rel):
                self._add(rel, member.size)
                self.members[rel] = member

    def open_stream(self, rel: str) -> Any:
        fh = self.tf.extractfile(self.members[rel])
        if fh is None:
            raise ImportProblem(f"'{rel}' could not be read from the archive.")
        return fh

    def read_bytes(self, rel: str, limit: int = MAX_READ) -> bytes:
        self._check_size(rel, limit)
        with self.open_stream(rel) as fh:
            data: bytes = fh.read(limit + 1)
        if len(data) > limit:
            raise ImportProblem(f"'{rel}' is larger than {limit // (1024 * 1024)} MB.")
        return data

    def close(self) -> None:
        self.tf.close()


def open_tree(path: Path) -> Tree:
    if path.is_symlink():
        raise ImportProblem(f"'{path}' is a symlink; point at the real export.")
    if path.is_dir():
        return FolderTree(path)
    if not path.is_file():
        raise ImportProblem(f"'{path}' does not exist.")
    if zipfile.is_zipfile(path):
        return ZipTree(path)
    if tarfile.is_tarfile(path):
        return TarTree(path)
    raise ImportProblem(f"'{path.name}' is not a folder, a .zip or a .tar.gz archive.")


# =============================================================== JSON5


class _Json5:
    _NUM = re.compile(
        r"[+-]?(?:0[xX][0-9a-fA-F]+|Infinity|NaN|(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)"
    )
    _IDENT = re.compile(r"[A-Za-z_$][A-Za-z0-9_$]*")

    def __init__(self, text: str) -> None:
        self.s = text
        self.i = 0
        self.n = len(text)

    def fail(self, msg: str) -> None:
        line = self.s.count("\n", 0, self.i) + 1
        raise ValueError(f"{msg} on line {line}")

    def ws(self) -> None:
        while self.i < self.n:
            c = self.s[self.i]
            if c in " \t\r\n﻿   ":
                self.i += 1
            elif self.s.startswith("//", self.i):
                j = self.s.find("\n", self.i)
                self.i = self.n if j < 0 else j + 1
            elif self.s.startswith("/*", self.i):
                j = self.s.find("*/", self.i + 2)
                if j < 0:
                    self.fail("unterminated comment")
                self.i = j + 2
            else:
                return

    def value(self) -> Any:
        self.ws()
        if self.i >= self.n:
            self.fail("unexpected end of file")
        c = self.s[self.i]
        if c == "{":
            return self.obj()
        if c == "[":
            return self.arr()
        if c in "\"'":
            return self.string()
        return self.literal()

    def obj(self) -> dict[str, Any]:
        self.i += 1
        out: dict[str, Any] = {}
        while True:
            self.ws()
            if self.i < self.n and self.s[self.i] == "}":
                self.i += 1
                return out
            if self.i >= self.n:
                self.fail("unterminated object")
            if self.s[self.i] in "\"'":
                key = self.string()
            else:
                m = self._IDENT.match(self.s, self.i)
                if not m:
                    self.fail("expected a key")
                    raise AssertionError  # unreachable, for type checkers
                key = m.group(0)
                self.i = m.end()
            self.ws()
            if self.i >= self.n or self.s[self.i] != ":":
                self.fail("expected ':'")
            self.i += 1
            out[key] = self.value()
            self.ws()
            if self.i < self.n and self.s[self.i] == ",":
                self.i += 1
            elif self.i < self.n and self.s[self.i] == "}":
                self.i += 1
                return out
            else:
                self.fail("expected ',' or '}'")

    def arr(self) -> list[Any]:
        self.i += 1
        out: list[Any] = []
        while True:
            self.ws()
            if self.i < self.n and self.s[self.i] == "]":
                self.i += 1
                return out
            out.append(self.value())
            self.ws()
            if self.i < self.n and self.s[self.i] == ",":
                self.i += 1
            elif self.i < self.n and self.s[self.i] == "]":
                self.i += 1
                return out
            else:
                self.fail("expected ',' or ']'")

    def string(self) -> str:
        quote = self.s[self.i]
        self.i += 1
        buf: list[str] = []
        escapes = {"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f", "v": "\v", "0": "\0"}
        while True:
            if self.i >= self.n:
                self.fail("unterminated string")
            c = self.s[self.i]
            if c == quote:
                self.i += 1
                return "".join(buf)
            if c == "\\":
                e = self.s[self.i + 1 : self.i + 2]
                if e == "u":
                    buf.append(chr(int(self.s[self.i + 2 : self.i + 6], 16)))
                    self.i += 6
                elif e == "x":
                    buf.append(chr(int(self.s[self.i + 2 : self.i + 4], 16)))
                    self.i += 4
                elif e in ("\n", "\r"):
                    self.i += 2
                    if e == "\r" and self.s.startswith("\n", self.i):
                        self.i += 1
                else:
                    buf.append(escapes.get(e, e))
                    self.i += 2
                continue
            if c == "\n":
                self.fail("line break inside a string")
            buf.append(c)
            self.i += 1

    def literal(self) -> Any:
        for word, val in (("true", True), ("false", False), ("null", None)):
            if self.s.startswith(word, self.i):
                self.i += len(word)
                return val
        m = self._NUM.match(self.s, self.i)
        if not m:
            self.fail(f"unexpected character {self.s[self.i]!r}")
            raise AssertionError
        self.i = m.end()
        token = m.group(0)
        sign = -1 if token.startswith("-") else 1
        body = token.lstrip("+-")
        if body[:2].lower() == "0x":
            return sign * int(body, 16)
        if body == "Infinity":
            return sign * float("inf")
        if body == "NaN":
            return float("nan")
        if body.isdigit():
            return sign * int(body)
        return sign * float(body)


def parse_json5(text: str) -> Any:
    parser = _Json5(text)
    value = parser.value()
    parser.ws()
    if parser.i != parser.n:
        parser.fail("unexpected content after the value")
    return value


def _deep_merge(base: Any, over: Any) -> Any:
    if isinstance(base, dict) and isinstance(over, dict):
        out = dict(base)
        for key, value in over.items():
            out[key] = _deep_merge(out[key], value) if key in out else value
        return out
    return over


def load_json5_with_includes(
    tree: Tree, rel: str, warnings: list[str], depth: int = 0, seen: tuple[str, ...] = ()
) -> Any:
    """Parse an OpenClaw config, resolving ``$include`` inside the export only."""
    if depth > 5 or rel in seen:
        warnings.append(f"Skipped a circular or too deep $include of '{rel}'.")
        return {}
    data = parse_json5(tree.read_text(rel))
    return _resolve_includes(tree, data, _parent(rel), warnings, depth, (*seen, rel))


def _resolve_includes(
    tree: Tree, data: Any, base: str, warnings: list[str], depth: int, seen: tuple[str, ...]
) -> Any:
    if isinstance(data, list):
        return [_resolve_includes(tree, v, base, warnings, depth, seen) for v in data]
    if not isinstance(data, dict):
        return data
    merged: Any = {}
    include = data.get("$include")
    if include is not None:
        for ref in include if isinstance(include, list) else [include]:
            target = _clean(_join(base, str(ref)))
            if target is None or not tree.is_file(target):
                warnings.append(f"The config includes '{ref}', which is not in the export.")
                continue
            try:
                part = load_json5_with_includes(tree, target, warnings, depth + 1, seen)
            except ValueError as exc:
                warnings.append(f"Could not read included file '{ref}': {exc}.")
                continue
            merged = _deep_merge(merged, part)
    rest = {
        k: _resolve_includes(tree, v, base, warnings, depth, seen)
        for k, v in data.items()
        if k != "$include"
    }
    return _deep_merge(merged, rest) if merged else rest


# =============================================================== YAML subset


_YAML_BOOL = {
    **dict.fromkeys(("true", "True", "TRUE", "yes", "Yes", "YES", "on", "On", "ON"), True),
    **dict.fromkeys(("false", "False", "FALSE", "no", "No", "NO", "off", "Off", "OFF"), False),
}


def _yaml_strip_comment(text: str) -> str:
    quote = ""
    for i, c in enumerate(text):
        if quote:
            if c == quote:
                quote = ""
        elif c in "\"'" and (i == 0 or text[i - 1] in " \t[{,:"):
            quote = c
        elif c == "#" and (i == 0 or text[i - 1] in " \t"):
            return text[:i].rstrip()
    return text.rstrip()


def _yaml_scalar(text: str) -> Any:
    text = text.strip()
    if not text:
        return None
    if text[0] in "[{":
        value, end = _yaml_flow(text, 0)
        if text[end:].strip():
            raise ValueError(f"unexpected text after {text[:end]!r}")
        return value
    if text[0] == '"':
        if not text.endswith('"') or len(text) < 2:
            raise ValueError(f"unterminated string {text!r}")
        return json.loads(text)
    if text[0] == "'":
        if not text.endswith("'") or len(text) < 2:
            raise ValueError(f"unterminated string {text!r}")
        return text[1:-1].replace("''", "'")
    if text in _YAML_BOOL:
        return _YAML_BOOL[text]
    if text in ("null", "Null", "NULL", "~"):
        return None
    if re.fullmatch(r"[-+]?\d+", text):
        return int(text)
    if re.fullmatch(r"0x[0-9a-fA-F]+", text):
        return int(text, 16)
    if re.fullmatch(r"[-+]?(\d+\.\d*|\.\d+|\d+)([eE][-+]?\d+)?", text):
        return float(text)
    if text in (".inf", ".Inf", "+.inf"):
        return float("inf")
    if text in ("-.inf", "-.Inf"):
        return float("-inf")
    return text


def _yaml_flow(text: str, i: int) -> tuple[Any, int]:
    """Parse a flow collection (``[a, b]`` or ``{k: v}``) starting at ``i``."""
    opener = text[i]
    closer = "]" if opener == "[" else "}"
    i += 1
    items: list[Any] = []
    mapping: dict[str, Any] = {}
    while True:
        while i < len(text) and text[i] in " \t":
            i += 1
        if i >= len(text):
            raise ValueError("unterminated flow collection")
        if text[i] == closer:
            return (items if opener == "[" else mapping), i + 1
        if text[i] in "[{":
            value, i = _yaml_flow(text, i)
            items.append(value)
        else:
            j = i
            quote = ""
            while j < len(text):
                c = text[j]
                if quote:
                    if c == quote:
                        quote = ""
                elif c in "\"'":
                    quote = c
                elif c in ",]}" or (opener == "{" and c == ":" and quote == ""):
                    break
                j += 1
            token = text[i:j].strip()
            if opener == "{" and j < len(text) and text[j] == ":":
                key = str(_yaml_scalar(token))
                j += 1
                while j < len(text) and text[j] in " \t":
                    j += 1
                if j < len(text) and text[j] in "[{":
                    value, j = _yaml_flow(text, j)
                else:
                    k = j
                    quote = ""
                    while k < len(text):
                        c = text[k]
                        if quote:
                            if c == quote:
                                quote = ""
                        elif c in "\"'":
                            quote = c
                        elif c in ",}":
                            break
                        k += 1
                    value = _yaml_scalar(text[j:k])
                    j = k
                mapping[key] = value
            else:
                items.append(_yaml_scalar(token))
            i = j
        while i < len(text) and text[i] in " \t":
            i += 1
        if i < len(text) and text[i] == ",":
            i += 1


_YAML_KEY = re.compile(
    r"""^(?P<key>"(?:[^"\\]|\\.)*"|'(?:[^']|'')*'|[^\s#'"\[\]{},][^#]*?)\s*:(?:\s|$)"""
)


class _Yaml:
    """Block YAML as config files use it: mappings, sequences, scalars, block text.

    Anchors, aliases, tags and multi-line plain scalars are not supported; a file
    that needs them raises ValueError and the caller reports it.
    """

    def __init__(self, text: str) -> None:
        self.raw = text.lstrip("﻿").replace("\r\n", "\n").replace("\t", "  ").split("\n")

    def _next(self, j: int) -> int:
        while j < len(self.raw):
            t = self.raw[j].strip()
            if t and not t.startswith("#") and t not in ("---", "..."):
                return j
            j += 1
        return j

    def _indent(self, j: int) -> int:
        return len(self.raw[j]) - len(self.raw[j].lstrip(" "))

    def parse(self) -> Any:
        j = self._next(0)
        if j >= len(self.raw):
            return None
        value, j = self._block(j, self._indent(j))
        j = self._next(j)
        if j < len(self.raw):
            raise ValueError(f"unexpected content on line {j + 1}")
        return value

    def _block(self, j: int, ind: int) -> tuple[Any, int]:
        text = self.raw[j].strip()
        if text == "-" or text.startswith("- "):
            return self._seq(j, ind)
        return self._map(j, ind)

    def _value_after(self, j: int, ind: int, rest: str, seq_ok: bool) -> tuple[Any, int]:
        if rest == "":
            nj = self._next(j + 1)
            if nj < len(self.raw):
                nind = self._indent(nj)
                ntext = self.raw[nj].strip()
                if nind > ind or (
                    seq_ok and nind == ind and (ntext == "-" or ntext.startswith("- "))
                ):
                    return self._block(nj, nind)
            return None, j + 1
        if rest[0] in "|>":
            return self._block_text(j, ind, rest)
        if rest[0] in "&*!":
            raise ValueError(f"anchors, aliases and tags are not supported (line {j + 1})")
        return _yaml_scalar(rest), j + 1

    def _map(self, j: int, ind: int) -> tuple[dict[str, Any], int]:
        out: dict[str, Any] = {}
        while True:
            j = self._next(j)
            if j >= len(self.raw) or self._indent(j) < ind:
                return out, j
            if self._indent(j) > ind:
                raise ValueError(f"unexpected indentation on line {j + 1}")
            text = _yaml_strip_comment(self.raw[j].strip())
            if text == "-" or text.startswith("- "):
                return out, j
            m = _YAML_KEY.match(text)
            if not m:
                raise ValueError(f"expected 'key: value' on line {j + 1}")
            key = m.group("key")
            if key[0] in "\"'":
                key = str(_yaml_scalar(key))
            rest = text[m.end() :].strip()
            out[key], j = self._value_after(j, ind, rest, seq_ok=True)

    def _seq(self, j: int, ind: int) -> tuple[list[Any], int]:
        out: list[Any] = []
        while True:
            j = self._next(j)
            if j >= len(self.raw) or self._indent(j) < ind:
                return out, j
            if self._indent(j) > ind:
                raise ValueError(f"unexpected indentation on line {j + 1}")
            text = _yaml_strip_comment(self.raw[j].strip())
            if not (text == "-" or text.startswith("- ")):
                return out, j
            rest = text[1:].strip()
            if rest and rest[0] not in "[{\"'" and _YAML_KEY.match(rest):
                col = ind + (len(text) - len(rest))
                self.raw[j] = " " * col + rest
                value, j = self._map(j, col)
                out.append(value)
                continue
            value, j = self._value_after(j, ind, rest, seq_ok=False)
            out.append(value)

    def _block_text(self, j: int, ind: int, header: str) -> tuple[str, int]:
        lines: list[str] = []
        k = j + 1
        block_ind: int | None = None
        while k < len(self.raw):
            line = self.raw[k]
            if not line.strip():
                lines.append("")
                k += 1
                continue
            cur = len(line) - len(line.lstrip(" "))
            if block_ind is None:
                if cur <= ind:
                    break
                block_ind = cur
            if cur < block_ind:
                break
            lines.append(line[block_ind:])
            k += 1
        while lines and lines[-1] == "" and k > j + 1:
            lines.pop()
            k -= 1 if k - 1 > j and not self.raw[k - 1].strip() else 0
        if header.startswith(">"):
            folded: list[str] = []
            for line in lines:
                if folded and line and folded[-1] != "":
                    folded[-1] += " " + line
                else:
                    folded.append(line)
            text = "\n".join(folded)
        else:
            text = "\n".join(lines)
        if "-" in header:
            return text, k
        return (text + "\n") if text else "", k


def parse_yaml(text: str) -> Any:
    return _Yaml(text).parse()


# =============================================================== small readers


def read_env_names(tree: Tree, rel: str) -> dict[str, str | None]:
    """Names in a .env file; values only for names that cannot be secrets."""
    out: dict[str, str | None] = {}
    for line in tree.read_text(rel).splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        line = line.removeprefix("export ").strip()
        name, sep, value = line.partition("=")
        name = name.strip()
        if not sep or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
            continue
        safe = not SECRET_KEY_RE.search(name) and (
            name.endswith(("_ALLOWED_USERS", "_HOME_CHANNEL", "_ENABLED", "_TIMEZONE"))
            or name in ("TZ", "HERMES_TIMEZONE")
        )
        out[name] = value.strip().strip("\"'") if safe else None
    return out


def frontmatter(text: str) -> dict[str, str]:
    """Top-level ``key: value`` pairs of a markdown file's frontmatter."""
    norm = text.lstrip("﻿").replace("\r\n", "\n")
    if not norm.startswith("---\n"):
        return {}
    end = norm.find("\n---", 4)
    if end == -1:
        return {}
    out: dict[str, str] = {}
    for line in norm[4:end].split("\n"):
        m = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", line)
        if m and not line.startswith(" "):
            out[m.group(1)] = m.group(2).strip().strip("\"'")
    return out


_FM_LINE_RE = re.compile(r"^(?P<key>[A-Za-z0-9_-]+):[ \t]+(?P<value>\S.*?)[ \t]*$")
_PLAIN_BAD_START = re.compile(r"^(?:[%@`,\]}]|[-?:](?:[ \t]|$))")


def yaml_safe_frontmatter(text: str) -> str:
    """``text`` with each one-line frontmatter value strict YAML would misread quoted.

    OpenClaw and Hermes Agent both read ``description: Use it when: ...``
    (OpenClaw recovers the field, Hermes falls back to splitting lines), but the
    skill loader here parses strict YAML and skips the whole skill on that line.
    Only plain top-level values are touched: one holding ": ", ending in ":" or
    starting with a character a plain YAML value cannot start with. Everything
    else, and every file that needs nothing, is returned unchanged.
    """
    lines = text.splitlines(keepends=True)
    if not lines or lines[0].lstrip("\ufeff").rstrip("\r\n").rstrip() != "---":
        return text
    end = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None)
    if end is None:
        return text
    changed = False
    for i in range(1, end):
        body = lines[i].rstrip("\r\n")
        m = _FM_LINE_RE.match(body)
        if not m:
            continue
        value = m.group("value")
        if value[0] in "\"'|>[{&*!#":
            continue  # quoted, a block or flow value, an anchor, alias, tag or comment
        following = lines[i + 1] if i + 1 < end else ""
        if following[:1] in (" ", "\t") and following.strip():
            continue  # a value that goes on over the next lines: leave it whole
        if ": " in value or value.endswith(":") or _PLAIN_BAD_START.match(value):
            eol = lines[i][len(body) :]
            lines[i] = f"{m.group('key')}: {json.dumps(value, ensure_ascii=False)}{eol}"
            changed = True
    return "".join(lines) if changed else text


def identity_from_markdown(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for key in ("Name", "Creature", "Vibe", "Emoji", "Avatar", "Theme"):
        m = re.search(rf"^[ \t]*[-*]?[ \t]*\*\*{key}:?\*\*:?[ \t]*(.+?)[ \t]*$", text, re.MULTILINE)
        if m and m.group(1).strip("*_ ").strip():
            out[key.lower()] = m.group(1).strip()
    return out


def parse_time(value: Any) -> dt.datetime | None:
    if isinstance(value, int | float) and not isinstance(value, bool):
        seconds = value / 1000 if value > 10_000_000_000 else value
        return dt.datetime.fromtimestamp(seconds, tz=dt.timezone.utc)
    if isinstance(value, str) and value.strip():
        text = value.strip().replace("Z", "+00:00")
        try:
            parsed = dt.datetime.fromisoformat(text)
        except ValueError:
            return None
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=dt.timezone.utc)
    return None


def valid_timezone(name: str) -> bool:
    if not name:
        return False
    if name.upper() == "UTC":
        return True
    try:
        from zoneinfo import ZoneInfo

        ZoneInfo(name)
    except Exception:
        return False
    return True


# =============================================================== schedules

CRON_NICKNAMES = {
    "@yearly": "0 0 1 1 *",
    "@annually": "0 0 1 1 *",
    "@monthly": "0 0 1 * *",
    "@weekly": "0 0 * * 0",
    "@daily": "0 0 * * *",
    "@midnight": "0 0 * * *",
    "@hourly": "0 * * * *",
}


def standard_cron(expr: str) -> tuple[str | None, list[str]]:
    """Translate an upstream cron expression to standard five-field cron."""
    notes: list[str] = []
    text = " ".join(expr.strip().split())
    if text.lower() in CRON_NICKNAMES:
        return CRON_NICKNAMES[text.lower()], notes
    if text.startswith("@"):
        return None, [f"'{expr}' has no cron equivalent"]
    fields = text.split(" ")
    if len(fields) == 7:
        if fields[6] not in ("*", "?"):
            return None, [f"'{expr}' is limited to certain years"]
        fields = fields[:6]
    if len(fields) == 6:
        if fields[0] not in ("0", "00"):
            notes.append("runs once a minute at most here (the seconds field was dropped)")
        fields = fields[1:]
    if len(fields) != 5:
        return None, [f"'{expr}' is not a cron expression"]
    fields = ["*" if f == "?" else f for f in fields]
    for field in fields:
        if not re.fullmatch(r"[0-9A-Za-z*/,\-]+", field) or re.search(r"[LW#]", field):
            return None, [f"'{expr}' uses syntax standard cron does not have"]
    if fields[2] not in ("*",) and fields[4] not in ("*",):
        notes.append(
            "it names both days of the month and days of the week; Olano runs it only "
            "on days that match both"
        )
    return " ".join(fields), notes


def interval_cron(minutes: float, anchor: dt.datetime | None) -> str | None:
    """A cron line for a fixed interval when one exists, else None."""
    if minutes < 1 or minutes != int(minutes):
        return None
    m = int(minutes)
    at = anchor or dt.datetime(2000, 1, 1, tzinfo=dt.timezone.utc)
    if m < 60 and 60 % m == 0:
        return "* * * * *" if m == 1 else f"*/{m} * * * *"
    if m % 60 == 0:
        hours = m // 60
        if hours < 24 and 24 % hours == 0:
            return f"{at.minute} */{hours} * * *" if hours > 1 else f"{at.minute} * * * *"
        if hours == 24:
            return f"{at.minute} {at.hour} * * *"
        if hours == 168:
            return f"{at.minute} {at.hour} * * {(at.weekday() + 1) % 7}"
    return None


# =============================================================== the plan


class Planner:
    def __init__(self, args: argparse.Namespace) -> None:
        self.args = args
        self.now = (
            parse_time(args.now) if args.now else dt.datetime.now(dt.timezone.utc)
        ) or dt.datetime.now(dt.timezone.utc)
        self.today = self.now.date()
        self.connected = {p.strip() for p in (args.connected or "").split(",") if p.strip()}
        self.taken = {n.strip() for n in (args.existing or "").split(",") if n.strip()}
        self.renames = dict(_pairs(args.rename))
        self.model_overrides = dict(_pairs(args.model))
        self.only = {s.strip() for s in (args.only or "").split(",") if s.strip()}
        self.warnings: list[str] = []
        self.not_imported: list[str] = []
        self.credential_names: list[dict[str, Any]] = []
        self.redactions: list[dict[str, Any]] = []
        self.agents: list[dict[str, Any]] = []
        self.after: list[dict[str, Any]] = []
        default = args.default_model or ""
        provider = default.partition(":")[0]
        if not self.connected:
            self.warnings.append(
                "No connected providers were given, so no model is kept as it was: plan "
                "again with --connected from olano_list_models."
            )
        elif default and provider not in self.connected:
            self.warnings.append(
                f"The default model {default} is from {provider}, which is not in the connected "
                f"list ({', '.join(sorted(self.connected))}): plan again with the "
                "suggested_default from olano_list_models."
            )

    # ----------------------------------------------------------- helpers

    def need_credential(self, name: str, why: str, *, agent: str = "", provider: str = "") -> None:
        if provider and provider in self.connected:
            return  # that provider is already set up here: nothing to enter again
        for s in self.credential_names:
            if s["name"] == name and s.get("agent", "") == agent:
                if why not in s["why"]:
                    s["why"] += f"; {why}"
                return
        entry: dict[str, Any] = {"name": name, "why": why}
        if agent:
            entry["agent"] = agent
        if provider:
            entry["provider"] = provider
        self.credential_names.append(entry)

    def choose_name(self, source_id: str, desired: str, fallback: str) -> str:
        if source_id in self.renames:
            name = slugify(self.renames[source_id], fallback)
        else:
            name = slugify(desired, fallback)
        name = unique_name(name, self.taken)
        self.taken.add(name)
        return name

    def map_model(
        self, source_id: str, provider: str | None, model: str | None, origin: str
    ) -> tuple[str, str]:
        """(olano model or "", note for the person)."""
        if source_id in self.model_overrides:
            return self.model_overrides[source_id], "set by you for this import"
        default = self.args.default_model or ""
        if not provider or not model:
            if default:
                return default, "no model was set there; using this deployment's default"
            return "", "no model was set there; Olano picks the cheapest connected one"
        wanted = f"{provider}:{model}"
        if provider in self.connected:
            return wanted, "the same model as before"
        if provider == "ollama":
            note = f"it used {origin} on a local Ollama, which is not running here"
        elif provider in PROVIDER_KEYS or provider == "openai-codex":
            note = (
                f"it used {origin}; connect {provider} and switch to {wanted} if you want it back"
            )
        else:
            note = f"it used {origin}, which needs {provider} set up on the Providers page"
        if default:
            return default, note
        return "", note + "; Olano picks the cheapest connected model for now"

    # ----------------------------------------------------------- staging

    def stage_bytes(self, agent: dict[str, Any], dest: str, data: bytes, src: str) -> None:
        if agent["stage_count"] >= MAX_STAGE_FILES:
            self.not_imported.append(f"{src}: over {MAX_STAGE_FILES} files for one agent")
            return
        if agent["stage_bytes"] + len(data) > MAX_STAGE_BYTES:
            self.not_imported.append(f"{src}: over the {MAX_STAGE_BYTES // 2**20} MB import limit")
            return
        if looks_text(dest, data):
            text, found = redact(data.decode("utf-8", errors="replace"))
            if found:
                self.redactions.append(
                    {"agent": agent["name"], "file": dest, "kinds": sorted(set(found))}
                )
                data = text.encode("utf-8")
        target = Path(agent["stage_dir"]) / "workspace" / dest
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        agent["stage_count"] += 1
        agent["stage_bytes"] += len(data)
        agent["files"].append(dest)

    def stage_file(self, tree: Tree, agent: dict[str, Any], rel: str, dest: str) -> None:
        if SECRET_FILE_RE.search(rel):
            names = []
            if _base(rel).startswith(".env"):
                with contextlib.suppress(ImportProblem):
                    names = sorted(k for k, v in read_env_names(tree, rel).items() if v is None)
            for name in names:
                self.need_credential(name, f"set in '{rel}' (not copied)", agent=agent["name"])
            if not names:
                self.need_credential(
                    _base(rel), f"credential file '{rel}' (not copied)", agent=agent["name"]
                )
            return
        size = tree.files.get(rel, 0)
        if size > MAX_READ:
            self.not_imported.append(
                f"{rel}: {size // 2**20} MB is over the per-file limit; upload it through Files"
            )
            return
        self.stage_bytes(agent, dest, tree.read_bytes(rel), rel)

    def stage_skill(
        self, tree: Tree, agent: dict[str, Any], skill_dir: str, folder: str, origin: str
    ) -> None:
        folder = slugify(folder, "skill")
        dest = Path(agent["stage_dir"]) / "skills" / folder
        if dest.exists():
            return
        skill_md = tree.read_text(_join(skill_dir, "SKILL.md"))
        files = 0
        for rel in tree.walk(skill_dir):
            sub = rel[len(skill_dir) + 1 :] if skill_dir else rel
            if SECRET_FILE_RE.search(sub):
                self.need_credential(
                    _base(sub), f"credential file in skill '{folder}'", agent=agent["name"]
                )
                continue
            if tree.files[rel] > MAX_READ:
                self.not_imported.append(f"{rel}: too large to carry with the skill")
                continue
            data = tree.read_bytes(rel)
            if sub == "SKILL.md" and not frontmatter(skill_md).get("name"):
                desc = f"Moved from {origin}."
                data = f"---\nname: {folder}\ndescription: {desc}\n---\n\n".encode() + data
            elif sub == "SKILL.md":
                with contextlib.suppress(UnicodeDecodeError):
                    data = yaml_safe_frontmatter(data.decode("utf-8")).encode("utf-8")
            if looks_text(sub, data):
                text, found = redact(data.decode("utf-8", errors="replace"))
                if found:
                    self.redactions.append(
                        {
                            "agent": agent["name"],
                            "file": f"skills/{folder}/{sub}",
                            "kinds": sorted(set(found)),
                        }
                    )
                    data = text.encode("utf-8")
            target = dest / sub
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            files += 1
        if files:
            meta = frontmatter(skill_md)
            agent["skills"].append(
                {
                    "name": folder,
                    "description": meta.get("description", "")[:160],
                    "dir": str(dest),
                    "origin": origin,
                }
            )

    def new_agent(self, source: str, source_id: str, name: str, display: str) -> dict[str, Any]:
        stage_dir = Path(self.args.out_dir) / "agents" / name
        stage_dir.mkdir(parents=True, exist_ok=True)
        agent: dict[str, Any] = {
            "source": source,
            "source_id": source_id,
            "name": name,
            "display_name": display,
            "stage_dir": str(stage_dir),
            "stage_count": 0,
            "stage_bytes": 0,
            "files": [],
            "persona": [],
            "memory": {"memory_md": False, "recent": 0, "older": 0},
            "skills": [],
            "schedules": [],
            "mcp": [],
            "channels": [],
            "channel_notes": [],
            "model": "",
            "model_note": "",
        }
        self.agents.append(agent)
        return agent

    # ----------------------------------------------------------- OpenClaw

    def plan_openclaw(self, tree: Tree, found: dict[str, Any]) -> None:
        home = found["home"]
        config: dict[str, Any] = {}
        if found.get("config"):
            try:
                loaded = load_json5_with_includes(tree, found["config"], self.warnings)
                config = loaded if isinstance(loaded, dict) else {}
            except ValueError as exc:
                self.warnings.append(
                    f"openclaw.json could not be read ({exc}); agents were found from their "
                    "workspace folders only."
                )
        agents_cfg = _dict(config.get("agents"))
        defaults = _dict(agents_cfg.get("defaults"))
        entries: dict[str, dict[str, Any]] = {}
        raw_entries = agents_cfg.get("entries")
        if isinstance(raw_entries, dict):
            entries = {str(k): v for k, v in raw_entries.items() if isinstance(v, dict)}
        else:
            for item in _list(agents_cfg.get("list")):
                if isinstance(item, dict) and item.get("id"):
                    entries[str(item["id"])] = item
        if not entries:
            entries = {"main": {}}
        default_id = next((k for k, v in entries.items() if v.get("default")), None)
        default_id = default_id or ("main" if "main" in entries else next(iter(entries)))

        user_tz = str(defaults.get("userTimezone") or "")
        if user_tz and not valid_timezone(user_tz):
            self.warnings.append(f"Timezone '{user_tz}' is not a known timezone; using UTC.")
            user_tz = ""
        aliases = {}
        for model_id, meta in _dict(defaults.get("models")).items():
            if isinstance(meta, dict) and meta.get("alias"):
                aliases[str(meta["alias"])] = str(model_id)

        env_names: dict[str, str | None] = {}
        if tree.is_file(_join(home, ".env")):
            env_names = read_env_names(tree, _join(home, ".env"))
        for key in _dict(_dict(config.get("env")).get("vars")):
            if SECRET_KEY_RE.search(key):
                env_names.setdefault(key, None)
        jobs = self._openclaw_jobs(tree, home)
        channels = _dict(config.get("channels"))
        mcp = _dict(_dict(config.get("mcp")).get("servers"))
        skills_cfg = _dict(_dict(config.get("skills")).get("entries"))

        workspaces = {
            source_id: self._openclaw_workspace(
                tree, found, config, defaults, source_id, entry, default_id
            )
            for source_id, entry in entries.items()
        }
        for source_id, entry in entries.items():
            if self.only and source_id not in self.only:
                continue
            if entry.get("enabled") is False:
                self.not_imported.append(f"OpenClaw agent '{source_id}': disabled there")
                continue
            ws = workspaces[source_id]
            nested = {w for k, w in workspaces.items() if k != source_id and w and w != ws}
            identity = dict(_dict(entry.get("identity")))
            if ws and tree.is_file(_join(ws, "IDENTITY.md")):
                for key, value in identity_from_markdown(
                    tree.read_text(_join(ws, "IDENTITY.md"))
                ).items():
                    identity.setdefault(key, value)
            display = str(identity.get("name") or entry.get("name") or "").strip()
            fallback = "openclaw" if source_id == "main" else f"openclaw-{source_id}"
            desired = display if display or source_id == "main" else source_id
            name = self.choose_name(source_id, desired, fallback)
            agent = self.new_agent("OpenClaw", source_id, name, display or name)
            raw_model = entry.get("model", defaults.get("model"))
            if isinstance(raw_model, dict):
                raw_model = raw_model.get("primary")
            provider = model = None
            origin = ""
            if isinstance(raw_model, str) and raw_model.strip():
                ref = aliases.get(raw_model.strip(), raw_model.strip())
                origin = ref
                head, _, tail = ref.partition("/")
                if tail:
                    provider = OPENCLAW_PROVIDERS.get(head.lower(), head.lower())
                    model = tail
                else:
                    provider, model = None, None
                    self.warnings.append(f"{name}: model '{ref}' has no provider; not mapped.")
            agent["model"], agent["model_note"] = self.map_model(source_id, provider, model, origin)
            if ws is not None:
                self._openclaw_workspace_files(tree, agent, ws, identity, nested)
            else:
                self.warnings.append(
                    f"{name}: its workspace folder was not in the export, so persona and "
                    "memory could not be imported."
                )
            allow = entry.get("skills", defaults.get("skills"))
            self._openclaw_skills(tree, agent, home, ws, source_id, allow, skills_cfg)
            agent_jobs = [j for j in jobs if (j.get("agentId") or default_id) == source_id]
            for job in agent_jobs:
                self._openclaw_job(agent, job, user_tz)
            if source_id == default_id:
                self._openclaw_mcp(agent, mcp)
                self._channels_openclaw(agent, channels)
        for agent in self.agents:
            agent.setdefault("timezone", user_tz)
        # Secrets the whole home held.
        target = self.agents[0]["name"] if len(self.agents) == 1 else ""
        for name_, _ in sorted(env_names.items()):
            if SECRET_KEY_RE.search(name_) or name_.endswith("_KEY"):
                provider = ENV_PROVIDER_HINTS.get(name_)
                self.need_credential(
                    name_,
                    "model provider key" if provider else "set in the OpenClaw environment",
                    agent="" if provider else target,
                    provider=provider or "",
                )
        for profile, raw_meta in _dict(_dict(config.get("auth")).get("profiles")).items():
            meta = _dict(raw_meta)
            provider = OPENCLAW_PROVIDERS.get(
                str(meta.get("provider") or profile.split(":")[0]).lower(), ""
            )
            mode = str(meta.get("mode") or "")
            if provider == "openai-codex" or (provider == "openai" and "oauth" in mode):
                self._codex_after()
            elif provider in PROVIDER_KEYS:
                self.need_credential(
                    PROVIDER_KEYS[provider],
                    f"model provider ({profile}, {mode or 'api key'})",
                    provider=provider,
                )
        for pid, raw_meta in _dict(_dict(config.get("models")).get("providers")).items():
            olano = OPENCLAW_PROVIDERS.get(str(pid).lower())
            meta = _dict(raw_meta)
            if meta.get("baseUrl") and not olano:
                self.not_imported.append(
                    f"Custom model provider '{pid}': Olano has no matching provider; "
                    "pick one of the connected models on the Providers page"
                )
            if meta.get("apiKey") and olano in PROVIDER_KEYS:
                self.need_credential(
                    PROVIDER_KEYS[olano], f"model provider '{pid}'", provider=olano
                )
        creds = tree.walk(_join(home, "credentials"))
        if creds:
            self.not_imported.append(
                f"credentials/ ({_count(len(creds), 'file')}): channel sign-in data; connect the "
                "channels again instead"
            )
        agent_files = tree.walk(_join(home, "agents"))
        if any(rel.endswith("auth-profiles.json") for rel in agent_files):
            self.not_imported.append("auth-profiles.json: saved provider sign-ins (never copied)")
        if any("/sessions/" in rel for rel in agent_files) or tree.is_dir(_join(home, "sessions")):
            self.not_imported.append("sessions/: chat history stays behind")
        if tree.is_dir(_join(home, "devices")):
            self.not_imported.append("devices/: paired devices stay behind")

    def _openclaw_workspace(
        self,
        tree: Tree,
        found: dict[str, Any],
        config: dict[str, Any],
        defaults: dict[str, Any],
        source_id: str,
        entry: dict[str, Any],
        default_id: str,
    ) -> str | None:
        home = found["home"]
        candidates: list[str | None] = []
        resolve = found["resolve"]
        if entry.get("workspace"):
            candidates.append(resolve(str(entry["workspace"])))
        ws_default = defaults.get("workspace")
        if source_id == default_id:
            if ws_default:
                candidates.append(resolve(str(ws_default)))
            candidates.append(_join(home, "workspace"))
        if ws_default:
            base = resolve(str(ws_default))
            if base:
                candidates.append(_join(base, source_id))
        candidates += [_join(home, f"workspace-{source_id}"), _join(home, "workspace", source_id)]
        for cand in found.get("workspace_dirs", []):
            if _base(cand) in (f"workspace-{source_id}",) or (
                source_id == default_id and _base(cand) == "workspace"
            ):
                candidates.append(cand)
        if found.get("bare"):
            candidates.insert(0, home)
        for cand in candidates:
            if cand is not None and tree.is_dir(cand):
                return cand
        return None

    def _openclaw_workspace_files(
        self,
        tree: Tree,
        agent: dict[str, Any],
        ws: str,
        identity: dict[str, Any],
        nested: set[str] | None = None,
    ) -> None:
        kb = "knowledgebase/imported-openclaw"
        handled: set[str] = set()

        def text(name: str) -> str | None:
            rel = _join(ws, name)
            handled.add(rel)
            return tree.read_text(rel) if tree.is_file(rel) else None

        for name in ("SOUL.md", "USER.md", "TOOLS.md"):
            body = text(name)
            if body is not None and not is_stock(name, body):
                self.stage_bytes(agent, name, _norm_keep(body), _join(ws, name))
                agent["persona"].append(name)
        body = text("AGENTS.md")
        if body is not None and not is_stock("AGENTS.md", body):
            kept = _strip_stock_sections(body)
            if kept:
                note = (
                    "<!-- Moved from OpenClaw. Sections that were OpenClaw's own defaults were "
                    f"left out; the original is in {kb}/AGENTS.md. -->\n\n"
                )
                self.stage_bytes(agent, "AGENTS.md", (note + kept + "\n").encode(), "AGENTS.md")
                agent["persona"].append("AGENTS.md")
            self.stage_bytes(agent, f"{kb}/AGENTS.md", _norm_keep(body), _join(ws, "AGENTS.md"))
        body = text("IDENTITY.md")
        if body is not None and not is_stock("IDENTITY.md", body):
            self.stage_bytes(agent, "IDENTITY.md", _norm_keep(body), _join(ws, "IDENTITY.md"))
            agent["persona"].append("IDENTITY.md")
        elif identity.get("name"):
            lines = ["# Identity", ""]
            for key in ("name", "creature", "vibe", "theme", "emoji", "avatar"):
                if identity.get(key):
                    lines.append(f"- **{key.title()}:** {identity[key]}")
            self.stage_bytes(agent, "IDENTITY.md", ("\n".join(lines) + "\n").encode(), "config")
            agent["persona"].append("IDENTITY.md (from the OpenClaw config)")
        body = text("MEMORY.md")
        if body is not None and _norm(body):
            self.stage_bytes(agent, "MEMORY.md", _norm_keep(body), _join(ws, "MEMORY.md"))
            agent["memory"]["memory_md"] = True
        for name, why in (
            ("HEARTBEAT.md", "the heartbeat checklist"),
            ("BOOT.md", "the start-up checklist"),
            ("DREAMS.md", "dream notes"),
        ):
            body = text(name)
            if body is not None and not is_stock(name, body):
                self.stage_bytes(agent, f"{kb}/{name}", _norm_keep(body), _join(ws, name))
                agent["kept_for_reference"] = [*agent.get("kept_for_reference", []), why]
        text("BOOTSTRAP.md")
        cutoff = self.today - dt.timedelta(days=RECENT_DAYS)
        for rel in tree.walk(_join(ws, "memory")):
            handled.add(rel)
            sub = rel[len(_join(ws, "memory")) + 1 :]
            m = re.fullmatch(r"(\d{4}-\d{2}-\d{2})(?:[-_ ].*)?\.md", sub)
            if sub.endswith((".sqlite", ".sqlite-wal", ".sqlite-shm", ".db")):
                self.not_imported.append(
                    "memory search index (memory/*.sqlite): Olano builds its own from the notes"
                )
                continue
            if m and "/" not in sub:
                try:
                    day = dt.date.fromisoformat(m.group(1))
                except ValueError:
                    day = None
                if day and day >= cutoff and sub == f"{m.group(1)}.md":
                    self.stage_file(tree, agent, rel, f"memories/{sub}")
                    agent["memory"]["recent"] += 1
                    continue
                self.stage_file(tree, agent, rel, f"{kb}/memory/{sub}")
                agent["memory"]["older"] += 1
                continue
            self.stage_file(tree, agent, rel, f"{kb}/memory/{sub}")
            agent["memory"]["older"] += 1
        for folder in (".learnings", "memory/dreaming"):
            for rel in tree.walk(_join(ws, folder)):
                if rel in handled:
                    continue
                handled.add(rel)
                sub = rel[len(_join(ws, folder)) + 1 :]
                self.stage_file(tree, agent, rel, f"{kb}/{folder.lstrip('.')}/{sub}")
        skip_top = {"skills", ".openclaw", ".agents", ".git", "memory"}
        others = 0
        inside = [n for n in nested or set() if n.startswith(f"{ws}/") or not ws]
        for rel in tree.walk(ws):
            if rel in handled or any(rel.startswith(f"{n}/") for n in inside):
                continue
            sub = rel[len(ws) + 1 :] if ws else rel
            top = sub.split("/", 1)[0]
            if top in skip_top or _base(sub) in (".DS_Store", "Thumbs.db"):
                continue
            if sub.endswith(".zip") and top == sub and "workspace" in sub:
                self.not_imported.append(f"{sub}: an OpenClaw workspace snapshot")
                continue
            dest = f"imported-openclaw/{sub}" if top in RESERVED_TOP else sub
            self.stage_file(tree, agent, rel, dest)
            others += 1
        agent["other_files"] = others

    def _openclaw_skills(
        self,
        tree: Tree,
        agent: dict[str, Any],
        home: str,
        ws: str | None,
        source_id: str,
        allow: Any,
        skills_cfg: Any,
    ) -> None:
        sources = []
        if ws is not None:
            sources += [_join(ws, "skills"), _join(ws, ".agents/skills")]
        sources += [_join(home, "skills"), _join(home, f"agents/{source_id}/agent/workshop-skills")]
        found: dict[str, str] = {}
        for src in sources:
            if not tree.is_dir(src):
                continue
            for child in tree.children(src):
                skill_dir = _join(src, child)
                if not tree.is_file(_join(skill_dir, "SKILL.md")):
                    continue
                meta = frontmatter(tree.read_text(_join(skill_dir, "SKILL.md")))
                skill_name = meta.get("name") or child
                found.setdefault(skill_name, skill_dir)
        allowed = None if allow is None else {str(a) for a in allow if isinstance(allow, list)}
        entries = _dict(skills_cfg)
        for skill_name, skill_dir in sorted(found.items()):
            if allowed is not None and skill_name not in allowed:
                continue
            cfg = _dict(entries.get(skill_name))
            if cfg.get("enabled") is False:
                self.not_imported.append(f"skill '{skill_name}': turned off in OpenClaw")
                continue
            self.stage_skill(tree, agent, skill_dir, _base(skill_dir), "OpenClaw")
            for env_name in _dict(cfg.get("env")):
                self.need_credential(
                    env_name, f"used by the skill '{skill_name}'", agent=agent["name"]
                )
            if cfg.get("apiKey"):
                self.need_credential(
                    f"{slugify(skill_name).upper().replace('-', '_')}_API_KEY",
                    f"API key of the skill '{skill_name}'",
                    agent=agent["name"],
                )
        if allowed:
            missing = sorted(allowed - set(found))
            if missing:
                self.not_imported.append(
                    "OpenClaw's own skills ("
                    + ", ".join(missing)
                    + "): Olano ships its own; ask me to find equivalents"
                )

    def _openclaw_jobs(self, tree: Tree, home: str) -> list[dict[str, Any]]:
        jobs: dict[str, dict[str, Any]] = {}
        legacy = _join(home, "cron/jobs.json")
        if tree.is_file(legacy):
            try:
                data = json.loads(tree.read_text(legacy))
                items = data.get("jobs", []) if isinstance(data, dict) else data
                for job in items if isinstance(items, list) else []:
                    if isinstance(job, dict):
                        jobs[str(job.get("id") or len(jobs))] = job
            except (ValueError, AttributeError):
                self.warnings.append("cron/jobs.json could not be read; its jobs were skipped.")
        db = _join(home, "state/openclaw.sqlite")
        if tree.is_file(db):
            try:
                with tree.sqlite(db) as con:
                    rows = con.execute(
                        "SELECT job_id, enabled, agent_id, job_json FROM cron_jobs "
                        "ORDER BY sort_order"
                    ).fetchall()
                for job_id, enabled, agent_id, job_json in rows:
                    job = json.loads(job_json) if job_json else {}
                    if not isinstance(job, dict):
                        continue
                    job.setdefault("id", job_id)
                    job["enabled"] = bool(enabled)
                    if agent_id and not job.get("agentId"):
                        job["agentId"] = agent_id
                    jobs[str(job_id)] = job
            except (sqlite3.Error, ValueError, ImportProblem) as exc:
                self.warnings.append(f"Scheduled jobs in the state database were skipped ({exc}).")
        return list(jobs.values())

    def _openclaw_job(self, agent: dict[str, Any], job: dict[str, Any], user_tz: str) -> None:
        label = str(job.get("displayName") or job.get("name") or job.get("id") or "job")
        schedule = _dict(job.get("schedule"))
        payload = _dict(job.get("payload"))
        kind = payload.get("kind")
        if kind == "agentTurn":
            prompt = str(payload.get("message") or "")
        elif kind == "systemEvent":
            prompt = str(payload.get("text") or "")
        else:
            self.not_imported.append(
                f"Scheduled job '{label}': it runs a {kind or 'non-agent'} step, not an agent turn"
            )
            return
        if not prompt.strip():
            self.not_imported.append(f"Scheduled job '{label}': it has no prompt")
            return
        tz = str(schedule.get("tz") or job.get("tz") or user_tz or "")
        delivery = _dict(job.get("delivery"))
        note = ""
        if delivery.get("mode") == "announce" and delivery.get("channel"):
            target = f" {delivery['to']}" if delivery.get("to") else ""
            note = f"OpenClaw sent the result to {delivery['channel']}{target}"
        self._add_schedule(
            agent,
            label,
            prompt,
            schedule.get("kind"),
            expr=schedule.get("expr"),
            every_ms=schedule.get("everyMs"),
            anchor=schedule.get("anchorMs"),
            at=schedule.get("at"),
            tz=tz,
            enabled=job.get("enabled", True) is not False,
            note=note,
        )

    def _add_schedule(
        self,
        agent: dict[str, Any],
        label: str,
        prompt: str,
        kind: Any,
        *,
        expr: Any = None,
        every_ms: Any = None,
        anchor: Any = None,
        at: Any = None,
        tz: str,
        enabled: bool,
        note: str = "",
        repeat_left: int | None = None,
    ) -> None:
        notes = [note] if note else []
        if tz and not valid_timezone(tz):
            notes.append(f"its timezone '{tz}' is not known here, so it runs on UTC")
            tz = ""
        if not tz:
            tz = "UTC"
            notes.append("no timezone was recorded, so it runs on UTC")
        entry: dict[str, Any] = {"name": label[:80], "prompt": prompt, "timezone": tz}
        if kind == "cron" and isinstance(expr, str):
            cron, extra = standard_cron(expr)
            if cron is None:
                self.not_imported.append(f"Scheduled job '{label}': {'; '.join(extra)}")
                return
            entry["schedule"] = cron
            notes += extra
        elif kind in ("every", "interval"):
            try:
                minutes = float(every_ms) / 60000 if every_ms else 0.0
            except (TypeError, ValueError):
                minutes = 0.0
            when = parse_time(anchor)
            if when and tz != "UTC" and valid_timezone(tz):
                from zoneinfo import ZoneInfo

                when = when.astimezone(ZoneInfo(tz))
            cron = interval_cron(minutes, when) if minutes else None
            if cron is None:
                self.not_imported.append(
                    f"Scheduled job '{label}': runs every {minutes:g} minutes, which a cron "
                    "line cannot express; ask me to pick the nearest schedule"
                )
                return
            entry["schedule"] = cron
        elif kind in ("at", "once"):
            when = parse_time(at)
            if when is None:
                self.not_imported.append(f"Scheduled job '{label}': its run time is unreadable")
                return
            if when <= self.now:
                self.not_imported.append(f"Scheduled job '{label}': a one-off that already ran")
                return
            entry["run_at"] = when.isoformat()
        else:
            self.not_imported.append(f"Scheduled job '{label}': its schedule type is not supported")
            return
        if repeat_left is not None and "run_at" not in entry:
            notes.append(
                f"it was set to run {_count(repeat_left, 'more time')}; Olano repeats it "
                "until you pause it"
            )
        entry["paused"] = not enabled
        if notes:
            entry["notes"] = notes
        agent["schedules"].append(entry)

    def _openclaw_mcp(self, agent: dict[str, Any], servers: Any) -> None:
        for name, cfg in (servers or {}).items() if isinstance(servers, dict) else []:
            if isinstance(cfg, dict):
                self._add_mcp(agent, str(name), cfg)

    def _add_mcp(self, agent: dict[str, Any], name: str, cfg: dict[str, Any]) -> None:
        if cfg.get("enabled") is False or cfg.get("disabled") is True:
            self.not_imported.append(f"MCP server '{name}': turned off there")
            return
        args: dict[str, Any] = {"agent": agent["name"]}
        needs: list[str] = []
        needs_by_hand: list[str] = []
        if cfg.get("command"):
            args.update(url=name, transport="stdio", command=str(cfg["command"]))
            if isinstance(cfg.get("args"), list):
                args["command_args"], found = scrub_command_args([str(a) for a in cfg["args"]])
                if found:
                    needs_by_hand.append(f"a key in its command line ({', '.join(found)})")
            env = {}
            for key, value in (cfg.get("env") or {}).items():
                ref = ENV_REF_RE.match(str(value))
                if ref or SECRET_KEY_RE.search(key) or redact(str(value))[1]:
                    vault_name = ref.group(1) if ref else key
                    env[key] = "${vault:" + vault_name + "}"
                    needs.append(vault_name)
                else:
                    env[key] = str(value)
            if env:
                args["env"] = env
        elif cfg.get("url"):
            transport = str(cfg.get("transport") or cfg.get("type") or "http").lower()
            url, found = scrub_url(str(cfg["url"]))
            if found:
                needs_by_hand.append(f"a key in its URL ({', '.join(found)})")
            args.update(url=url, transport="sse" if transport == "sse" else "http")
            headers = {}
            for key, value in (cfg.get("headers") or {}).items():
                text = str(value)
                refs = re.findall(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}", text)
                if refs:
                    for ref_name in refs:
                        needs.append(ref_name)
                    headers[key] = re.sub(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}", r"${vault:\1}", text)
                elif SECRET_KEY_RE.search(key) or key.lower() == "authorization" or redact(text)[1]:
                    vault_name = f"{slugify(name).upper().replace('-', '_')}_TOKEN"
                    prefix = "Bearer " if text.lower().startswith("bearer ") else ""
                    headers[key] = prefix + "${vault:" + vault_name + "}"
                    needs.append(vault_name)
                else:
                    headers[key] = text
            if headers:
                args["headers"] = headers
            if str(cfg.get("auth") or "").lower() == "oauth":
                args["auth"] = "oauth"
        else:
            self.not_imported.append(f"MCP server '{name}': neither a command nor a URL")
            return
        for vault_name in needs:
            self.need_credential(
                vault_name, f"used by the MCP server '{name}'", agent=agent["name"]
            )
        for what in needs_by_hand:
            self.warnings.append(
                f"MCP server '{name}' had {what}; it was removed. Enter the key again after "
                "the import, as an env variable or a header that reads it from the vault."
            )
        local = [a for a in args.get("command_args", []) if a.startswith(("/", "~"))]
        if local:
            self.warnings.append(
                f"MCP server '{name}' points at {', '.join(local)} on the old machine; "
                "check the path exists here or change it after the import."
            )
        agent["mcp"].append({"name": name, "args": args, "needs": needs})

    def _channels_openclaw(self, agent: dict[str, Any], channels: Any) -> None:
        for cid, cfg in (channels or {}).items() if isinstance(channels, dict) else []:
            if not isinstance(cfg, dict) or cfg.get("enabled") is False:
                continue
            secret_key_names = sorted(
                k for k, v in cfg.items() if SECRET_KEY_RE.search(k) and isinstance(v, str) and v
            )
            allow = _list(cfg.get("allowFrom"))
            self._add_channel(
                agent, str(cid).lower(), [str(a) for a in allow], secret_key_names, cfg
            )

    def _add_channel(
        self,
        agent: dict[str, Any],
        cid: str,
        allow: list[str],
        secret_key_names: list[str],
        cfg: dict[str, Any] | None = None,
    ) -> None:
        mapping = CHANNELS.get(cid)
        if mapping is None:
            self.not_imported.append(f"Channel '{cid}': Olano has no connector for it")
            return
        olano_type, how, token_names = mapping
        allow = [a for a in allow if a and a != "*"]
        item: dict[str, Any] = {"type": olano_type, "source": cid, "how": how, "allow": allow}
        if how == "token":
            entry: dict[str, Any] = {"type": olano_type}
            if allow and olano_type in ALLOW_LIST_CHANNELS:
                entry["allowed_users"] = [int(a) if a.isdigit() else a for a in allow]
            agent["channels"].append(entry)
            for token_name in token_names:
                self.need_credential(
                    token_name, f"{cid} bot for {agent['name']}", agent=agent["name"]
                )
                self.after.append(
                    {
                        "tool": "magic_link_request_secret",
                        "args": {
                            "name": token_name,
                            "agent": agent["name"],
                            "reason": f"Connects {agent['name']} to {cid.title()}.",
                        },
                        "why": f"{cid.title()} token for {agent['name']}",
                    }
                )
        elif how == "link":
            self.after.append(
                {
                    "tool": "magic_link_connect_channels",
                    "args": {"platforms": LINK_PLATFORM[olano_type], "agent": agent["name"]},
                    "why": f"pair {cid.title()} again by QR code",
                }
            )
        item["secret_key_names"] = secret_key_names
        agent["channel_notes"].append(item)

    def _codex_after(self) -> None:
        if not any(a["tool"] == "magic_link_connect_service" for a in self.after):
            self.after.append(
                {
                    "tool": "magic_link_connect_service",
                    "args": {"service_name": "openai-codex"},
                    "why": "sign in to the ChatGPT/Codex subscription again",
                }
            )

    # ----------------------------------------------------------- Hermes

    def plan_hermes(self, tree: Tree, found: dict[str, Any]) -> None:
        homes = [("default", found["home"])]
        profiles = _join(found["home"], "profiles")
        for child in tree.children(profiles):
            rel = _join(profiles, child)
            if tree.is_dir(rel) and any(
                tree.is_file(_join(rel, n)) or tree.is_dir(_join(rel, n))
                for n in ("config.yaml", "SOUL.md", "memories", "skills", "cron")
            ):
                homes.append((child, rel))
        for profile, home in homes:
            if self.only and profile not in self.only:
                continue
            self._hermes_profile(tree, profile, home, found["home"])

    def _hermes_profile(self, tree: Tree, profile: str, home: str, root: str) -> None:
        config: dict[str, Any] = {}
        if tree.is_file(_join(home, "config.yaml")):
            try:
                loaded = parse_yaml(tree.read_text(_join(home, "config.yaml")))
                config = loaded if isinstance(loaded, dict) else {}
            except ValueError as exc:
                self.warnings.append(
                    f"Hermes config.yaml ({profile}) could not be read ({exc}); its model, "
                    "timezone and MCP servers were not imported."
                )
        # A profile reads its own .env only: Hermes copies one in when the
        # profile is made (channel keys left out), so the root's is no fallback.
        env: dict[str, str | None] = {}
        if tree.is_file(_join(home, ".env")):
            env = dict(read_env_names(tree, _join(home, ".env")))
        soul = _join(home, "SOUL.md")
        soul_body = tree.read_text(soul) if tree.is_file(soul) else None
        if soul_body is not None and is_stock("SOUL.md", soul_body):
            soul_body = None
        # The default profile has no name of its own ("hermes" says nothing), so
        # a persona its SOUL.md names ("You are Tock, ...") names the agent.
        persona_name = soul_persona_name(soul_body or "") if profile == "default" else ""
        fallback = "hermes" if profile == "default" else f"hermes-{profile}"
        desired = profile if profile != "default" else persona_name
        name = self.choose_name(profile, desired, fallback)
        if profile != "default":
            display = profile.replace("-", " ").title()
        else:
            display = persona_name or "Hermes"
        agent = self.new_agent("Hermes Agent", profile, name, display)

        model_cfg = config.get("model")
        model_id = provider_raw = None
        if isinstance(model_cfg, dict):
            model_id = model_cfg.get("default") or model_cfg.get("model")
            provider_raw = str(model_cfg.get("provider") or "auto").lower()
            base_url = str(model_cfg.get("base_url") or "")
        elif isinstance(model_cfg, str):
            model_id, provider_raw, base_url = model_cfg, "auto", ""
        else:
            base_url = ""
        provider = model = None
        origin = ""
        if isinstance(model_id, str) and model_id.strip():
            model_id = model_id.strip()
            origin = f"{model_id} via {provider_raw}"
            if provider_raw == "auto":
                provider_raw = (
                    "openrouter"
                    if "OPENROUTER_API_KEY" in env or "/" in model_id
                    else ("anthropic" if "ANTHROPIC_API_KEY" in env else "openrouter")
                )
            if provider_raw == "custom" and re.search(r"(localhost|127\.0\.0\.1):11434", base_url):
                provider, model = "ollama", model_id
            elif provider_raw in HERMES_PROVIDERS:
                provider = HERMES_PROVIDERS[provider_raw]
                model = model_id
                if provider not in ("openrouter", "vercel") and "/" in model:
                    model = model.split("/", 1)[1]
                if provider == "anthropic":
                    model = re.sub(r"(\d)\.(\d)", r"\1-\2", model)
            else:
                self.not_imported.append(
                    f"Model provider '{provider_raw}' ({profile}): Olano has no connector for it"
                )
        agent["model"], agent["model_note"] = self.map_model(profile, provider, model, origin)

        tz = str(env.get("HERMES_TIMEZONE") or config.get("timezone") or "")
        if tz and not valid_timezone(tz):
            self.warnings.append(f"Timezone '{tz}' ({profile}) is not known; using UTC.")
            tz = ""
        agent["timezone"] = tz

        if soul_body is not None:
            self.stage_bytes(agent, "SOUL.md", _norm_keep(soul_body), soul)
            agent["persona"].append("SOUL.md")
        for src_name, dest, title in (
            ("MEMORY.md", "MEMORY.md", "Memory"),
            ("USER.md", "USER.md", "User Profile"),
        ):
            rel = _join(home, "memories", src_name)
            if not tree.is_file(rel):
                continue
            entries = [e.strip() for e in tree.read_text(rel).split("\n§\n") if e.strip()]
            if not entries:
                continue
            lines = [f"# {title}", "", "## Moved from Hermes Agent", ""]
            for note in entries:
                first, *rest = note.split("\n")
                lines.append(f"- {first}")
                lines += [f"  {line}" if line else "" for line in rest]
            self.stage_bytes(agent, dest, ("\n".join(lines) + "\n").encode(), rel)
            if dest == "MEMORY.md":
                agent["memory"]["memory_md"] = True
                agent["memory"]["entries"] = len(entries)
            else:
                agent["persona"].append(f"USER.md ({_count(len(entries), 'note')} about you)")
        self._hermes_skills(tree, agent, home)
        jobs_rel = _join(home, "cron/jobs.json")
        if tree.is_file(jobs_rel):
            try:
                data = json.loads(tree.read_text(jobs_rel))
            except ValueError:
                data = None
                self.warnings.append(f"cron/jobs.json ({profile}) could not be read.")
            items: list[Any] = []
            if isinstance(data, dict):
                items = data["jobs"] if isinstance(data.get("jobs"), list) else list(data.values())
            elif isinstance(data, list):
                items = data
            for job in items:
                if isinstance(job, dict):
                    self._hermes_job(agent, job, tz)
        servers = config.get("mcp_servers")
        if isinstance(servers, dict):
            for sname, scfg in servers.items():
                if isinstance(scfg, dict):
                    self._add_mcp(agent, str(sname), scfg)
        platforms: dict[str, dict[str, Any]] = {}
        for key, value in env.items():
            prefix = key.split("_", 1)[0]
            platform = HERMES_ENV_PLATFORMS.get(prefix)
            if not platform or "_" not in key:
                continue
            plat = platforms.setdefault(platform, {"allow": [], "key_names": [], "on": False})
            if key.endswith("_ALLOWED_USERS"):
                plat["allow"] = [v.strip() for v in (value or "").split(",") if v.strip()]
            elif key.endswith("_HOME_CHANNEL"):
                continue
            elif key.endswith("_ENABLED"):
                plat["on"] = plat["on"] or str(value).lower() in ("1", "true", "yes", "on")
            else:
                plat["key_names"].append(key)
                plat["on"] = True
        shared_allow = [
            v.strip() for v in (env.get("GATEWAY_ALLOWED_USERS") or "").split(",") if v.strip()
        ]
        for platform, plat in sorted(platforms.items()):
            if plat["on"]:
                allow = plat["allow"] or shared_allow
                self._add_channel(agent, platform, allow, sorted(plat["key_names"]))
        for key in sorted(env):
            provider_hint = ENV_PROVIDER_HINTS.get(key)
            if provider_hint:
                self.need_credential(key, "model provider key", provider=provider_hint)
            elif SECRET_KEY_RE.search(key) and key.split("_", 1)[0] not in HERMES_ENV_PLATFORMS:
                self.need_credential(key, f"set in the Hermes environment ({profile})", agent=name)
        if tree.is_file(_join(home, "auth.json")):
            self.not_imported.append(
                f"auth.json ({profile}): saved sign-ins are never copied; sign in again"
            )
            if provider == "openai-codex":
                self._codex_after()
        for kind, label in (("sessions", "chat history"), ("state.db", "chat history database")):
            rel = _join(home, kind)
            if tree.is_dir(rel) or tree.is_file(rel):
                self.not_imported.append(f"{kind} ({profile}): {label} stays behind")

    def _hermes_skills(self, tree: Tree, agent: dict[str, Any], home: str) -> None:
        skills = _join(home, "skills")
        if not tree.is_dir(skills):
            return
        manifest: dict[str, str] = {}
        if tree.is_file(_join(skills, ".bundled_manifest")):
            for line in tree.read_text(_join(skills, ".bundled_manifest")).splitlines():
                line = line.strip()
                if line:
                    name, _, digest = line.partition(":")
                    manifest[name.strip()] = digest.strip()
        excluded = {
            ".git",
            ".github",
            ".hub",
            ".archive",
            ".curator_backups",
            ".locks",
            ".venv",
            "venv",
            "node_modules",
            "site-packages",
            "__pycache__",
            ".tox",
            ".nox",
        }
        dirs = sorted(
            _parent(rel)
            for rel in tree.walk(skills)
            if _base(rel) == "SKILL.md"
            and not set(rel[len(skills) + 1 :].split("/")[:-1]) & excluded
        )
        chosen: list[str] = []
        for d in dirs:
            if not any(d.startswith(c + "/") for c in chosen):
                chosen.append(d)
        bundled = 0
        for skill_dir in chosen:
            meta = frontmatter(tree.read_text(_join(skill_dir, "SKILL.md")))
            skill_name = meta.get("name") or _base(skill_dir)
            if skill_name in manifest:
                digest = manifest[skill_name]
                if not digest or _hermes_dir_hash(tree, skill_dir) == digest:
                    bundled += 1
                    continue
            self.stage_skill(tree, agent, skill_dir, _base(skill_dir), "Hermes Agent")
        if bundled:
            self.not_imported.append(
                f"{bundled} skills that came with Hermes Agent and were never changed "
                "(Olano ships its own)"
            )

    def _hermes_job(self, agent: dict[str, Any], job: dict[str, Any], tz: str) -> None:
        label = str(job.get("name") or job.get("id") or "job")
        prompt = str(job.get("prompt") or "")
        if job.get("no_agent") or (job.get("script") and not prompt.strip()):
            self.not_imported.append(
                f"Scheduled job '{label}': it runs a script, not an agent turn"
            )
            return
        if job.get("monitor_script") or job.get("monitor_url"):
            self.not_imported.append(f"Scheduled job '{label}': a monitor, not an agent turn")
            return
        if not prompt.strip():
            self.not_imported.append(f"Scheduled job '{label}': it has no prompt")
            return
        skills = job.get("skills") or ([job["skill"]] if job.get("skill") else [])
        if skills:
            names = ", ".join(str(s) for s in skills)
            prompt = f"Use the {names} skill{'s' if len(skills) > 1 else ''}.\n\n{prompt}"
        repeat = _dict(job.get("repeat"))
        left = None
        if isinstance(repeat.get("times"), int):
            left = repeat["times"] - int(repeat.get("completed") or 0)
            if left <= 0:
                self.not_imported.append(f"Scheduled job '{label}': it finished its repeats")
                return
        schedule = _dict(job.get("schedule"))
        enabled = job.get("enabled", True) is not False and job.get("state") != "paused"
        deliver = str(job.get("deliver") or "")
        note = (
            f"Hermes sent the result to {deliver}" if deliver not in ("", "local", "origin") else ""
        )
        minutes = schedule.get("minutes")
        self._add_schedule(
            agent,
            label,
            prompt,
            schedule.get("kind"),
            expr=schedule.get("expr"),
            every_ms=(minutes * 60000) if isinstance(minutes, int | float) else None,
            anchor=job.get("next_run_at") or job.get("created_at"),
            at=schedule.get("run_at"),
            tz=str(job.get("timezone") or tz or ""),
            enabled=enabled,
            note=note,
            repeat_left=left,
        )

    # ----------------------------------------------------------- output

    def steps(self) -> list[dict[str, Any]]:
        steps: list[dict[str, Any]] = []

        def add(tool: str, args: dict[str, Any], why: str, **extra: Any) -> int:
            steps.append({"n": len(steps) + 1, "tool": tool, "args": args, "why": why, **extra})
            return len(steps)

        for agent in self.agents:
            name = agent["name"]
            create: dict[str, Any] = {
                "name": name,
                "display_name": agent["display_name"],
                "description": agent["description"],
                "system_prompt": agent["system_prompt"],
            }
            if agent["model"]:
                create["model"] = agent["model"]
            if agent["channels"]:
                create["extra"] = {"channels": agent["channels"]}
            add("olano_create_agent", create, f"create {name}")
            if agent["files"]:
                add(
                    "olano_write_agent_file",
                    {
                        "agent": name,
                        "path": "",
                        "source": str(Path(agent["stage_dir"]) / "workspace"),
                        "overwrite": True,
                    },
                    f"copy {len(agent['files'])} persona, memory and other files",
                )
            for skill in agent["skills"]:
                add(
                    "olano_install_skill",
                    {"source_dir": skill["dir"], "agent": name, "overwrite": False},
                    f"install the skill {skill['name']}",
                )
            for server in agent["mcp"]:
                add("olano_add_mcp_server", server["args"], f"add the MCP server {server['name']}")
            for job in agent["schedules"]:
                args = {
                    "agent": name,
                    "name": job["name"],
                    "prompt": job["prompt"],
                    "timezone": job["timezone"],
                }
                if "schedule" in job:
                    args["schedule"] = job["schedule"]
                else:
                    args["run_at"] = job["run_at"]
                n = add("olano_scheduler_create", args, f"schedule '{job['name']}'")
                if job.get("paused"):
                    add(
                        "olano_scheduler_update",
                        {"task_id": f"<id from step {n}>", "enabled": False},
                        f"pause '{job['name']}' (it was paused there)",
                        uses_result_of=n,
                    )
            add("olano_start_agent", {"name": name}, f"start {name} with everything in place")
        return steps

    def _merge_shared_credential_names(self) -> None:
        """Ask once for a value several agents use: it goes in for all of them.

        Channel tokens stay per agent, since two agents on Telegram are two
        bots with two tokens. Provider keys are already deployment-wide.
        """
        token_names = {t for _, _, names in CHANNELS.values() for t in names}
        groups: dict[str, list[dict[str, Any]]] = {}
        for entry in self.credential_names:
            if not entry.get("provider") and entry["name"] not in token_names:
                groups.setdefault(entry["name"], []).append(entry)
        merged: list[dict[str, Any]] = []
        done: set[str] = set()
        for entry in self.credential_names:
            group = groups.get(entry["name"])
            if not group or len(group) == 1:
                merged.append(entry)
                continue
            if entry["name"] in done:
                continue
            done.add(entry["name"])
            whys = _dedupe([w for e in group for w in e["why"].split("; ")])
            merged.append({"name": entry["name"], "why": "; ".join(whys) + "; one value for all"})
        self.credential_names = merged

    def finish(self, export: Path, kind: str, tree: Tree) -> dict[str, Any]:
        source = "OpenClaw" if kind == "openclaw" else "Hermes Agent"
        for agent in self.agents:
            agent["description"] = (
                f"Moved from {source} ({agent['source_id']}) on {self.today.isoformat()}."
            )
            agent["system_prompt"] = _system_prompt(agent, source)
            for item in agent["mcp"]:
                if item["args"].get("auth") == "oauth":
                    self.after.append(
                        {
                            "tool": "magic_link_connect_service",
                            "args": {"service_name": item["args"]["url"], "agent": agent["name"]},
                            "why": f"sign in to the MCP server {item['name']}",
                        }
                    )
        self._merge_shared_credential_names()
        for s in self.credential_names:
            if s.get("provider") and s["provider"] in self.connected:
                continue
            if s.get("provider"):
                self.after.append(
                    {
                        "tool": "magic_link_request_secret",
                        "args": {"provider": s["provider"]},
                        "why": f"{s['name']}, only if you want {s['provider']} models here",
                    }
                )
            elif not any(
                a["args"].get("name") == s["name"] and a["args"].get("agent") == s.get("agent")
                for a in self.after
            ):
                self.after.append(
                    {
                        "tool": "magic_link_request_secret",
                        "args": {
                            "name": s["name"],
                            "agent": s.get("agent", ""),
                            "reason": s["why"][:150],
                        },
                        "why": s["why"],
                    }
                )
        for skipped in tree.skipped:
            self.not_imported.append(f"{skipped['path']}: {skipped['reason']}")
        plan = {
            "generator": GENERATOR,
            "version": PLAN_VERSION,
            "created": self.now.isoformat(),
            "source": {"kind": kind, "path": str(export.resolve()), "container": tree.kind},
            "staging": str(Path(self.args.out_dir).resolve()),
            "agents": [
                {
                    k: v
                    for k, v in a.items()
                    if k not in ("stage_count", "stage_bytes", "files", "stage_dir")
                }
                | {"files": len(a["files"]), "staged": a["stage_dir"]}
                for a in self.agents
            ],
            "steps": self.steps(),
            "after": self.after,
            "finish": self.closing(export),
            "credentials_to_enter": self.credential_names,
            "not_imported": _dedupe(self.not_imported),
            "warnings": _dedupe(self.warnings),
            "redactions": self.redactions,
        }
        return plan

    def closing(self, export: Path) -> dict[str, Any]:
        """How the import ends: one check per agent, one last message, cleanup on a yes.

        The skill says the same in prose. It is repeated here because the model
        applying the plan has this file in front of it, while the skill was read
        turns earlier. Each check names its file exactly: paths are relative to
        the agent's workspace, so `MEMORY.md`, never `workspace/MEMORY.md`.
        """
        checks = []
        for agent in self.agents:
            files = agent["files"]
            notes = sorted(f for f in files if f.startswith("memories/"))
            read = next(
                (
                    f
                    for f in ("MEMORY.md", *notes[-1:], "USER.md", "SOUL.md", "IDENTITY.md")
                    if f in files
                ),
                "",
            )
            check: dict[str, Any] = {"agent": agent["name"]}
            if read:
                check["read"] = {
                    "tool": "olano_read_agent_file",
                    "args": {"agent": agent["name"], "path": read},
                }
                check["then"] = "olano_test_agent, asking something only that file answers"
            else:
                check["then"] = "olano_test_agent, asking who it is and what it does"
            checks.append(check)
        command = shlex.join(
            [
                "python3",
                str(Path(__file__).resolve()),
                "cleanup",
                str(Path(self.args.out_dir).resolve()),
                "--export",
                str(export.resolve()),
            ]
        )
        return {
            "check": checks,
            "last_message": (
                "One message ends the import: what was done, the links from `after`, "
                "what each check answered, and the question whether to delete the staging "
                "folder and the uploaded export, which may hold personal notes."
            ),
            "cleanup_once_they_say_yes": command,
        }


def _count(n: int, noun: str) -> str:
    return f"{n} {noun}" if n == 1 else f"{n} {noun}s"


def _norm_keep(text: str) -> bytes:
    """A file's text as Olano should keep it: OpenClaw's frontmatter removed."""
    return (_norm(text) + "\n").encode("utf-8")


def _strip_stock_sections(text: str) -> str:
    body = _norm(text)
    parts = re.split(r"(?m)^(?=## )", body)
    kept = [p.strip() for p in parts if p.strip() and _sha(_norm(p)) not in STOCK_AGENTS_SECTIONS]
    if kept and kept[0].startswith("# AGENTS.md") and len(kept[0].split("\n")) <= 3:
        kept = kept[1:]
    return "\n\n".join(kept).strip()


def _system_prompt(agent: dict[str, Any], source: str) -> str:
    lines = [
        f"You were moved here from {source}, where you ran as '{agent['source_id']}'. "
        "Carry on the way your files describe."
    ]
    persona = " ".join(agent["persona"])
    persona_files = [f for f in ("SOUL.md", "IDENTITY.md") if f in persona]
    if persona_files:
        lines.append(f"Your persona is in {' and '.join(persona_files)}.")
    if "USER.md" in persona:
        lines.append("What you know about the people you work with is in USER.md.")
    if agent["memory"]["memory_md"]:
        lines.append("Long-term notes are in MEMORY.md.")
    if agent["memory"]["recent"]:
        lines.append("Daily notes from the last two weeks are in memories/.")
    tag = "imported-openclaw" if source == "OpenClaw" else "imported-hermes"
    if agent["memory"]["older"] or agent.get("kept_for_reference"):
        lines.append(
            f"Older notes and reference files are under knowledgebase/{tag}/, which search covers."
        )
    return " ".join(lines)


def _hermes_dir_hash(tree: Tree, skill_dir: str) -> str:
    """Hermes Agent's tools/skills_sync.dir_hash, over the export (MD5 of paths + bytes)."""
    cache = {"__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"}
    files = tree.walk(skill_dir)
    hasher = hashlib.md5(usedforsecurity=False)
    for rel in sorted(files, key=lambda r: Path(r[len(skill_dir) + 1 :])):
        sub = rel[len(skill_dir) + 1 :]
        parts = sub.split("/")
        if set(parts[:-1]) & cache:
            continue
        if sub.endswith((".pyc", ".pyo")) and f"{rel.rsplit('.', 1)[0]}.py" in tree.files:
            continue
        hasher.update(sub.encode("utf-8"))
        hasher.update(tree.read_bytes(rel))
    return hasher.hexdigest()


def _pairs(values: list[str] | None) -> Iterator[tuple[str, str]]:
    for value in values or []:
        key, sep, val = value.partition("=")
        if not sep or not key.strip() or not val.strip():
            raise ImportProblem(f"'{value}' should look like SOURCE=VALUE.")
        yield key.strip(), val.strip()


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _dedupe(items: list[str]) -> list[str]:
    return list(dict.fromkeys(items))


# =============================================================== locating


def locate(tree: Tree, forced: str = "auto") -> dict[str, Any]:
    """Find what the export is and where its home folder sits inside it."""
    candidates: list[tuple[int, str, dict[str, Any]]] = []
    found: dict[str, Any]
    for rel in sorted(tree.files):
        if _base(rel) != "manifest.json" or rel.count("/") > 1:
            continue
        root = _parent(rel)
        if not tree.is_dir(_join(root, "payload")):
            continue
        try:
            manifest = json.loads(tree.read_text(rel))
        except ValueError:
            continue
        paths = manifest.get("paths") if isinstance(manifest, dict) else None
        if not isinstance(paths, dict) or not paths.get("stateDir"):
            continue
        state_dir = str(paths["stateDir"])
        home_abs = str(Path(state_dir).parent)

        def to_rel(abs_path: str, root: str = root, home_abs: str = home_abs) -> str | None:
            text = abs_path.strip()
            if text.startswith("~"):
                text = home_abs + text[1:]
            if re.match(r"^[A-Za-z]:[\\/]", text):
                drive, rest = text[0].upper(), text[3:].replace("\\", "/")
                return _clean(_join(root, "payload/windows", drive, rest))
            if not text.startswith("/"):
                return None
            return _clean(_join(root, "payload/posix", text.lstrip("/")))

        home = to_rel(state_dir)
        if home and tree.is_dir(home):
            config_rel = (
                to_rel(str(paths.get("configPath") or "")) if paths.get("configPath") else None
            )
            workspaces = [to_rel(str(w)) for w in paths.get("workspaceDirs") or []]
            found = {
                "kind": "openclaw",
                "home": home,
                "config": config_rel if config_rel and tree.is_file(config_rel) else None,
                "workspace_dirs": [w for w in workspaces if w and tree.is_dir(w)],
            }
            found["resolve"] = lambda value, to_rel=to_rel, home=home: _resolve_backup(
                tree, value, to_rel, home
            )
            candidates.append((0, "openclaw", found))
    for rel in sorted(tree.files):
        if _base(rel) in ("openclaw.json", "clawdbot.json", "moltbot.json"):
            home = _parent(rel)
            found = {"kind": "openclaw", "home": home, "config": rel, "workspace_dirs": []}
            found["resolve"] = lambda value, home=home: _resolve_home(tree, value, home)
            candidates.append((rel.count("/") + 1, "openclaw", found))
        elif _base(rel) == "config.yaml":
            home = _parent(rel)
            if _base(home) == "profiles" or _base(_parent(home)) == "profiles":
                continue
            if any(
                tree.is_file(_join(home, n)) or tree.is_dir(_join(home, n))
                for n in ("SOUL.md", "memories", "skills", "cron", ".env", "profiles", "auth.json")
            ):
                candidates.append((rel.count("/") + 1, "hermes", {"kind": "hermes", "home": home}))
    if not candidates:
        for d in sorted(tree.dirs, key=lambda x: (x.count("/"), x)):
            if tree.is_file(_join(d, "AGENTS.md")) and (
                tree.is_file(_join(d, "SOUL.md"))
                or tree.is_dir(_join(d, "memory"))
                or tree.is_file(_join(d, "IDENTITY.md"))
            ):
                found = {
                    "kind": "openclaw",
                    "home": d,
                    "config": None,
                    "bare": True,
                    "resolve": lambda value: None,
                    "workspace_dirs": [],
                }
                candidates.append((50, "openclaw", found))
                break
    if forced != "auto":
        candidates = [c for c in candidates if c[1] == forced]
    if not candidates:
        raise ImportProblem(
            "This does not look like an OpenClaw or Hermes Agent export. Expected an "
            "openclaw.json (OpenClaw) or a config.yaml next to SOUL.md or memories/ (Hermes)."
        )
    candidates.sort(key=lambda c: c[0])
    best = candidates[0]
    rivals = [c for c in candidates if c[1] != best[1] and c[0] == best[0]]
    if rivals:
        raise ImportProblem(
            "The export holds both an OpenClaw and a Hermes Agent home at the same level; "
            "run the plan again with --format openclaw or --format hermes."
        )
    return best[2]


def _resolve_home(tree: Tree, value: str, home: str) -> str | None:
    text = value.strip().replace("\\", "/")
    for marker in ("/.openclaw/", "/.clawdbot/", "/.moltbot/"):
        if marker in text:
            rest = text.split(marker, 1)[1]
            return _clean(_join(home, rest))
    for marker in ("~/.openclaw", "~/.clawdbot", "~/.moltbot"):
        if text == marker:
            return home
    if text.startswith(("~", "/")) or re.match(r"^[A-Za-z]:/", text):
        guess = _clean(_join(home, _base(text.rstrip("/"))))
        return guess if guess and tree.is_dir(guess) else None
    return _clean(_join(home, text))


def _resolve_backup(
    tree: Tree, value: str, to_rel: Callable[[str], str | None], home: str
) -> str | None:
    rel = to_rel(value)
    if rel and tree.is_dir(rel):
        return rel
    return _resolve_home(tree, value, home)


# =============================================================== plan.md


def render_markdown(plan: dict[str, Any], export_name: str) -> str:
    source = "OpenClaw" if plan["source"]["kind"] == "openclaw" else "Hermes Agent"
    agents = plan["agents"]
    out = [
        f"# Import plan: {source} export '{export_name}'",
        "",
        f"Found {len(agents)} agent{'s' if len(agents) != 1 else ''}. Nothing has been "
        "written yet.",
    ]
    for a in agents:
        out += ["", f"## {a['name']} (from {source} '{a['source_id']}')", ""]
        model = a["model"] or "the cheapest connected model"
        out.append(f"- Model: {model} ({a['model_note']})")
        if a["persona"]:
            out.append("- Persona: " + ", ".join(a["persona"]))
        mem = a["memory"]
        bits = []
        if mem["memory_md"]:
            bits.append(
                f"MEMORY.md ({_count(mem['entries'], 'note')})"
                if mem.get("entries")
                else "MEMORY.md"
            )
        if mem["recent"]:
            bits.append(
                f"{_count(mem['recent'], 'daily note')} from the last two weeks in memories/"
            )
        if mem["older"]:
            bits.append(f"{_count(mem['older'], 'older note')} in knowledgebase/ (searchable)")
        if bits:
            out.append("- Memory: " + ", ".join(bits))
        if a.get("other_files"):
            out.append(f"- Other workspace files: {a['other_files']}")
        if a.get("kept_for_reference"):
            out.append(
                "- Kept for reference in knowledgebase/: " + ", ".join(a["kept_for_reference"])
            )
        if a["skills"]:
            names = ", ".join(s["name"] for s in a["skills"])
            out.append(
                f"- Skills ({len(a['skills'])}): {names} (each goes through the skill check)"
            )
        for job in a["schedules"]:
            when = job.get("schedule") or f"once at {job.get('run_at')}"
            state = ", paused" if job.get("paused") else ""
            line = f"- Scheduled: '{job['name']}' {when} ({job['timezone']}{state})"
            if job.get("notes"):
                line += ". Note: " + "; ".join(job["notes"])
            out.append(line)
        for server in a["mcp"]:
            need = f", needs {', '.join(server['needs'])}" if server["needs"] else ""
            out.append(f"- MCP server: {server['name']} ({server['args']['transport']}{need})")
        for ch in a["channel_notes"]:
            allow = f", allowed: {', '.join(ch['allow'])}" if ch["allow"] else ""
            how = {
                "token": "needs its bot token through a secure link",
                "link": "pair it again with a QR code link",
                "dashboard": "connect it again on the agent's Connectors tab",
            }[ch["how"]]
            needs = ""
            if ch["how"] == "dashboard" and ch.get("secret_key_names"):
                needs = f", it used {', '.join(ch['secret_key_names'])}"
            out.append(f"- Channel: {ch['source']} ({how}{allow}{needs})")
    if plan["credentials_to_enter"]:
        out += ["", "## Secrets to enter again (never copied)", ""]
        for s in plan["credentials_to_enter"]:
            who = f" for {s['agent']}" if s.get("agent") else ""
            out.append(f"- {s['name']}{who}: {s['why']}")
    if plan["not_imported"]:
        out += ["", "## Not imported", ""]
        out += [f"- {item}" for item in plan["not_imported"][:40]]
        if len(plan["not_imported"]) > 40:
            out.append(f"- and {len(plan['not_imported']) - 40} more (see plan.json)")
    if plan["redactions"]:
        out += ["", "## Removed from copied text", ""]
        for r in plan["redactions"]:
            out.append(f"- {r['agent']}: {r['file']} ({', '.join(r['kinds'])})")
    if plan["warnings"]:
        out += ["", "## Warnings", ""]
        out += [f"- {w}" for w in plan["warnings"]]
    who = agents[0]["name"] if len(agents) == 1 else "each new agent"
    out += [
        "",
        f"Afterwards I ask {who} something only its own notes answer, to check the move, "
        "and then ask whether to delete the import's working folder and the uploaded "
        "export, which may hold personal notes.",
        "",
        f"Applying this takes {len(plan['steps'])} steps. Nothing has been written yet. "
        "Reply yes to apply, or tell me what to change.",
    ]
    return "\n".join(out) + "\n"


# =============================================================== commands


def _prepare_out(out: Path, export: Path) -> None:
    if export.is_dir():
        ex = export.resolve()
        res = out.resolve()
        if res == ex or ex in res.parents:
            raise ImportProblem("Put the staging folder outside the export folder.")
    if out.exists():
        if not out.is_dir():
            raise ImportProblem(f"'{out}' exists and is not a folder.")
        entries = list(out.iterdir())
        if entries:
            marker = out / "plan.json"
            try:
                ours = json.loads(marker.read_text("utf-8")).get("generator") == GENERATOR
            except (OSError, ValueError, AttributeError):
                ours = False
            if not ours:
                raise ImportProblem(f"'{out}' is not empty; choose another --out folder.")
            for entry in entries:
                if entry.is_dir() and not entry.is_symlink():
                    shutil.rmtree(entry)
                else:
                    entry.unlink()
    out.mkdir(parents=True, exist_ok=True)


def cmd_plan(args: argparse.Namespace) -> int:
    export = Path(args.export).expanduser()
    stem = re.sub(r"(\.tar)?\.(zip|tgz|gz|tar)$", "", export.name) or "export"
    out = Path(args.out).expanduser() if args.out else Path("imports") / slugify(stem, "export")
    out = out if out.is_absolute() else Path.cwd() / out
    args.out_dir = str(out)
    tree = open_tree(export)
    try:
        found = locate(tree, args.format)
        _prepare_out(out, export)
        planner = Planner(args)
        if found["kind"] == "openclaw":
            planner.plan_openclaw(tree, found)
        else:
            planner.plan_hermes(tree, found)
        if not planner.agents:
            raise ImportProblem("No agent to import was found (check --only).")
        plan = planner.finish(export, found["kind"], tree)
    finally:
        tree.close()
    (out / "plan.json").write_text(json.dumps(plan, indent=2, ensure_ascii=False) + "\n", "utf-8")
    markdown = render_markdown(plan, export.name)
    (out / "plan.md").write_text(markdown, "utf-8")
    if not args.quiet:
        sys.stdout.write(markdown)
        sys.stdout.write(f"\nStaging folder: {out}\nPlan: {out / 'plan.json'}\n")
    return 0


def cmd_cleanup(args: argparse.Namespace) -> int:
    out = Path(args.staging).expanduser().resolve()
    try:
        plan = json.loads((out / "plan.json").read_text("utf-8"))
    except (OSError, ValueError) as exc:
        raise ImportProblem(f"'{out}' does not hold an import plan.") from exc
    if not isinstance(plan, dict) or plan.get("generator") != GENERATOR:
        raise ImportProblem(f"'{out}' was not made by this importer; nothing removed.")
    removed = [str(out)]
    shutil.rmtree(out)
    if args.export:
        export = Path(args.export).expanduser()
        recorded = str(plan.get("source", {}).get("path", ""))
        if str(export.resolve()) != recorded:
            raise ImportProblem("That export is not the one this plan was made from; kept it.")
        if export.is_dir() and not export.is_symlink():
            shutil.rmtree(export)
        elif export.exists():
            export.unlink()
        removed.append(str(export))
    sys.stdout.write("Removed:\n" + "\n".join(f"- {r}" for r in removed) + "\n")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    plan = sub.add_parser("plan", help="read an export and write a plan (writes nothing else)")
    plan.add_argument("export", help="a folder, .zip or .tar.gz in your workspace")
    plan.add_argument("--out", help="staging folder (default: imports/<export name>)")
    plan.add_argument("--connected", help="providers connected here, from olano_list_models")
    plan.add_argument("--default-model", help="model for agents whose own one is not available")
    plan.add_argument("--existing", help="agent names already taken here")
    plan.add_argument("--rename", action="append", help="SOURCE=NAME for a new agent's name")
    plan.add_argument("--model", action="append", help="SOURCE=provider:model to override")
    plan.add_argument("--only", help="import only these source agents or profiles")
    plan.add_argument("--format", choices=("auto", "openclaw", "hermes"), default="auto")
    plan.add_argument("--now", help=argparse.SUPPRESS)
    plan.add_argument("--quiet", action="store_true", help="do not print the plan")
    plan.set_defaults(func=cmd_plan)
    clean = sub.add_parser("cleanup", help="delete a staging folder (and the export, if given)")
    clean.add_argument("staging")
    clean.add_argument("--export", help="also delete this export (must match the plan)")
    clean.set_defaults(func=cmd_cleanup)
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except ImportProblem as exc:
        sys.stderr.write(f"import: {exc}\n")
        return 2


if __name__ == "__main__":
    sys.exit(main())
