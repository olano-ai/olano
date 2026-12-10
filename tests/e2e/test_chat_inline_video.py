"""E2E: an inline video gets its controls once it can use them, and a chat that
is following the bottom keeps the whole message in view when a video grows.

Two defects, on every video an agent hands over:

- Chromium's media controls start a loading panel (a spinner) as soon as an
  element that has ``controls`` begins to load, and hide it only at the end of
  the panel's animation cycle, so even a local file whose metadata took a few
  milliseconds wore a spinner for about a second each time it mounted (a chat
  reopened, a Files preview selected). ``ui/InlineVideo`` renders the element
  without ``controls`` and adds them on ``loadedmetadata`` or ``error``, or
  after a second with neither. The panel lives in the browser's own shadow
  tree, so what this pins is the mechanism: no ``controls`` at mount, controls
  once the metadata (or the failure) is in.
- The chat's auto-follow keyed on store changes, and a video takes its size
  when its metadata arrives, with no store change at all, so the bottom of the
  message ended up below the fold. The log now follows that growth by the same
  rule as new text: only while the reader is at the bottom.

Where the moment matters, the video's request is held with ``page.route`` and
released once the chat has settled, so the growth happens when the test says.
"""

from __future__ import annotations

import base64
import json
import re
import uuid
from pathlib import Path

import pytest

pytestmark = pytest.mark.e2e

AGENT = "merli"

# A 0.2 s, 360x640 VP8 WebM (one flat frame): a format every Chromium build
# decodes, and portrait, so it grows the element well past the 300x150 box a
# video has before its metadata arrives.
_WEBM = base64.b64decode(
    "GkXfo59ChoEBQveBAULygQRC84EIQoKEd2VibUKHgQJChYECGFOAZwEAAAAAAANJEU2bdLpNu4tTq4QVSalmU6yB"
    "oU27i1OrhBZUrmtTrIHGTbuMU6uEElTDZ1OsggEOTbuMU6uEHFO7a1OsggMz7AEAAAAAAABZAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAVSalmoCrXsYMPQkBNgIRMYXZmV0GETGF2ZkSJiEBpAAAAAAAAFlSua8OuAQAAAAAAADrXgQFz"
    "xYgAAAAAAAAAAZyBACK1nIN1bmSIgQCGhVZfVlA4g4EBI+ODhAvrwgDgi7CCAWi6ggKAmoECElTDZ9Bzc81jwItj"
    "xYgAAAAAAAAAAWfImEWjh0VOQ09ERVJEh4tMYXZjIGxpYnZweGfIoUWjiERVUkFUSU9ORIeTMDA6MDA6MDAuMjAw"
    "MDAwMDAwAB9DtnVByueBAKNBxIEAAIAwNACdASpoAYACAEcIhYWIhYSIAgICdaoD+AP4Aga2pPcGgWSfa9ubJzh7"
    "Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7"
    "Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7"
    "Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7"
    "Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7"
    "Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7"
    "Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7Jzh7JzeA/vnnA/9wb7Iuf+tF"
    "/998Mt7t/5igHFO7a5G7j7OBALeK94EB8YIBY/CBAw=="
)

# The fallback in ui/InlineVideo: a video that has neither metadata nor an error
# after this long gets its controls anyway (a slow load is what the spinner is
# for; a browser that never fetches would otherwise leave nothing to press).
_FALLBACK_MS = 1000

# Logs, for every <video> the page inserts: whether it had `controls` when it
# went in, and the moment `controls` appeared, with the element's readyState and
# error state at that moment. Times are ms since the element was inserted.
_RECORDER = """
(() => {
  window.__videoLog = [];
  const note = (what, v) => window.__videoLog.push({
    what, src: v.getAttribute('src') || '', t: Math.round(performance.now() - v.__mountedAt),
    controls: v.hasAttribute('controls'), readyState: v.readyState, error: !!v.error,
  });
  new MutationObserver((records) => {
    for (const r of records) {
      if (r.type === 'attributes') {
        if (r.target.__mountedAt !== undefined && r.target.hasAttribute('controls')) note('controls', r.target);
        continue;
      }
      for (const n of r.addedNodes) {
        if (n.nodeType !== 1) continue;
        for (const v of n.matches('video') ? [n] : n.querySelectorAll('video')) {
          v.__mountedAt = performance.now();
          note('mount', v);
          v.addEventListener('loadedmetadata', () => note('loadedmetadata', v));
          v.addEventListener('error', () => note('error', v));
        }
      }
    }
  }).observe(document, {childList: true, subtree: true, attributes: true, attributeFilter: ['controls']});
})();
"""


def _workspace_root() -> Path:
    from olano.runtime.api import _workspace_root

    return _workspace_root(AGENT)


def _seed_thread(rows: list[dict]) -> str:
    from olano.config.home import get_olano_paths

    thread_id = str(uuid.uuid4())
    sessions = get_olano_paths().sessions_dir / AGENT
    sessions.mkdir(parents=True, exist_ok=True)
    (sessions / f"{thread_id}.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8"
    )
    return thread_id


def _seed_file(rel: str, data: bytes) -> Path:
    path = _workspace_root() / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def _video_log(page, name: str) -> list[dict]:
    log = page.evaluate("() => window.__videoLog || []")
    return [e for e in log if name in e["src"]]


def _assert_controls_came_with_the_load(log: list[dict], outcome: str) -> None:
    """No controls at mount; controls once the metadata or the error was in.

    A load slower than the fallback gets its controls from the timer instead,
    which is the fallback working, not the defect, so that is not a failure.
    """
    mount = next(e for e in log if e["what"] == "mount")
    assert mount["controls"] is False, f"mounted with controls, the spinner's trigger: {log}"
    added = next((e for e in log if e["what"] == "controls"), None)
    assert added is not None, f"never got its controls: {log}"
    loaded = added["readyState"] >= 1 if outcome == "metadata" else added["error"]
    assert loaded or added["t"] >= _FALLBACK_MS, f"controls arrived before the {outcome}: {log}"


def test_inline_videos_get_their_controls_once_they_can_use_them(page, dashboard) -> None:
    """Three videos in one reply: one that loads, one that cannot be decoded and
    one whose request never answers. Each mounts without controls; the first
    gets them with its metadata, the second with its error (so the browser's
    own error state shows), the third after the fallback."""
    good = _seed_file("reports/clip.webm", _WEBM)
    broken = _seed_file("reports/broken.webm", b"this is not a video")
    stalled = _seed_file("reports/stalled.webm", _WEBM)
    thread_id = _seed_thread(
        [
            {"ts": "2026-12-10T10:00:00Z", "role": "user", "content": "Render the three clips."},
            {
                "ts": "2026-12-10T10:00:30Z",
                "role": "assistant",
                "content": f"All three are done.\n\nSaved: {good}\nSaved: {broken}\nSaved: {stalled}",
            },
        ]
    )
    held: list = []
    page.route(re.compile(r"/api/files-raw/.*stalled\.webm"), lambda route: held.append(route))
    page.add_init_script(_RECORDER)
    base = dashboard.base_url.rstrip("/")
    try:
        page.goto(f"{base}/chat?thread={thread_id}", wait_until="domcontentloaded")
        page.locator("video.chat-media-video").nth(2).wait_for(state="attached", timeout=20_000)
        page.wait_for_function(
            "() => [...document.querySelectorAll('video.chat-media-video')]"
            ".filter(v => v.hasAttribute('controls')).length === 3",
            timeout=15_000,
        )

        _assert_controls_came_with_the_load(_video_log(page, "clip.webm"), "metadata")
        _assert_controls_came_with_the_load(_video_log(page, "broken.webm"), "error")

        # The request that never answers: controls after the fallback, while the
        # element still knows nothing about the video.
        stalled_log = _video_log(page, "stalled.webm")
        assert stalled_log[0]["what"] == "mount" and stalled_log[0]["controls"] is False, (
            stalled_log
        )
        added = next(e for e in stalled_log if e["what"] == "controls")
        assert added["readyState"] == 0 and added["t"] >= _FALLBACK_MS, stalled_log
        assert held, "the stalled video never asked for its file"
    finally:
        for route in held:
            route.abort()


@pytest.mark.parametrize("scrolled_up", [False, True], ids=["following", "scrolled-up"])
def test_a_growing_video_keeps_a_followed_chat_at_the_bottom(page, dashboard, scrolled_up) -> None:
    """The reply with the video is the last message of a long chat. With the
    reader at the bottom, the video growing on its metadata keeps the whole
    message in view; with the reader scrolled up, nothing moves."""
    video = _seed_file("reports/teaser.webm", _WEBM)
    rows: list[dict] = []
    for i in range(14):
        rows.append(
            {"ts": f"2026-12-10T10:{i:02d}:00Z", "role": "user", "content": f"Draft line {i + 1}."}
        )
        rows.append(
            {
                "ts": f"2026-12-10T10:{i:02d}:30Z",
                "role": "assistant",
                "content": f"Line {i + 1}: late nights at the wall, chalk in the air, one more problem.",
            }
        )
    rows.append({"ts": "2026-12-10T10:30:00Z", "role": "user", "content": "Render the teaser."})
    rows.append(
        {
            "ts": "2026-12-10T10:30:30Z",
            "role": "assistant",
            "content": f"The teaser is ready.\n\nSaved: {video}",
        }
    )
    thread_id = _seed_thread(rows)

    held: list = []
    holding = {"on": True}

    def hold_until_released(route) -> None:
        if holding["on"]:
            held.append(route)
        else:
            route.continue_()

    page.route(re.compile(r"/api/files-raw/.*teaser\.webm"), hold_until_released)
    base = dashboard.base_url.rstrip("/")
    page.goto(f"{base}/chat?thread={thread_id}", wait_until="domcontentloaded")
    page.locator("video.chat-media-video").first.wait_for(state="attached", timeout=20_000)
    page.wait_for_function(
        "() => { const l = document.querySelector('.chat-log');"
        " return l.scrollHeight > l.clientHeight && l.scrollHeight - l.scrollTop - l.clientHeight <= 1; }",
        timeout=15_000,
    )
    if scrolled_up:
        page.evaluate(
            "() => { const l = document.querySelector('.chat-log');"
            " l.scrollTop = l.scrollHeight - l.clientHeight - 200; }"
        )
        # The jump pill is the chat saying it stopped following.
        page.locator(".chat-jump").first.wait_for(state="visible", timeout=5_000)
    # Route handlers run while the sync API waits, so poll by waiting.
    for _ in range(100):
        if held:
            break
        page.wait_for_timeout(100)
    assert held, "the video never asked for its file"
    before = page.evaluate("() => document.querySelector('.chat-log').scrollTop")

    holding["on"] = False
    for route in held:
        route.continue_()
    page.wait_for_function(
        "() => document.querySelector('video.chat-media-video').readyState >= 1", timeout=15_000
    )
    page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
    geometry = page.evaluate(
        """() => {
          const log = document.querySelector('.chat-log');
          const v = document.querySelector('video.chat-media-video');
          const msg = v.closest('.msg');
          return {
            scrollTop: log.scrollTop,
            videoHeight: v.getBoundingClientRect().height,
            msgBottom: msg.getBoundingClientRect().bottom,
            logBottom: log.getBoundingClientRect().bottom,
          };
        }"""
    )
    # The video did grow: otherwise neither branch below proves anything.
    assert geometry["videoHeight"] > 300, geometry

    if scrolled_up:
        assert abs(geometry["scrollTop"] - before) <= 1, (before, geometry)
        assert page.locator(".chat-jump").first.is_visible()
    else:
        assert geometry["msgBottom"] <= geometry["logBottom"] + 1, geometry


def test_the_files_preview_video_gets_its_controls_with_its_metadata(page, dashboard) -> None:
    """The Files preview draws the same component, so a previewed video no
    longer opens on a spinner either."""
    _seed_file("reports/preview.webm", _WEBM)
    page.add_init_script(_RECORDER)
    base = dashboard.base_url.rstrip("/")
    page.goto(
        f"{base}/files?path=reports/preview.webm&agent={AGENT}", wait_until="domcontentloaded"
    )
    page.locator(".files-preview-body video").first.wait_for(state="attached", timeout=20_000)
    page.wait_for_function(
        "() => document.querySelector('.files-preview-body video').hasAttribute('controls')",
        timeout=15_000,
    )
    _assert_controls_came_with_the_load(_video_log(page, "preview.webm"), "metadata")
