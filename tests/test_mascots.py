"""Mascots: the face an agent wears when nobody gave it a picture."""

from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image

from olano import mascots


@pytest.fixture
def client(lionclaw_home: Path):
    from fastapi.testclient import TestClient

    from olano.runtime.api import create_api
    from olano.runtime.server import RuntimeServer

    return TestClient(create_api(RuntimeServer()))


def _write_agent(home: Path, name: str, **fields) -> Path:
    agent_dir = home / "agents" / name
    agent_dir.mkdir(parents=True, exist_ok=True)
    path = agent_dir / "agent.json5"
    path.write_text(json.dumps({"name": name, "model": "fake:instant", **fields}))
    return path


def _row(client, name: str) -> dict:
    return next(a for a in client.get("/api/agents").json() if a["name"] == name)


@pytest.mark.parametrize("shape", mascots.MASCOT_SHAPES)
def test_every_shape_is_valid_svg_and_survives_a_round_crop(shape: str) -> None:
    svg = mascots.render_svg(shape, "#ff5829")
    root = ET.fromstring(svg)
    outline = root[0].attrib["d"]
    numbers = [float(n) for n in re.findall(r"-?\d+(?:\.\d+)?", outline)]
    # On-curve points only: control points may sit outside the outline.
    segments = re.findall(r"([MLC])([^MLCZ]+)", outline)
    assert numbers and segments
    for _, args in segments:
        x, y = [float(n) for n in re.findall(r"-?\d+(?:\.\d+)?", args)][-2:]
        assert ((x - 50) ** 2 + (y - 50) ** 2) ** 0.5 <= 50


def test_the_eyes_contrast_with_the_body() -> None:
    assert 'stroke="#161613"' in mascots.render_svg("flower", "#ff5829")
    assert 'stroke="#f9f8f2" stroke-width' in mascots.render_svg("spark", "#161613")


def test_the_config_accepts_exactly_the_shapes_that_can_be_drawn() -> None:
    from typing import get_args

    from olano.config.agent_config import MascotConfig

    literal = get_args(MascotConfig.model_fields["shape"].annotation)[0]
    assert set(get_args(literal)) == set(mascots.MASCOT_SHAPES)


def test_an_agent_without_a_look_gets_a_stable_one_from_its_name() -> None:
    assert mascots.resolve_mascot("ana", None) == mascots.resolve_mascot("ana", {})
    looks = {mascots.mascot_url(f"sales-{i}", None) for i in range(20)}
    assert len(looks) > 10
    # An unvalidated file must never break the roster.
    junk = mascots.resolve_mascot("ana", {"shape": ["x"], "color": "red;}"})
    assert junk == mascots.resolve_mascot("ana", None)


def test_the_drawing_is_served_cacheable_and_refuses_anything_else(client) -> None:
    res = client.get(f"/api/mascots/star?color=3366ff&v={mascots.RENDER_VERSION}")
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("image/svg+xml")
    assert "immutable" in res.headers["cache-control"]
    assert "immutable" not in client.get("/api/mascots/star?color=3366ff").headers["cache-control"]
    assert client.get("/api/mascots/blob?color=3366ff").status_code == 404
    assert client.get('/api/mascots/star?color="/><script>').status_code == 404


def test_an_agent_without_a_picture_wears_its_mascot(client, lionclaw_home: Path) -> None:
    _write_agent(lionclaw_home, "ana", emoji="📈")
    url = _row(client, "ana")["avatar_url"]
    assert url == mascots.mascot_url("ana", None)
    assert client.get("/api/agents/ana").json()["avatar_url"] == url
    assert client.get(url).status_code == 200


def test_changing_the_mascot_keeps_what_was_not_named(client, lionclaw_home: Path) -> None:
    path = _write_agent(
        lionclaw_home, "ana", description="Books", mascot={"shape": "circle", "color": "#3366ff"}
    )
    res = client.put("/api/agents/ana/mascot", json={"shape": "triangle"})
    assert res.status_code == 200
    saved = json.loads(path.read_text())
    assert saved["mascot"] == {"enabled": True, "shape": "triangle", "color": "#3366ff"}
    assert saved["description"] == "Books"
    assert "/triangle?color=3366ff" in _row(client, "ana")["avatar_url"]

    assert client.put("/api/agents/ana/mascot", json={"color": "FFC02E"}).status_code == 200
    assert "/triangle?color=ffc02e" in _row(client, "ana")["avatar_url"]
    for bad in ({"shape": "blob"}, {"color": "red"}):
        assert client.put("/api/agents/ana/mascot", json=bad).status_code == 422
    assert client.put("/api/agents/nobody/mascot", json={"shape": "star"}).status_code == 404


def test_switched_off_means_the_emoji(client, lionclaw_home: Path) -> None:
    _write_agent(lionclaw_home, "ana")
    client.put("/api/agents/ana/mascot", json={"enabled": False})
    assert _row(client, "ana")["avatar_url"] is None


def test_a_picture_wins_and_removing_it_brings_the_mascot_back(client, lionclaw_home: Path) -> None:
    _write_agent(lionclaw_home, "ana")
    buf = BytesIO()
    Image.new("RGB", (64, 64), "red").save(buf, "PNG")
    client.post(
        "/api/agents/ana/avatar", content=buf.getvalue(), headers={"content-type": "image/png"}
    )
    assert _row(client, "ana")["avatar_url"].startswith("/api/agents/ana/avatar?v=")
    client.delete("/api/agents/ana/avatar")
    assert _row(client, "ana")["avatar_url"] == mascots.mascot_url("ana", None)


def test_every_way_to_create_an_agent_gives_it_a_look(client, lionclaw_home: Path) -> None:
    from olano.admin.agents import create_agent
    from olano.archetypes.installer import install_archetype

    res = client.post("/api/agents", json={"name": "one", "model": "fake:instant"})
    assert res.status_code == 200, res.text
    create_agent("two", model="fake:instant")
    install_archetype("merli", "three")
    for name in ("one", "two", "three"):
        look = json.loads((lionclaw_home / "agents" / name / "agent.json5").read_text())["mascot"]
        assert look["shape"] in mascots.MASCOT_SHAPES
        assert look["color"] in mascots.MASCOT_COLORS

    # Installing over an agent is not a new agent: it keeps its face.
    install_archetype("merli", "three", overwrite=True)
    again = json.loads((lionclaw_home / "agents" / "three" / "agent.json5").read_text())["mascot"]
    assert again == look


def test_owners_change_their_agents_face_and_members_do_not(client, lionclaw_home: Path) -> None:
    """Through the real sign-in and middleware: an owner may change the mascot and
    the photo of their own agent only, and generating a picture stays admin-only."""
    from olano.runtime.auth import set_multi_user_enabled
    from olano.users.store import get_user_store, reset_user_store

    reset_user_store()
    set_multi_user_enabled(True)
    for name in ("nova", "atlas"):
        _write_agent(lionclaw_home, name)
    store = get_user_store()
    store.create_user(email="admin@x.com", password="pw", name="Admin", is_admin=True)
    for who, role in (("owner", "owner"), ("member", "member")):
        user = store.create_user(email=f"{who}@x.com", password="pw", name=who)
        store.db.grant_access(user.id, "nova", role=role)
        store.db.grant_access(user.id, "atlas", role="member")
    photo = BytesIO()
    Image.effect_noise((64, 64), 50).save(photo, "PNG")

    def codes(agent: str) -> list[int]:
        base = f"/api/agents/{agent}"
        return [
            client.put(f"{base}/mascot", json={"shape": "star"}).status_code,
            client.post(
                f"{base}/avatar", content=photo.getvalue(), headers={"content-type": "image/png"}
            ).status_code,
            client.delete(f"{base}/avatar").status_code,
        ]

    def sign_in(who: str) -> None:
        client.cookies.clear()
        body = {"email": f"{who}@x.com", "password": "pw"}
        assert client.post("/api/auth/login", json=body).status_code == 200

    assert codes("nova") == [401] * 3
    sign_in("member")
    assert codes("nova") == [403] * 3
    sign_in("owner")
    assert codes("nova") == [200] * 3
    assert codes("atlas") == [403] * 3
    assert client.post("/api/agents/nova/avatar/generate", json={}).status_code == 403
    sign_in("admin")
    assert codes("atlas") == [200] * 3
