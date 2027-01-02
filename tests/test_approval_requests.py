"""``ask_user``: an agent asks, a person answers, the agent carries on.

The end-to-end tests run the real graph, the real tool, the real store, the
real HTTP routes and the real follow-up loop; only the language model is the
scripted ``fake:`` provider.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

from olano.config.agent_config import AgentConfig
from olano.runtime import approval_followups, notifications
from olano.runtime.api import create_api
from olano.security import approval_requests as store
from olano.security import hitl
from olano.security.request_context import (
    current_origin,
    get_request_context,
    make_origin,
    push_request_context,
)
from olano.tools.pulse_tools import (
    approvals_approve,
    approvals_list,
    approvals_reject,
    ask_user,
)
from olano.tools.talk_to import current_agent


@pytest.fixture(autouse=True)
def _no_delivery():
    hitl.set_delivery(None)
    yield
    hitl.set_delivery(None)


@pytest.fixture
def as_marcus():
    token = current_agent.set("marcus")
    yield
    current_agent.reset(token)


def _file(title="Accept the $80 job", agent="marcus", **kw) -> dict:
    outcome, row = store.create(agent=agent, title=title, **kw)
    assert outcome == "created" and row
    return row


def _answer(row: dict, approved: bool, note: str = "") -> dict:
    out = store.answer(
        row["id"], approved=approved, decided_by="human-x", via="dashboard", note=note
    )
    assert out
    return out


class TestStore:
    def test_the_same_question_is_not_filed_twice(self) -> None:
        row = _file("Accept the  job")
        assert store.create(agent="marcus", title="accept the job") == ("open", row)
        # Another agent's question is its own.
        assert store.create(agent="other", title="accept the job")[0] == "created"

    def test_a_declined_question_is_held_until_the_agent_says_facts_changed(self) -> None:
        _answer(_file(), approved=False)
        assert store.create(agent="marcus", title="Accept the $80 job")[0] == "declined"
        outcome, again = store.create(agent="marcus", title="Accept the $80 job", ask_again=True)
        assert outcome == "created" and again
        _answer(again, approved=True)
        # The latest answer counts: an approved one may be asked about again.
        assert store.create(agent="marcus", title="Accept the $80 job")[0] == "created"

    def test_the_first_answer_wins(self) -> None:
        row = _file()
        _answer(row, approved=False)
        assert store.answer(row["id"], approved=True, decided_by="y", via="dashboard") is None
        assert (store.get(row["id"]) or {})["status"] == "declined"

    def test_open_requests_are_capped(self) -> None:
        for i in range(store.MAX_OPEN_PER_AGENT):
            _file(f"q{i}")
        assert store.create(agent="marcus", title="one more")[0] == "full"

    def test_a_secret_in_the_text_is_scrubbed(self) -> None:
        key = "sk-ant-" + "api03-" + "a1B2c3D4e5F6g7H8" * 5
        row = _file(details=f"use {key}")
        assert key not in row["details"]

    def test_a_restart_requeues_once_then_gives_up(self) -> None:
        _answer(_file(), approved=True)
        assert store.claim_followup({"someone-else"}) is None
        assert (store.claim_followup({"marcus"}) or {})["attempts"] == 1
        assert store.claim_followup({"marcus"}) is None
        assert store.requeue_interrupted() == []
        assert (store.claim_followup({"marcus"}) or {})["attempts"] == 2
        assert len(store.requeue_interrupted()) == 1
        assert store.claim_followup({"marcus"}) is None

    def test_the_record_holds_it_and_a_restart_does_not_abandon_it(self, monkeypatch) -> None:
        row = _file(details="why")
        monkeypatch.setattr(hitl, "_AUDIT_RECONCILED", False)
        hitl._reconcile_audit_log()
        (rec,) = hitl.read_audit_log()
        assert (rec["status"], rec["description"]) == ("pending", "Accept the $80 job")
        store.withdraw(row["id"], agent="marcus")
        assert hitl.read_audit_log()[0]["status"] == "withdrawn"


class TestTools:
    async def test_an_agent_cannot_answer_its_own_request(self, as_marcus) -> None:
        # Unattended, so `is_owner` is True and the owner-only gate passes.
        with push_request_context(source="scheduled", session_id="t1"):
            out = await ask_user.ainvoke({"title": "Spend $80"})
        (row,) = store.list_open("marcus")
        assert row["id"] in out and row["thread_id"] == "t1"
        assert "only they can answer" in approvals_approve.invoke({"item_id": row["id"]})
        assert (store.get(row["id"]) or {})["status"] == "pending"

    async def test_list_and_withdraw_are_the_agents_own(self, as_marcus) -> None:
        mine, theirs = _file("Mine"), _file("Theirs", agent="other")
        listed = approvals_list.invoke({})
        assert mine["id"] in listed and theirs["id"] not in listed
        assert "not an open request" in approvals_reject.invoke({"item_id": theirs["id"]})
        assert "Withdrew" in approvals_reject.invoke({"item_id": mine["id"]})
        # Withdrawn is not answered: nothing to follow up.
        assert store.claim_followup({"marcus"}) is None

    async def test_the_inbox_hears_about_it_at_once(self, as_marcus) -> None:
        seen = AsyncMock()
        hitl.set_delivery(seen)
        await ask_user.ainvoke({"title": "Spend $80"})
        assert seen.await_args.args[0].description == "Spend $80"

    def test_members_and_groups_are_refused(self) -> None:
        from olano.security.pipeline import evaluate_tool_access
        from olano.security.tool_metadata import get_tool_metadata

        config = AgentConfig(name="marcus", model="fake:instant")
        meta = get_tool_metadata(ask_user)
        with push_request_context(source="channel", is_group=True):
            assert not evaluate_tool_access("ask_user", meta, config).allowed
        with push_request_context(source="api", is_owner=False, is_admin=False, user_id="bob"):
            assert not evaluate_tool_access("ask_user", meta, config).allowed


class TestFollowup:
    async def test_it_keeps_the_asking_runs_authority_and_no_more(self) -> None:
        row = _file(
            thread_id="t1",
            context={
                "channel": "telegram",
                "user_id": "77",
                "is_owner": False,
                "origin": make_origin("human", True),
                "metadata": {"chat_id": "77"},
            },
        )
        _answer(row, approved=True, note="max $50")
        seen = {}

        async def ainvoke(message, thread_id=None):
            ctx = get_request_context()
            seen.update(ctx=ctx, origin=current_origin(), message=message, thread=thread_id)
            return "ok"

        req = store.claim_followup({"marcus"})
        assert req
        await approval_followups.run_followup(SimpleNamespace(ainvoke=ainvoke), req)
        assert seen["thread"] == "t1"
        assert seen["message"].startswith("Approved: Accept the $80 job")
        assert "max $50" in seen["message"]
        # Nobody is present, whoever asked: every admin-human gate refuses it.
        assert seen["ctx"].source == "scheduled"
        assert not seen["ctx"].is_owner and not seen["ctx"].is_admin
        assert seen["ctx"].metadata["chat_id"] == "77"
        assert seen["origin"]["root_source"] == "human" and not seen["origin"]["interactive"]
        assert (store.get(row["id"]) or {})["followup"] == "done"

    async def test_a_failed_followup_tells_the_person(self) -> None:
        _answer(_file(), approved=True)
        req = store.claim_followup({"marcus"})
        assert req
        runner = SimpleNamespace(ainvoke=AsyncMock(side_effect=RuntimeError("no model")))
        await approval_followups.run_followup(runner, req)
        assert (store.get(req["id"]) or {})["followup"] == "failed"
        (note,) = [
            n for n in notifications.list_notifications() if n["kind"] == "approval_followup"
        ]
        assert "no model" in note["body"]


def _runtime(**runners) -> MagicMock:
    runtime = MagicMock()
    runtime._runners = runners
    runtime.scheduler = None
    runtime._self_learning = []
    return runtime


def test_members_see_and_answer_only_their_agents() -> None:
    def agent():
        return SimpleNamespace(config=MagicMock(model="fake:instant"), ainvoke=AsyncMock())

    runtime = _runtime(marcus=agent(), scout=agent())
    app = create_api(runtime)
    admin, member = TestClient(app), TestClient(app)
    admin.post("/api/auth/bootstrap", json={"email": "a@x.com", "password": "pw", "name": "A"})
    uid = admin.post(
        "/api/admin/users", json={"email": "b@x.com", "password": "pw", "name": "Bob"}
    ).json()["user"]["id"]
    member.post("/api/auth/login", json={"email": "b@x.com", "password": "pw"})
    admin.post("/api/agents/marcus/access", json={"user_id": uid})
    mine, theirs = _file(details="because"), _file(agent="scout")

    assert {p["id"] for p in admin.get("/api/hitl/pending").json()["pending"]} == {
        mine["id"],
        theirs["id"],
    }
    (row,) = member.get("/api/hitl/pending").json()["pending"]
    assert (row["id"], row["kind"], row["title"], row["details"]) == (
        mine["id"],
        "request",
        "Accept the $80 job",
        "because",
    )
    resolve = "/api/hitl/resolve"
    assert member.post(resolve, json={"id": theirs["id"], "approved": True}).status_code == 404
    assert (store.get(theirs["id"]) or {})["status"] == "pending"
    assert member.post(resolve, json={"id": mine["id"], "approved": True}).status_code == 200
    assert (store.get(mine["id"]) or {})["decided_by"] == "human-bob"
    runtime.wake_approval_followups.assert_called_once()
    # Answered is answered.
    assert member.post(resolve, json={"id": mine["id"], "approved": False}).status_code == 404


async def _real_runner(config: AgentConfig):
    from olano.core.builder import build_agent_async
    from olano.core.runner import AgentRunner

    config.model = "fake:instant"
    return AgentRunner(await build_agent_async(config), config)


async def _until(check, seconds: float = 20.0) -> None:
    for _ in range(int(seconds / 0.05)):
        if check():
            return
        await asyncio.sleep(0.05)
    raise AssertionError("timed out")


@pytest.mark.parametrize("approved", [True, False])
async def test_end_to_end_ask_answer_carry_on(
    base_config: AgentConfig, tmp_workspace: Path, monkeypatch, approved: bool
) -> None:
    """A scheduled run asks and ends; the answer, given over HTTP, resumes it."""
    done = tmp_workspace / "accepted.md"
    monkeypatch.setenv(
        "LIONCLAW_FAKE_MODEL_SCRIPT",
        json.dumps(
            {
                # Only the follow-up turns hold these lines; the asking turn
                # does not, and the follow-up sees the asking turn above them.
                "Approved: Accept the job": [
                    {"tool": "write_file", "args": {"file_path": str(done), "content": "yes"}},
                    {"text": "Accepted it."},
                ],
                "Declined: Accept the job": [{"text": "Dropped it."}],
                "default": [
                    {
                        "tool": "ask_user",
                        "args": {"title": "Accept the job", "details": "Costs $80."},
                    },
                    {"text": "Asked; the rest is done."},
                ],
            }
        ),
    )
    runner = await _real_runner(base_config)
    name = base_config.name
    with push_request_context(
        source="scheduled",
        channel="scheduler",
        session_id="scheduled_job",
        metadata={"origin": make_origin("scheduled", False)},
    ):
        reply = await runner.ainvoke("review the jobs", thread_id="scheduled_job")
    assert "Asked" in reply and not done.exists()

    wake = asyncio.Event()
    runtime = _runtime(**{name: runner})
    runtime.wake_approval_followups = wake.set
    client = TestClient(create_api(runtime))
    (row,) = client.get("/api/hitl/pending").json()["pending"]
    loop = asyncio.create_task(approval_followups.followup_loop(runtime, wake))
    try:
        await asyncio.sleep(0.2)
        assert not done.exists()
        body = {"id": row["id"], "approved": approved}
        assert client.post("/api/hitl/resolve", json=body).status_code == 200
        await _until(lambda: (store.get(row["id"]) or {})["followup"] == "done")
    finally:
        loop.cancel()
    assert done.exists() is approved
    # One conversation: the question and its answer are in the same transcript.
    from olano.config.home import get_olano_paths

    text = (get_olano_paths().sessions_dir / name / "scheduled_job.jsonl").read_text("utf-8")
    assert "review the jobs" in text
    assert ("Accepted it." if approved else "Dropped it.") in text


async def test_scheduled_runs_stay_independent(
    base_config: AgentConfig, tmp_workspace: Path, monkeypatch
) -> None:
    """Nothing here may make a scheduled job pause: not the profile, not a tool
    set to "always" ask, and the run is still told to act without asking."""
    from olano.scheduler.clock import AUTONOMOUS_DIRECTIVE

    assert "Do NOT ask the user for confirmation or approval" in AUTONOMOUS_DIRECTIVE
    # The owner's own task text may still ask for it: that is their choice.
    assert "unless the task below tells you to" in AUTONOMOUS_DIRECTIVE
    target = tmp_workspace / "out.md"
    step = {"tool": "write_file", "args": {"file_path": str(target), "content": "x"}}
    monkeypatch.setenv("LIONCLAW_FAKE_MODEL_SCRIPT", json.dumps([step, {"text": "finished"}]))
    base_config.security.profile = "production"
    base_config.security.tools = {"write_file": {"approval": "always"}}
    asked = AsyncMock()
    hitl.set_delivery(asked)
    runner = await _real_runner(base_config)
    with push_request_context(
        source="scheduled", metadata={"origin": make_origin("scheduled", False)}
    ):
        assert "finished" in await runner.ainvoke("go", thread_id="s1")
    assert target.exists()
    asked.assert_not_awaited()


class TestPush:
    def _entries(self, monkeypatch, previews: bool | None) -> dict[str, dict]:
        """What each of two phones gets: one shows message text, one never chose."""
        from olano.push import events
        from olano.push.store import Device

        phones = [
            Device(id=name, token=f"{name:0<64}", platform="ios", user_id="owner", previews=choice)
            for name, choice in (("a", True), ("b", None))
        ]
        sent: list = []
        monkeypatch.setattr(events, "_active", lambda: True)
        monkeypatch.setattr(events, "_devices", lambda users, kind: phones)
        monkeypatch.setattr(events, "_settings", lambda: SimpleNamespace(previews=previews))
        monkeypatch.setattr(events, "_submit", lambda m: sent.append(m) or True)
        events.approval_requested(request_id="req-1", agent="marcus", title="Pay Ana $80")
        return {d["token"][0]: e for e in sent[0].entries() for d in e["devices"]}

    def test_the_question_and_its_buttons_go_only_where_it_can_be_read(self, monkeypatch) -> None:
        got = self._entries(monkeypatch, previews=None)
        assert got["a"]["body"] == "Pay Ana $80" and got["a"]["category"] == "approval"
        # No buttons on a question the phone does not show.
        assert "Ana" not in json.dumps(got["b"]) and "category" not in got["b"]
        for entry in got.values():
            assert entry["title"] == "marcus" and entry["subtitle"] == "Asks for your approval"
            assert entry["data"]["kind"] == "inbox_approval"
            assert entry["data"]["item_id"] == "req-1" and entry["data"]["sender"] == "marcus"

    def test_an_operator_can_keep_every_question_on_the_box(self, monkeypatch) -> None:
        for entry in self._entries(monkeypatch, previews=False).values():
            assert "Ana" not in json.dumps(entry) and "category" not in entry
