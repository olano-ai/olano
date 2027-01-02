"""Start an agent's turn when a person answers a request it made.

``ask_user`` ends with the request in the Approvals inbox and the
asking turn over. Once a person answers, this runs one more turn of that agent
in the conversation it asked from, with the answer as the message, so the work
carries on with its context. See ``security/approval_requests.py``.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from olano.security import approval_requests
from olano.security.request_context import ORIGIN_KEY, make_origin, push_request_context

logger = logging.getLogger(__name__)

#: Seconds between looks at the queue when nothing wakes the loop: an answer
#: given while its agent was stopped is picked up once the agent runs again.
POLL_SECONDS = 60


def followup_message(req: dict[str, Any]) -> str:
    """The message that opens the follow-up turn."""
    approved = req["status"] == "approved"
    lines = [
        f"{'Approved' if approved else 'Declined'}: {req['title']}",
        "",
        f"This is a person's answer to approval request {req['id']}, which you made earlier "
        "with ask_user.",
    ]
    if req["details"]:
        lines += ["What you asked:", req["details"], ""]
    if req["note"]:
        lines += [f"Their note: {req['note']}", ""]
    if approved:
        lines.append(
            "Go ahead now and do what you described, and only that: the answer covers nothing "
            "else. If things changed since you asked and it no longer makes sense, stop and "
            "say so instead."
        )
    else:
        lines.append(
            "Do not do it, and do not look for another way to reach the same result. Finish or "
            "tidy up whatever was waiting on this answer."
        )
    if int(req["attempts"] or 0) > 1:
        lines.append(
            "An earlier run of this follow-up was cut off by a restart: check what it already "
            "did before doing anything twice."
        )
    lines.append(
        "Nobody is watching this turn. If the person is on a messaging channel, your reply here "
        "is not sent there; use notification_send_text when they need to hear the outcome."
    )
    return "\n".join(lines)


def _request_context(req: dict[str, Any]) -> dict[str, Any]:
    """The asking turn's authority, minus the person who was present then.

    ``source="scheduled"`` is what every gate that requires a person in the
    conversation already refuses, and the origin keeps the root the request
    came from, so a gated tool is decided exactly as the asking run's would
    have been: an approval is an answer to a question, never a wider grant.
    """
    ctx = req["context"] or {}
    origin = ctx.get("origin") or {}
    return {
        "source": "scheduled",
        "channel": str(ctx.get("channel") or "scheduler"),
        "user_id": str(ctx.get("user_id") or "owner"),
        "session_id": req["thread_id"],
        "authenticated": True,
        "is_owner": bool(ctx.get("is_owner", False)),
        "is_admin": False,
        "is_group": bool(ctx.get("is_group", False)),
        "metadata": {
            **{k: v for k, v in (ctx.get("metadata") or {}).items() if v},
            ORIGIN_KEY: make_origin(
                str(origin.get("root_source") or "human"),
                False,
                root_user_id=str(origin.get("root_user_id") or ""),
                root_session_id=req["thread_id"],
                hop_count=int(origin.get("hop_count") or 0),
                call_path=list(origin.get("call_path") or []),
            ),
        },
    }


def _report_failure(req: dict[str, Any], detail: str) -> None:
    from olano.runtime import notifications

    notifications.notify(
        kind="approval_followup",
        level="warn",
        title=f"Your answer to '{req['title']}' was not carried out",
        body=detail[:600],
        agent=req["agent"],
        dedupe_key=f"approval_followup:{req['id']}",
    )


async def run_followup(runner: Any, req: dict[str, Any]) -> None:
    """One follow-up turn, start to finish. Only a shutdown raises."""
    from olano.config.system_settings import load_scheduler_settings

    try:
        minutes = load_scheduler_settings().max_run_minutes
        with push_request_context(**_request_context(req)):
            await asyncio.wait_for(
                runner.ainvoke(followup_message(req), thread_id=req["thread_id"] or req["id"]),
                timeout=minutes * 60 if minutes else None,
            )
    except asyncio.CancelledError:
        # Shutdown: the row stays `running` and the next boot picks it up.
        raise
    except Exception as exc:
        logger.warning("approval follow-up %s (%s) failed: %s", req["id"], req["agent"], exc)
        await asyncio.to_thread(approval_requests.finish_followup, req["id"], "failed")
        reason = str(exc) or type(exc).__name__
        _report_failure(req, f"{req['agent']} could not finish the follow-up: {reason}")
        return
    await asyncio.to_thread(approval_requests.finish_followup, req["id"], "done")


async def followup_loop(runtime: Any, wake: asyncio.Event) -> None:
    """Run answered requests as they come in, each in its own task."""
    running: set[asyncio.Task[None]] = set()
    try:
        for req in await asyncio.to_thread(approval_requests.requeue_interrupted):
            _report_failure(req, "The runtime restarted twice while the agent was working on it.")
        while True:
            wake.clear()
            try:
                while True:
                    runners: dict[str, Any] = dict(runtime._runners)
                    due = await asyncio.to_thread(approval_requests.claim_followup, set(runners))
                    if due is None:
                        break
                    task = asyncio.create_task(run_followup(runners[due["agent"]], due))
                    running.add(task)
                    task.add_done_callback(running.discard)
            except Exception:
                logger.warning("approval follow-ups: could not read the queue", exc_info=True)
            try:
                await asyncio.wait_for(wake.wait(), timeout=POLL_SECONDS)
            except TimeoutError:
                pass
    finally:
        for task in running:
            task.cancel()
