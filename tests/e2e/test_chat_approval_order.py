"""E2E: an approval card is drawn where it happened in the turn.

A turn that pauses for approval reads: what the agent said it would do, the
card, the call the person approved, then what the agent wrote once it ran. The
card used to be drawn under the whole reply instead, so an "Accepted" card sat
below "Installed the skill." rather than next to the install call it gated
(visible in every demo video with an approval).

There is no model behind the harness that pauses for approval, so the chat
stream is answered in the page (Playwright request interception on
``/api/chat/stream``) with the frames the runtime sends for such a turn, in the
runner's order: the approval frame comes before the gated call is announced,
because a normal tool is announced with its result.
"""

from __future__ import annotations

import json

import pytest

pytestmark = pytest.mark.e2e

COMPOSER = ".composer textarea"
SEND_BUTTON = ".composer button[aria-label='Send']"

BEFORE = "I will install the seo-audit skill for you."
AFTER = "Installed seo-audit. It is ready to use."

ACTIONS = [
    {
        "name": "skills_install",
        "interrupt_id": "abcdef1234567890",
        "args": {"name": "seo-audit"},
        "risk": "medium",
    }
]


def _sse(frames: list[dict]) -> str:
    return "".join(f"data: {json.dumps(f)}\n\n" for f in frames)


FRAMES = [
    {"type": "start", "thread_id": "merli::e2e-approval-order", "run_id": "run-order", "seq": 1},
    {"type": "text", "text": BEFORE, "seq": 2},
    {"type": "approval", "actions": ACTIONS, "seq": 3},
    {
        "type": "tool_call",
        "id": "call_install",
        "name": "skills_install",
        "args": '{"name": "seo-audit"}',
        "seq": 4,
    },
    {
        "type": "tool_result",
        "id": "call_install",
        "name": "skills_install",
        "content": "installed",
        "seq": 5,
    },
    {"type": "text", "text": "\n\n", "seq": 6},
    {"type": "text", "text": AFTER, "seq": 7},
    {"type": "done", "seq": 8},
]

# The vertical order of the turn's parts, read off the rendered page: the index
# in document order of the bubble holding each text, the approval card and the
# install call's activity line.
ORDER_JS = """
([before, after]) => {
  const nodes = Array.from(
    document.querySelectorAll('.bubble.assistant, .approval-card, .tool-activity')
  );
  const find = (pred) => nodes.findIndex(pred);
  return {
    before: find((n) => n.classList.contains('bubble') && n.textContent.includes(before)),
    card: find((n) => n.classList.contains('approval-card')),
    tool: find((n) => n.classList.contains('tool-activity')),
    after: find((n) => n.classList.contains('bubble') && n.textContent.includes(after)),
  };
}
"""


def test_the_approval_card_sits_at_the_approved_call_not_under_the_reply(page, dashboard) -> None:
    page.route(
        "**/api/chat/stream",
        lambda route: route.fulfill(
            status=200, content_type="text/event-stream", body=_sse(FRAMES)
        ),
    )
    decisions: list[dict] = []

    def approval(route) -> None:
        decisions.append(json.loads(route.request.post_data or "{}"))
        route.fulfill(status=200, content_type="application/json", body='{"ok": true}')

    page.route("**/api/chat/approval", approval)

    page.goto(dashboard.base_url.rstrip("/") + "/chat", wait_until="domcontentloaded")
    composer = page.locator(COMPOSER)
    composer.wait_for(state="visible", timeout=15_000)
    page.wait_for_function(
        "() => { const e = document.querySelector('.topbar .muted');"
        " return e && e.textContent.trim() === 'merli'; }",
        timeout=15_000,
    )
    composer.click()
    composer.fill("Install the seo-audit skill")
    send = page.locator(SEND_BUTTON)
    page.wait_for_function("el => el && !el.disabled", arg=send.element_handle(), timeout=10_000)
    send.click()

    page.locator(".bubble.assistant", has_text=AFTER).wait_for(state="visible", timeout=15_000)
    card = page.locator(".approval-card")
    card.wait_for(state="visible", timeout=15_000)

    order = page.evaluate(ORDER_JS, [BEFORE, AFTER])
    assert min(order.values()) >= 0, order
    assert order["before"] < order["card"] < order["tool"] < order["after"], order

    # Answering it turns it into the "Accepted" card, in the same place.
    card.get_by_role("button", name="Accept once").click()
    page.locator(".approval-card.is-resolved").wait_for(state="visible", timeout=10_000)
    order = page.evaluate(ORDER_JS, [BEFORE, AFTER])
    assert order["before"] < order["card"] < order["tool"] < order["after"], order
    # Geometry too: the card is drawn above the text that followed the decision.
    card_box = page.locator(".approval-card.is-resolved").bounding_box()
    after_box = page.locator(".bubble.assistant", has_text=AFTER).bounding_box()
    assert card_box and after_box and card_box["y"] + card_box["height"] <= after_box["y"]
    assert decisions and decisions[0]["decisions"] == [{"type": "approve"}]
