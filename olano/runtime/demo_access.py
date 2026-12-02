"""Passwordless sign-in for the Olano-run demo deployment.

The mobile app's "Try the demo" entry (``mobile/src/appConfig.ts``) connects
to one deployment Olano runs for App Review and for prospects, and signs the
visitor in there without a password: ``POST /api/auth/demo``. It exists so no
password ships in the app or in its public remote config; the procedure around
it (provisioning, hardening, the review notes, switching it off) is
``mobile/store/DEMO.md``.

It is off everywhere unless the deployment names a demo account, in one of
two places only Olano or the box's operator controls:

- the environment: ``OLANO_DEMO_ACCOUNT=<email>`` (``LIONCLAW_DEMO_ACCOUNT`` is
  the same variable, ``env_aliases``);
- the signed settings the control plane delivers to a managed box:
  ``extensions.demo_account`` (``DEMO_ACCOUNT_EXTENSION``), set per deployment
  in the cloud's settings overrides. A managed box's environment is baked at
  provisioning and nothing Olano runs can change it afterwards, so this is how
  the Olano-run demo box gets switched on; a customer cannot forge it, because
  the settings are signed.

The environment wins when both name one. Unset, the route answers
``404 demo_disabled``, exactly as a runtime without it would, so a customer box
can never hand out a session by accident.

**Each visitor gets an account of their own** by default: the named account is
a *template*, and every sign-in creates a fresh member (``visitor-<hex>@`` +
``VISITOR_DOMAIN``, an unusable random password) holding the template's agent
grants, as members. Conversations are namespaced per account, so one visitor
never reads another's chats, which is what a shared demo with anonymous users
needs (App Review Guideline 1.2 on user-generated content): a visitor's threads
carry its ``u:<id>:`` prefix and every thread surface shows it only those
(``scopes_threads``, read by ``auth.thread_visibility_prefix``). The agents
themselves (their workspace, memory, Cortex) are still shared, which DEMO.md's
hardening covers. ``OLANO_DEMO_SHARED=1`` signs everyone in as the template
account itself instead.

Even when it is set, the route refuses (and logs why) unless:

* multi-user mode is on (a single-user box has no accounts to sign in to, and
  every visitor would be its owner);
* the template account exists and is active;
* the template account is **not an administrator**. This is checked on every
  call, never assumed: promoting it in the dashboard switches the route off
  instead of handing out admin sessions.

Each call mints a session of ``DEMO_SESSION_DAYS``; calls are capped
process-wide at ``DEMO_SIGNINS_PER_MINUTE`` and the box at
``MAX_VISITOR_ACCOUNTS`` visitor accounts, so a script cannot fill the users
or sessions tables.

**A visitor's account and conversations last a day.** ``asweep_visitors``
(hourly, from ``server._demo_visitor_sweep_loop``, only on a demo box) deletes
every visitor account older than ``VISITOR_TTL_HOURS`` together with the
threads under its prefix: transcripts, their sidecars and their checkpoints.
That is what the app's demo hint promises. What visitors share, the agents'
own memory and workspace, is outside it; ``mobile/store/DEMO.md`` covers that
reset.
"""

from __future__ import annotations

import asyncio
import logging
import os
import secrets
import threading
import time
from collections import deque
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from fastapi import HTTPException, Request, Response

logger = logging.getLogger(__name__)

DEMO_ACCOUNT_ENV = ("OLANO_DEMO_ACCOUNT", "LIONCLAW_DEMO_ACCOUNT")
DEMO_SHARED_ENV = ("OLANO_DEMO_SHARED", "LIONCLAW_DEMO_SHARED")
# The key in the control plane's signed settings (``DeploymentSettings.extensions``).
DEMO_ACCOUNT_EXTENSION = "demo_account"

# What the public demo may spend, set per demo box from the control plane
# (``extensions.<key>``, a number; 0 turns that limit off). The demo is open to
# anyone with an HTTP client, not only the app, so the box bounds it itself:
# credits per visitor account (an account lives a day), credits for all
# visitors together per UTC day (so minting visitors in a loop cannot drain the
# deployment's credits in one sitting), and demo sign-ins per network address
# per UTC day (so it cannot mint them in a loop either). The deployment's
# credit balance stays the hard bound under all three.
DEMO_LIMITS = {
    "visitor_credits": ("demo_visitor_credits", 100.0),
    "daily_credits": ("demo_daily_credits", 1000.0),
    "signins_per_address": ("demo_signins_per_address", 10.0),
}
VISITOR_LIMIT_MESSAGE = (
    "You've reached this demo's limit. To keep going, connect your own Olano deployment, "
    "or start a new demo tomorrow."
)
DAILY_LIMIT_MESSAGE = (
    "The Olano demo has reached today's limit. Please try again tomorrow, or connect your "
    "own Olano deployment."
)
ADDRESS_LIMIT_MESSAGE = "Too many demo sign-ins from this network today. Please try again tomorrow."
# Visitor spend is re-read from the usage ledger at most this often.
SPEND_CACHE_SECONDS = 10.0
DEMO_PATH = "/api/auth/demo"
# A visitor account is deleted after a day, so its session need not outlive it.
DEMO_SESSION_DAYS = 1
VISITOR_TTL_HOURS = 24
DEMO_SIGNINS_PER_MINUTE = 30
MAX_VISITOR_ACCOUNTS = 5000
# A reserved top-level domain (RFC 2606): no visitor address can receive mail.
VISITOR_DOMAIN = "demo.invalid"
VISITOR_NAME = "Demo visitor"


def _env(names: tuple[str, ...]) -> str | None:
    for name in names:
        value = os.environ.get(name, "").strip()
        if value:
            return value
    return None


def _settings_value(key: str) -> Any:
    """A value the control plane delivered in the signed settings' ``extensions``.

    The resolver memoizes for two seconds and never raises; an unreadable
    posture reads as unset.
    """
    try:
        from olano.deployment.resolver import get_effective_settings

        return get_effective_settings().extensions.get(key)
    except Exception:
        return None


def _settings_extension(key: str) -> str | None:
    """A non-empty string from the signed settings, else ``None``.

    Anything else (a missing key, a number) reads as unset, so a malformed
    delivery can only leave the route off.
    """
    value = _settings_value(key)
    return value.strip() if isinstance(value, str) and value.strip() else None


def demo_limit(name: str) -> float:
    """One of ``DEMO_LIMITS``: the control plane's number, else the default.

    ``0`` (or less) means no limit; anything that is not a number reads as the
    default, so a malformed delivery can only keep the demo bounded.
    """
    key, default = DEMO_LIMITS[name]
    value = _settings_value(key)
    if isinstance(value, bool) or not isinstance(value, int | float):
        return default
    return max(0.0, float(value))


def demo_account_email() -> str | None:
    """The demo template account's email, or ``None`` when the route is off.

    The environment first, then the control plane's ``extensions.demo_account``.
    """
    return _env(DEMO_ACCOUNT_ENV) or _settings_extension(DEMO_ACCOUNT_EXTENSION)


def shared_account() -> bool:
    """True when every visitor signs in as the template account itself."""
    return (_env(DEMO_SHARED_ENV) or "").lower() in {"1", "true", "yes", "on"}


def is_visitor_email(email: str) -> bool:
    return email.lower().endswith(f"@{VISITOR_DOMAIN}")


def scopes_threads(user: Any) -> bool:
    """True when this account may see only the conversations it started.

    Every other human granted an agent sees all of that agent's threads
    (``auth.thread_id_visible``), which is right for a team and wrong for a
    demo whose visitors are strangers: one would read another's chats in the
    list, in search and in the live stream. So on a demo box a visitor's
    threads carry its ``u:<id>:`` prefix and it sees nothing else. The
    template account and ``OLANO_DEMO_SHARED=1`` (where everyone *is* the
    template) are not scoped, and an administrator never is.
    """
    if user is None or getattr(user, "is_admin", False):
        return False
    # The address first: it is free, and every thread surface asks this, while
    # the demo account may need the settings resolver.
    if not is_visitor_email(str(getattr(user, "email", "") or "")):
        return False
    return demo_account_email() is not None


class _MinuteLimiter:
    """At most ``limit`` events in any rolling 60 seconds, process-wide."""

    def __init__(self, limit: int) -> None:
        self.limit = limit
        self._events: deque[float] = deque()
        self._lock = threading.Lock()

    def allow(self, now: float | None = None) -> bool:
        moment = time.monotonic() if now is None else now
        with self._lock:
            while self._events and moment - self._events[0] >= 60:
                self._events.popleft()
            if len(self._events) >= self.limit:
                return False
            self._events.append(moment)
            return True

    def reset(self) -> None:
        with self._lock:
            self._events.clear()


_limiter = _MinuteLimiter(DEMO_SIGNINS_PER_MINUTE)


def reset_for_tests() -> None:
    _limiter.reset()
    _address_signins.reset()
    with _spend_lock:
        _spend_cache.clear()


class _DailyCounter:
    """Events per key per UTC day, process-wide. Yesterday's counts are dropped."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._day = ""
        self._counts: dict[str, int] = {}

    def _roll(self, now: datetime) -> None:
        day = now.strftime("%Y-%m-%d")
        if day != self._day:
            self._day, self._counts = day, {}

    def count(self, key: str, now: datetime | None = None) -> int:
        with self._lock:
            self._roll(now or datetime.now(tz=timezone.utc))
            return self._counts.get(key, 0)

    def add(self, key: str, now: datetime | None = None) -> None:
        with self._lock:
            self._roll(now or datetime.now(tz=timezone.utc))
            self._counts[key] = self._counts.get(key, 0) + 1

    def reset(self) -> None:
        with self._lock:
            self._day, self._counts = "", {}


_address_signins = _DailyCounter()
_spend_lock = threading.Lock()
# "spend" -> (monotonic stamp, credits per visitor id, all visitors' credits today)
_spend_cache: dict[str, tuple[float, dict[str, float], float]] = {}


def _visitor_id_of(thread_id: str) -> str | None:
    """The visitor id in a thread id (``u:<id>:...`` bare or after ``<agent>::``)."""
    for part in (thread_id, thread_id.split("::", 1)[1] if "::" in thread_id else ""):
        if part.startswith("u:"):
            user_id = part[2:].split(":", 1)[0]
            if user_id:
                return user_id
    return None


def visitor_spend(now: datetime | None = None) -> tuple[dict[str, float], float]:
    """Credits spent by each visitor, and by all visitors today (UTC).

    Read from the usage ledger, which records every managed call's credits
    with the thread it ran in, and a visitor's threads carry its ``u:<id>:``
    prefix. A visitor account lives a day, so the last 25 hours cover it whole.
    Cached for ``SPEND_CACHE_SECONDS``: every turn a visitor starts asks.
    """
    from olano.analytics.usage_ledger import iter_usage_events

    moment = now or datetime.now(tz=timezone.utc)
    with _spend_lock:
        cached = _spend_cache.get("spend")
        if now is None and cached and time.monotonic() - cached[0] < SPEND_CACHE_SECONDS:
            return cached[1], cached[2]
    since = (moment - timedelta(hours=VISITOR_TTL_HOURS + 1)).isoformat()
    day_start = moment.replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
    by_visitor: dict[str, float] = {}
    today = 0.0
    for event in iter_usage_events(since=since):
        if not event.credits:
            continue
        user_id = _visitor_id_of(event.thread_id)
        if user_id is None:
            continue
        by_visitor[user_id] = by_visitor.get(user_id, 0.0) + event.credits
        if event.ts >= day_start:
            today += event.credits
    with _spend_lock:
        _spend_cache["spend"] = (time.monotonic(), by_visitor, today)
    return by_visitor, today


def visitor_refusal(user: Any, now: datetime | None = None) -> dict[str, str] | None:
    """Why a demo visitor may not start another turn, or ``None``.

    Only demo visitors are ever refused, and only on a demo box: the
    administrator, the template and every account elsewhere pass untouched.
    """
    if user is None or getattr(user, "is_admin", False):
        return None
    if not is_visitor_email(str(getattr(user, "email", "") or "")):
        return None
    if demo_account_email() is None:
        return None
    by_visitor, today = visitor_spend(now)
    daily = demo_limit("daily_credits")
    if daily and today >= daily:
        return {"code": "demo_daily_limit", "message": DAILY_LIMIT_MESSAGE}
    per_visitor = demo_limit("visitor_credits")
    if per_visitor and by_visitor.get(str(getattr(user, "id", "")), 0.0) >= per_visitor:
        return {"code": "demo_visitor_limit", "message": VISITOR_LIMIT_MESSAGE}
    return None


async def aenforce_visitor_limits() -> None:
    """Refuse (429) a demo visitor over its limits; a no-op for everyone else.

    Called where a person starts a turn: ``/api/chat``, ``/api/chat/stream``
    and both group-message routes. ``detail`` carries a ``message`` the app
    and the dashboard show as is.
    """
    from olano.runtime.auth import current_user

    user = current_user()
    if user is None or not is_visitor_email(str(getattr(user, "email", "") or "")):
        return
    refusal = await asyncio.to_thread(visitor_refusal, user)
    if refusal is not None:
        raise HTTPException(status_code=429, detail=refusal)


def _client_address(request: Request) -> str:
    """The caller's address: the first ``X-Forwarded-For`` hop, else the peer.

    The runtime is reachable only through its reverse proxy on a deployed box,
    which sets the header (the runtime rate limiter trusts it the same way).
    """
    forwarded = request.headers.get("x-forwarded-for", "")
    first = forwarded.split(",")[0].strip() if forwarded else ""
    return first or (request.client.host if request.client else "unknown")


def _template_user() -> Any:
    """The demo template account, or an ``HTTPException`` saying why not."""
    from olano.runtime.auth import multi_user_enabled
    from olano.users.store import get_user_store

    email = demo_account_email()
    if email is None:
        raise HTTPException(status_code=404, detail="demo_disabled")
    if not multi_user_enabled():
        logger.warning(
            "demo sign-in refused: %s is set but multi-user mode is off", DEMO_ACCOUNT_ENV[0]
        )
        raise HTTPException(status_code=404, detail="demo_unavailable")
    user = get_user_store().db.get_user_by_email(email)
    if user is None or not user.is_active:
        logger.warning("demo sign-in refused: the demo account does not exist or is disabled")
        raise HTTPException(status_code=404, detail="demo_unavailable")
    if user.is_admin:
        logger.error("demo sign-in refused: the demo account is an administrator; make it a member")
        raise HTTPException(status_code=403, detail="demo_account_is_admin")
    return user


def _new_visitor(template: Any) -> Any:
    """A fresh member account carrying the template's agents, for one visitor."""
    from olano.users.store import get_user_store

    store = get_user_store()
    visitors = sum(1 for u in store.db.list_users() if is_visitor_email(u.email))
    if visitors >= MAX_VISITOR_ACCOUNTS:
        logger.warning("demo sign-in refused: %d visitor accounts, the cap", visitors)
        raise HTTPException(status_code=429, detail="demo_busy", headers={"Retry-After": "3600"})
    visitor = store.create_user(
        email=f"visitor-{secrets.token_hex(6)}@{VISITOR_DOMAIN}",
        # Nobody ever knows it: the account is reached only through this route.
        password=secrets.token_urlsafe(32),
        name=VISITOR_NAME,
        timezone=template.timezone or "UTC",
    )
    for grant in store.db.list_agents_for_user(template.id):
        store.db.grant_access(
            visitor.id, grant["agent_name"], role="member", granted_by=template.id
        )
    return visitor


def _expired_visitors(now: datetime, ttl_hours: float) -> list[Any]:
    from olano.users.store import get_user_store

    cutoff = now - timedelta(hours=ttl_hours)
    expired = []
    for user in get_user_store().db.list_users():
        if not is_visitor_email(user.email) or user.is_admin:
            continue
        try:
            created = datetime.fromisoformat(user.created_at)
        except (TypeError, ValueError):
            continue
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        if created <= cutoff:
            expired.append(user)
    return expired


def _visitor_transcripts(sessions_root: Path, user_id: str) -> list[tuple[str, str, list[Path]]]:
    """``(agent, thread_id, files)`` for every thread under a visitor's prefix."""
    from olano.core.feedback import FEEDBACK_SUFFIX

    prefix = f"u:{user_id}:"
    found: list[tuple[str, str, list[Path]]] = []
    if not sessions_root.is_dir():
        return found
    for agent_dir in sessions_root.iterdir():
        if not agent_dir.is_dir():
            continue
        threads: dict[str, list[Path]] = {}
        for path in agent_dir.glob(f"{prefix}*"):
            name = path.name
            for suffix in (".jsonl.gz", ".jsonl", ".state.json", ".meta.json", FEEDBACK_SUFFIX):
                if name.endswith(suffix):
                    threads.setdefault(name[: -len(suffix)], []).append(path)
                    break
        found.extend((agent_dir.name, tid, files) for tid, files in threads.items())
    return found


async def asweep_visitors(
    *, now: datetime | None = None, ttl_hours: float = VISITOR_TTL_HOURS
) -> dict[str, int] | None:
    """Delete visitor accounts older than ``ttl_hours`` and their conversations.

    ``None`` off a demo box (nothing to do, ever). A thread whose checkpoint
    cannot be purged keeps nothing readable: its transcript is gone and its
    owner's account with it, and the next pass tries the checkpoint again only
    if the account still exists, so the account is deleted last.
    """
    if demo_account_email() is None:
        return None
    from olano.config.home import get_olano_paths
    from olano.core.checkpoints import adelete_thread
    from olano.users.store import get_user_store

    moment = now or datetime.now(tz=timezone.utc)
    expired = await asyncio.to_thread(_expired_visitors, moment, ttl_hours)
    sessions_root = get_olano_paths().sessions_dir
    accounts = threads = 0
    for user in expired:
        for agent, thread_id, files in await asyncio.to_thread(
            _visitor_transcripts, sessions_root, user.id
        ):
            try:
                await adelete_thread(agent, thread_id)
            except Exception:
                logger.warning("demo sweep: checkpoint purge failed for %s", agent, exc_info=True)
                continue
            for path in files:
                path.unlink(missing_ok=True)
            threads += 1
        await asyncio.to_thread(get_user_store().db.delete_user, user.id)
        accounts += 1
    if accounts:
        logger.info("demo sweep: deleted %d visitor accounts and %d threads", accounts, threads)
    return {"accounts": accounts, "threads": threads}


def register_demo_routes(app: Any) -> None:
    """Attach ``POST /api/auth/demo`` (public; see ``auth.PUBLIC_API_PATHS``)."""
    from olano.runtime.auth import issue_session_cookie
    from olano.users.store import get_user_store

    @app.post(DEMO_PATH)
    async def demo_sign_in(request: Request, response: Response) -> dict:
        """Signs the visitor in to the demo deployment as a demo member.

        404 ``demo_disabled`` everywhere but a demo deployment; 404
        ``demo_unavailable`` / 403 ``demo_account_is_admin`` on a misconfigured
        one; 429 ``demo_busy`` over the per-minute or visitor-account cap, and
        ``demo_address_limit`` over the sign-ins one network address may make
        in a day.
        """
        template = await asyncio.to_thread(_template_user)
        address = _client_address(request)
        per_address = demo_limit("signins_per_address")
        if per_address and _address_signins.count(address) >= per_address:
            raise HTTPException(
                status_code=429,
                detail={"code": "demo_address_limit", "message": ADDRESS_LIMIT_MESSAGE},
            )
        if not _limiter.allow():
            raise HTTPException(status_code=429, detail="demo_busy", headers={"Retry-After": "60"})
        user = template if shared_account() else await asyncio.to_thread(_new_visitor, template)
        _address_signins.add(address)
        raw = await asyncio.to_thread(get_user_store().issue_session, user, DEMO_SESSION_DAYS)
        issue_session_cookie(response, raw, max_age=DEMO_SESSION_DAYS * 24 * 60 * 60)
        return {"user": user.public()}
