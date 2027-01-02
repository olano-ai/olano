"""An agent's owner changes who it is; everything else stays with the admins.

The middleware lets ``PUT /api/agents/{name}`` through for non-admins because
the decision needs the body, so these go over HTTP: the handler is the guard.
"""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from olano.config.home import get_olano_paths
from olano.runtime.api import create_api
from olano.users.store import get_user_store


@pytest.fixture
def app():
    runtime = MagicMock()
    runtime._runners = {}
    runtime.registry.get.return_value = None
    return create_api(runtime)


@pytest.fixture
def admin(app) -> TestClient:
    client = TestClient(app)
    account = {"email": "admin@x.com", "password": "pw", "name": "Admin"}
    assert client.post("/api/auth/bootstrap", json=account).status_code == 200
    return client


def _config(name: str) -> Path:
    return get_olano_paths().root / "agents" / name / "agent.json5"


def _agent(name: str) -> dict:
    path = _config(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"name": name, "model": "fake:instant", "description": "Old"}))
    return _read(name)


def _read(name: str) -> dict:
    return json.loads(_config(name).read_text())


def _person(app, admin: TestClient, role: str, agent: str = "nova") -> TestClient:
    email = f"{role}@x.com"
    body = {"email": email, "password": "pw", "name": role}
    uid = admin.post("/api/admin/users", json=body).json()["user"]["id"]
    get_user_store().db.grant_access(uid, agent, role=role)
    client = TestClient(app)
    login = {"email": email, "password": "pw"}
    assert client.post("/api/auth/login", json=login).status_code == 200
    return client


WHO = {
    "display_name": "Nova the Analyst",
    "description": "Research",
    "system_prompt": "Be brief.",
    "emoji": "🔭",
}


def test_owner_changes_who_the_agent_is(app, admin):
    before = _agent("nova")
    resp = _person(app, admin, "owner").put("/api/agents/nova", json=WHO)
    assert resp.status_code == 200, resp.text
    saved = _read("nova")
    assert {**before, **WHO}.items() <= saved.items()
    assert saved["model"] == before["model"]


@pytest.mark.parametrize(
    "field",
    [
        {"model": "openai:gpt-5"},
        {"tools": ["execute"]},
        {"backend": "filesystem+shell"},
        {"env": {"A": "b"}},
        {"fleet_access": True},
        {"made_up": 1},
    ],
    ids=lambda f: next(iter(f)),
)
def test_owner_changes_nothing_else(app, admin, field):
    """Not even alongside a field they may change: the whole save is refused."""
    before = _agent("nova")
    resp = _person(app, admin, "owner").put("/api/agents/nova", json={**WHO, **field})
    assert resp.status_code == 403
    assert _read("nova") == before


def test_owning_one_agent_gives_nothing_on_another(app, admin):
    _agent("nova")
    before = _agent("atlas")
    owner = _person(app, admin, "owner")
    assert owner.put("/api/agents/atlas", json=WHO).status_code == 403
    assert _read("atlas") == before


def test_member_and_stranger_are_refused(app, admin):
    before = _agent("nova")
    assert _person(app, admin, "member").put("/api/agents/nova", json=WHO).status_code == 403
    assert TestClient(app).put("/api/agents/nova", json=WHO).status_code == 401
    assert _read("nova") == before


def test_the_owner_still_reaches_no_other_route(app, admin):
    _agent("nova")
    owner = _person(app, admin, "owner")
    assert owner.delete("/api/agents/nova").status_code == 403
    assert owner.patch("/api/agents/nova/cognition", json={"enabled": True}).status_code == 403
    assert owner.post("/api/agents/nova/restart").status_code == 403
    assert owner.put("/api/agents/nova/org", json={"title": "Boss"}).status_code == 403


def test_admin_still_changes_everything(app, admin):
    _agent("nova")
    assert admin.put("/api/agents/nova", json={**WHO, "color": "#112233"}).status_code == 200
    assert _read("nova")["color"] == "#112233"
