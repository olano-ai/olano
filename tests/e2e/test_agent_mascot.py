"""E2E: an agent without a photo wears a mascot, and its owner can restyle it."""

from __future__ import annotations

import json
import re

import pytest
from playwright.sync_api import expect, sync_playwright

from tests.e2e import harness

pytestmark = pytest.mark.e2e


@pytest.fixture(scope="module")
def mascot_dashboard():
    if not harness.npm_available() or not harness.node_modules_present():
        pytest.skip("dashboard UI tooling missing (npm / node_modules)")
    try:
        with harness.launch_dashboard(gateway=harness.build_mock_gateway()) as running:
            yield running
    except TimeoutError as exc:  # pragma: no cover - environment dependent
        pytest.skip(f"dashboard did not come up: {exc}")


@pytest.mark.parametrize("viewport", [(1280, 900), (390, 844)], ids=["desktop", "mobile"])
def test_restyle_the_mascot(mascot_dashboard, lionclaw_home, viewport) -> None:
    harness.seed_agent_configs(str(lionclaw_home))
    harness.seed_onboarding_complete(str(lionclaw_home))
    config = lionclaw_home / "agents" / "merli" / "agent.json5"

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": viewport[0], "height": viewport[1]})
        page.goto(f"{mascot_dashboard.base_url}/agents/merli", wait_until="domcontentloaded")
        picker = page.get_by_test_id("mascot-picker")
        picker.wait_for(timeout=30_000)
        header = page.locator(".avatar-sm > img").first

        picker.get_by_role("button", name="Triangle").click()
        expect(header).to_have_attribute("src", re.compile(r"/api/mascots/triangle\?"))
        picker.get_by_role("button", name="#3366ff").click()
        expect(header).to_have_attribute("src", re.compile(r"triangle\?color=3366ff"))
        # The address resolves to a real picture, not a broken image.
        page.wait_for_function(
            "() => [...document.querySelectorAll('img[src^=\"/api/mascots/\"]')]"
            ".every(i => i.complete && i.naturalWidth > 0)"
        )
        assert json.loads(config.read_text())["mascot"] == {
            "enabled": True,
            "shape": "triangle",
            "color": "#3366ff",
        }
        for button in picker.locator("button, label").all():
            box = button.bounding_box()
            assert box and box["x"] >= 0 and box["x"] + box["width"] <= viewport[0]

        picker.get_by_role("button", name="Use the emoji instead").click()
        expect(header).to_have_count(0)
        picker.get_by_role("button", name="Use a mascot").click()
        expect(header).to_have_attribute("src", re.compile(r"triangle\?color=3366ff"))
        browser.close()
