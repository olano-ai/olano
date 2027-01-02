"""What the runtime tells phones, and whose phones it tells.

Every function here is a producer hook: called from the place the event happens,
never raises, and returns at once (the dispatcher sends on its own thread). Each
is a no-op unless the runtime server started the dispatcher, so the same code
runs harmlessly in the CLI and the test suite.

Audiences:

* A reply or a mid-turn approval goes to **the person who started the turn**.
* An inbox approval or a Cortex item goes to **everyone who may act on that
  agent**: every admin, plus members granted the agent. That is the same rule
  ``POST /api/hitl/resolve`` and the Pulse routes enforce, so nobody is woken
  up for something they cannot do anything about.
* A bell notification goes to **admins**: it is about the deployment. So does a
  scheduled run, whose conversation only admins can open.
* An issue goes to **the person it was assigned to**.
* What an agent sends with ``notification_send_push`` goes to the person whose
  chat turn it is, or to admins when no one person is behind the turn.

What it looks like: ``title`` is the agent, ``subtitle`` the reason and ``body``
the content, so a phone full of notifications reads as a list of who wants what.
A phone draws the agent's picture from ``data.avatar``, a path on this
deployment it fetches with its own sign-in; the picture itself never travels.
``body`` is a fixed sentence and ``preview`` what was actually written, and
:meth:`PushMessage.shows_text` picks one per phone.

Payload contract (read by the app, ``mobile/src/native/push.ts``):
``data`` always carries ``kind`` and, where relevant, ``agent``,
``thread_id``, ``item_id``, ``issue_id`` and ``task_id``, ``sender`` (the agent's
display name) and ``avatar`` when an agent is the one speaking, plus ``host``
when the box knows its public URL, so a phone signed in to several deployments opens the right one. A kind an older
app does not know opens nothing, so newer events reuse ``reply`` (opens the
conversation) and ``alert`` (opens the Inbox) and add a more exact id. An approval
also carries ``count`` (how many decisions it takes), and is sent with the
``approval`` category, whose Approve / Decline buttons the app registers,
unless one of its actions is high risk.
"""

from __future__ import annotations

import logging
import os
import threading
import time
from typing import Any
from urllib.parse import urlparse

from olano.push.dispatcher import PushMessage, get_push_dispatcher

logger = logging.getLogger(__name__)

PREVIEW_CHARS = 160

#: A task that runs every few minutes announces its results at most this often.
SCHEDULED_THROTTLE_S = 30 * 60
#: Pushes one agent may send with its tool in an hour. A looping agent must not
#: be able to make a phone useless.
AGENT_PUSHES_PER_HOUR = 12

_PRIORITY_RANK = {"low": 0, "normal": 1, "urgent": 2}
_LEVEL_RANK = {"info": 0, "success": 0, "warn": 1, "error": 2}


# ── audiences ────────────────────────────────────────────────────────────────


def _multi_user() -> bool:
    from olano.runtime import auth as auth_layer

    return auth_layer.multi_user_enabled()


def agent_audience(agent: str) -> set[str]:
    """User ids that may act on ``agent``: active admins plus granted members."""
    if not _multi_user():
        return {"owner"}
    from olano.users.store import get_user_store

    store = get_user_store()
    active = {u.id: u for u in store.db.list_users() if u.is_active}
    ids = {uid for uid, u in active.items() if u.is_admin}
    for row in store.db.list_users_for_agent(agent):
        if row.get("user_id") in active:
            ids.add(row["user_id"])
    return ids


def admin_audience() -> set[str]:
    if not _multi_user():
        return {"owner"}
    from olano.users.store import get_user_store

    return {u.id for u in get_user_store().db.list_users() if u.is_active and u.is_admin}


def person_audience(username: str) -> set[str]:
    """The active person with this handle (an issue's ``human-<handle>``)."""
    if not _multi_user():
        return {"owner"}
    from olano.users.store import get_user_store

    return {
        u.id for u in get_user_store().db.list_users() if u.is_active and u.username == username
    }


# ── helpers ──────────────────────────────────────────────────────────────────


def _public_host() -> str:
    raw = os.environ.get("LIONCLAW_PUBLIC_URL") or os.environ.get("OLANO_PUBLIC_URL") or ""
    try:
        return urlparse(raw.strip()).hostname or ""
    except ValueError:
        return ""


def _agent_label(agent: str) -> str:
    """The agent's display name when the runtime knows it, else its handle."""
    try:
        from olano.config.loader import load_agent_config

        cfg = load_agent_config(agent)
        label = str(getattr(cfg, "display_name", "") or "").strip()
        return label or agent
    except Exception:
        return agent


def _avatar_path(agent: str) -> str:
    """Where the phone finds the agent's picture, or "" when it has none."""
    try:
        from olano.config.loader import find_agent_config_path
        from olano.runtime.avatar_media import content_stamp

        config_path = find_agent_config_path(agent)
        if config_path is None:
            return ""
        # The same lookup order as the avatar route (routes/avatar.py).
        for ext in ("png", "jpg", "jpeg", "webp"):
            path = config_path.parent / f"avatar.{ext}"
            if path.exists():
                return f"/api/agents/{agent}/avatar?v={content_stamp(path) or ''}"
    except Exception:
        logger.debug("push: no avatar for %s", agent, exc_info=True)
    return ""


def _agent_data(kind: str, agent: str, label: str, **extra: str) -> dict[str, str]:
    """``data`` for a notification an agent is the sender of."""
    return _data(kind, agent=agent, sender=label, avatar=_avatar_path(agent), **extra)


def _preview(text: str) -> str:
    flat = " ".join((text or "").split())
    if len(flat) <= PREVIEW_CHARS:
        return flat
    return flat[: PREVIEW_CHARS - 1].rstrip() + "…"


def _settings() -> Any:
    from olano.config.system_settings import load_push_settings

    return load_push_settings()


def _data(kind: str, **extra: str) -> dict[str, str]:
    out = {"kind": kind}
    host = _public_host()
    if host:
        out["host"] = host
    out.update({k: v for k, v in extra.items() if v})
    return out


def _submit(message: PushMessage) -> bool:
    dispatcher = get_push_dispatcher(start=False)
    if dispatcher is None or not message.devices:
        return False
    return dispatcher.submit(message)


def _devices(user_ids: set[str], kind: str) -> list[Any]:
    from olano.push.store import get_device_store

    if not user_ids:
        return []
    return get_device_store().for_users(user_ids, kind)


def _active() -> bool:
    return get_push_dispatcher(start=False) is not None


# ── producers ────────────────────────────────────────────────────────────────


def reply_ready(
    *, user_id: str, agent: str, thread_id: str, text: str = "", failed: bool = False
) -> bool:
    """A dashboard turn finished while nobody was watching it."""
    if not _active():
        return False
    try:
        devices = _devices({user_id}, "replies")
        if not devices:
            return False
        settings = _settings()
        label = _agent_label(agent)
        if failed:
            body = "Ran into a problem with your request. Tap to see what happened."
        else:
            body = "Replied to your message."
        return _submit(
            PushMessage(
                devices=devices,
                title=label,
                body=body,
                preview="" if failed else _preview(text),
                previews=settings.previews,
                data=_agent_data("reply", agent, label, thread_id=thread_id),
                collapse_key=f"reply:{agent}:{thread_id}"[:64],
                thread_id=f"{agent}:{thread_id}"[:64],
                channel="replies",
                # A Reply field on the notification: answering it continues
                # this conversation without opening the app. A failed turn
                # wants a look first, so it gets none.
                category="" if failed else "reply",
            )
        )
    except Exception:
        logger.debug("push: reply_ready failed", exc_info=True)
        return False


def _approval_category(risks: list[str]) -> str:
    """Approve / Decline buttons on the notification, unless something is high risk.

    A high-risk action (a payment, a send, a browser purchase) opens the app
    instead, where the person sees what exactly will run before deciding.
    """
    return "" if any(r.strip().lower() == "high" for r in risks) else "approval"


def chat_approval_needed(
    *, user_id: str, agent: str, thread_id: str, actions: list[dict[str, Any]]
) -> bool:
    """A turn the person started is paused on their approval."""
    if not _active():
        return False
    try:
        devices = _devices({user_id}, "approvals")
        if not devices:
            return False
        names = [str(a.get("name") or "an action") for a in actions or []]
        body = f"Wants to run {names[0] if names else 'an action'}"
        if len(names) > 1:
            body += f" and {len(names) - 1} more"
        body += ". Approve or reject it in the app."
        label = _agent_label(agent)
        return _submit(
            PushMessage(
                devices=devices,
                title=label,
                subtitle="Needs your approval",
                body=body,
                # `count` is how many decisions /api/chat/approval expects.
                data=_agent_data(
                    "approval", agent, label, thread_id=thread_id, count=str(len(names) or 1)
                ),
                collapse_key=f"approval:{agent}:{thread_id}"[:64],
                thread_id=f"{agent}:{thread_id}"[:64],
                channel="approvals",
                category=_approval_category([str(a.get("risk") or "") for a in actions or []]),
            )
        )
    except Exception:
        logger.debug("push: chat_approval_needed failed", exc_info=True)
        return False


def inbox_approval_needed(*, request_id: str, agent: str, action: str, risk: str = "") -> bool:
    """A background or delegated turn is paused in the Approvals inbox."""
    if not _active():
        return False
    try:
        devices = _devices(agent_audience(agent), "approvals")
        if not devices:
            return False
        body = f"Wants to run {action or 'an action'}"
        if risk:
            body += f" ({risk} risk)"
        body += ". It waits in Approvals until someone decides."
        label = _agent_label(agent)
        return _submit(
            PushMessage(
                devices=devices,
                title=label,
                subtitle="Needs approval",
                body=body,
                data=_agent_data("inbox_approval", agent, label, item_id=request_id),
                collapse_key=f"inbox:{request_id}"[:64],
                channel="approvals",
                category=_approval_category([risk]),
            )
        )
    except Exception:
        logger.debug("push: inbox_approval_needed failed", exc_info=True)
        return False


def approval_requested(*, request_id: str, agent: str, title: str = "") -> bool:
    """An agent asked a person for a yes or no (``ask_user``).

    The question is the agent's own text, so only a phone that shows message
    text gets it; without it nobody can tell what they would be approving, and
    the Approve / Decline buttons are left off.
    """
    if not _active():
        return False
    try:
        devices = _devices(agent_audience(agent), "approvals")
        if not devices:
            return False
        label = _agent_label(agent)
        return _submit(
            PushMessage(
                devices=devices,
                title=label,
                subtitle="Asks for your approval",
                body="A question waits for your yes or no in Approvals.",
                preview=_preview(title),
                previews=_settings().previews,
                data=_agent_data("inbox_approval", agent, label, item_id=request_id),
                collapse_key=f"inbox:{request_id}"[:64],
                channel="approvals",
                category="approval",
                category_needs_text=True,
            )
        )
    except Exception:
        logger.debug("push: approval_requested failed", exc_info=True)
        return False


def browser_check_needed(*, agent: str, site: str) -> bool:
    """The agent's browser is waiting for a person to pass a site's
    "verify you are human" check. Goes to everyone who can open the agent's
    chat, where the live browser is; names the site, never the page."""
    if not _active():
        return False
    try:
        devices = _devices(agent_audience(agent), "approvals")
        if not devices:
            return False
        label = _agent_label(agent)
        return _submit(
            PushMessage(
                devices=devices,
                title=label,
                subtitle="Needs you in its browser",
                body=f"{site or 'A site'} wants a person to confirm they are human. "
                "Open the chat and tick the box.",
                data=_agent_data("browser_check", agent, label),
                collapse_key=f"browser_check:{agent}"[:64],
                channel="approvals",
            )
        )
    except Exception:
        logger.debug("push: browser_check_needed failed", exc_info=True)
        return False


def pulse_item_added(*, agent: str, item: Any) -> bool:
    """Cortex produced a card. Pushed by lane and priority (see PushSettings)."""
    if not _active():
        return False
    try:
        lane = str(getattr(getattr(item, "lane_type", None), "value", "") or "")
        settings = _settings()
        if lane == "approval":
            subtitle = "Wants to make a change"
            fixed = "Cortex has a proposal waiting for your approval."
        elif lane == "pulse":
            level = str(getattr(getattr(item, "priority_level", None), "value", "normal"))
            if _PRIORITY_RANK.get(level, 1) < _PRIORITY_RANK.get(settings.cortex_min_priority, 2):
                return False
            subtitle = "New finding"
            fixed = "Cortex found something for you to look at."
        else:
            # The ops lane (self-checks) reaches admins as bell alerts already.
            return False
        devices = _devices(agent_audience(agent), "cortex")
        if not devices:
            return False
        item_title = str(getattr(item, "title", "") or "").strip()
        item_id = str(getattr(item, "id", "") or "")
        label = _agent_label(agent)
        return _submit(
            PushMessage(
                devices=devices,
                title=label,
                subtitle=subtitle,
                body=fixed,
                preview=_preview(item_title),
                previews=settings.previews,
                data=_agent_data("pulse", agent, label, item_id=item_id, lane=lane),
                collapse_key=f"pulse:{agent}:{item_id}"[:64],
                thread_id=f"cortex:{agent}"[:64],
                channel="cortex",
                priority="high" if lane == "approval" else "normal",
            )
        )
    except Exception:
        logger.debug("push: pulse_item_added failed", exc_info=True)
        return False


def operator_alert(*, notification: Any) -> bool:
    """A new bell notification at or above ``push.alert_min_level``."""
    if not _active():
        return False
    try:
        settings = _settings()
        level = str(getattr(notification, "level", "info") or "info")
        if _LEVEL_RANK.get(level, 0) < _LEVEL_RANK.get(settings.alert_min_level, 1):
            return False
        # A run that failed or was skipped is news about a scheduled task, so it
        # follows that switch; everything else is the deployment's own trouble.
        scheduled = str(getattr(notification, "kind", "") or "") == "scheduled_run"
        devices = _devices(admin_audience(), "scheduled" if scheduled else "alerts")
        if not devices:
            return False
        title = str(getattr(notification, "title", "") or "Something needs attention")
        body_text = str(getattr(notification, "body", "") or "")
        key = str(getattr(notification, "dedupe_key", "") or getattr(notification, "id", ""))
        agent = str(getattr(notification, "agent", "") or "")
        return _submit(
            PushMessage(
                devices=devices,
                title=title,
                body="Open the app to see what needs attention.",
                preview=_preview(body_text),
                previews=settings.previews,
                data=_data(
                    "alert",
                    agent=agent,
                    item_id=str(getattr(notification, "id", "")),
                    task_id=key.partition(":")[2] if scheduled else "",
                ),
                collapse_key=f"alert:{key}"[:64],
                channel="alerts",
                priority="normal" if level == "warn" else "high",
                # A condition that keeps re-raising itself must not page a phone
                # every time: once per key per six hours is plenty.
                throttle_key=f"alert:{key}",
                throttle_seconds=6 * 3600,
            )
        )
    except Exception:
        logger.debug("push: operator_alert failed", exc_info=True)
        return False


def scheduled_run_finished(
    *, agent: str, task_id: str, name: str, thread_id: str, text: str, manual: bool = False
) -> bool:
    """A scheduled task ran to the end. Failures arrive as :func:`operator_alert`.

    Silent when the run wrote nothing, or already told the phone itself with
    ``notification_send_push``: one run is one notification.
    """
    if not _active():
        return False
    try:
        if not text.strip() or _take_announced(thread_id):
            return False
        devices = _devices(admin_audience(), "scheduled")
        if not devices:
            return False
        label = _agent_label(agent)
        return _submit(
            PushMessage(
                devices=devices,
                title=label,
                subtitle="Scheduled task finished",
                body="Tap to read the result.",
                preview=_preview(f"{name}: {text}" if name else text),
                previews=_settings().previews,
                data=_agent_data("reply", agent, label, thread_id=thread_id, task_id=task_id),
                collapse_key=f"scheduled:{task_id}"[:64],
                thread_id=f"scheduled:{task_id}"[:64],
                channel="replies",
                priority="normal",
                # "Run now" was pressed by someone who wants to hear about it.
                throttle_key="" if manual else f"scheduled:{task_id}",
                throttle_seconds=SCHEDULED_THROTTLE_S,
            )
        )
    except Exception:
        logger.debug("push: scheduled_run_finished failed", exc_info=True)
        return False


def issue_assigned(*, issue: dict[str, Any], assignee: str, actor: str) -> bool:
    """An issue landed on a person's list. ``assignee`` / ``actor`` are principals."""
    if not _active():
        return False
    try:
        from olano.issues.principals import bare_name, kind

        devices = _devices(person_audience(bare_name(assignee)), "issues")
        if not devices:
            return False
        number = str(issue.get("id") or "")
        by_agent = kind(actor) == "agent"
        who = bare_name(actor)
        label = _agent_label(who) if by_agent else who
        extra = {"issue_id": number}
        return _submit(
            PushMessage(
                devices=devices,
                title=label or "Olano",
                subtitle=f"Assigned you issue #{number}",
                body="Tap to read it.",
                preview=_preview(str(issue.get("title") or "")),
                previews=_settings().previews,
                data=(
                    _agent_data("alert", who, label, **extra)
                    if by_agent
                    else _data("alert", **extra)
                ),
                collapse_key=f"issue:{number}"[:64],
                thread_id="issues",
                channel="alerts",
            )
        )
    except Exception:
        logger.debug("push: issue_assigned failed", exc_info=True)
        return False


# ── an agent writing to the phone on purpose ─────────────────────────────────

_SENT_LOCK = threading.Lock()
#: agent -> when it sent, within the last hour.
_SENT: dict[str, list[float]] = {}
#: thread -> when the agent pushed from it (read by scheduled_run_finished).
_ANNOUNCED: dict[str, float] = {}


def _take_announced(thread_id: str) -> bool:
    with _SENT_LOCK:
        return _ANNOUNCED.pop(thread_id, None) is not None


def _agent_push_audience() -> set[str]:
    """Who an agent's own push reaches in this turn.

    Nobody when a stranger is behind it (a customer on a messenger, a caller
    over MCP or A2A): they must not be able to talk an agent into writing to
    the administrators' phones.
    """
    from olano.security.request_context import PUSH_USER_KEY, get_request_context

    ctx = get_request_context()
    user_id = str((ctx.metadata or {}).get(PUSH_USER_KEY) or "")
    if user_id:
        return {user_id}
    return admin_audience() if ctx.is_owner else set()


def phones_in_reach() -> tuple[str | None, list[Any]]:
    """``(why push is off here or None, phones of the people this turn is for)``."""
    from olano.push.store import get_device_store

    if not _active():
        if not _settings().enabled:
            return "disabled", []
        return "unavailable", []
    people = _agent_push_audience()
    return None, [d for d in get_device_store().all() if d.user_id in people]


def agent_message(*, agent: str, message: str, subject: str = "") -> tuple[int, str | None]:
    """Send what an agent wrote to the phones of the people this turn is for.

    Returns ``(phones, problem)``. ``problem`` is ``disabled``, ``unavailable``,
    ``no_phone``, ``muted``, ``rate_limited`` or ``failed`` with 0 phones, and
    ``text_hidden`` when it went out but no phone shows what it says.
    """
    from olano.security.request_context import get_request_context

    try:
        problem, phones = phones_in_reach()
        if problem:
            return 0, problem
        if not phones:
            return 0, "no_phone"
        devices = [d for d in phones if "messages" in d.events]
        if not devices:
            return 0, "muted"
        now = time.monotonic()
        with _SENT_LOCK:
            recent = [t for t in _SENT.get(agent, []) if now - t < 3600]
            if len(recent) >= AGENT_PUSHES_PER_HOUR:
                _SENT[agent] = recent
                return 0, "rate_limited"
            _SENT[agent] = [*recent, now]
        ctx = get_request_context()
        # Only these turns have a conversation the app can open by this id.
        thread_id = ctx.session_id if ctx.source in ("api", "scheduled") else ""
        label = _agent_label(agent)
        push = PushMessage(
            devices=devices,
            title=label,
            subtitle="Sent you an update",
            body="Tap to read it." if thread_id else "Open Olano to follow up.",
            preview=_preview(f"{subject}: {message}" if subject else message),
            previews=_settings().previews,
            # "browser_check" is the kind that opens the agent's conversations,
            # in every version of the app.
            data=_agent_data(
                "reply" if thread_id else "browser_check", agent, label, thread_id=thread_id
            ),
            thread_id=f"{agent}:{thread_id}"[:64],
            channel="replies",
        )
        if not _submit(push):
            return 0, "failed"
        if thread_id and ctx.source == "scheduled":
            with _SENT_LOCK:
                for stale in [k for k, t in _ANNOUNCED.items() if now - t > 86400]:
                    del _ANNOUNCED[stale]
                _ANNOUNCED[thread_id] = now
        hidden = not any(push.shows_text(d) for d in devices)
        return len(devices), "text_hidden" if hidden else None
    except Exception:
        logger.debug("push: agent_message failed", exc_info=True)
        return 0, "failed"


def test_message(*, user_id: str) -> PushMessage:
    """The "Send a test notification" message for one person's phones."""
    from olano.push.store import get_device_store

    return PushMessage(
        devices=get_device_store().for_user(user_id),
        title="Olano",
        body="Notifications are working on this phone.",
        data=_data("test"),
        channel="alerts",
    )
