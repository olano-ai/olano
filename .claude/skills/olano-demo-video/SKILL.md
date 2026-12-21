---
name: olano-demo-video
description: Make an Olano product demo video (a screen-recorded walkthrough of the real dashboard, with captions, a pointer and a voiceover) in landscape 1920x1080 and portrait 1080x1920, using the pipeline in the olano-ai/olano repo's demo/ folder. Use when asked for a demo video, walkthrough, tutorial, product film or "a video showing feature X" of the Olano dashboard, the phone app, an MCP server or a website task. For short motion-graphics reels for TikTok/Reels/X, use the olano-reel skill instead.
---

# Olano demo videos

Short product films of the **real** Olano dashboard: a script drives the dashboard in headless
Chromium, records it frame by frame, adds captions, a fingertip/pointer and a generated voiceover,
and renders landscape (YouTube, website) and portrait (Reels, Shorts, TikTok). Nothing is filmed or
edited by hand; one command rebuilds a video after a caption, a line or the dashboard changes.

The pipeline lives in this repo's `demo/`. Its `demo/README.md` is the reference for every command
and every existing video; read it first.

```
flow-<demo>.mjs ─► record.mjs ─► frames + marks.json      voiceover.mjs ─► audio/<demo>/vo0..N.mp3
 (the script)      (Chromium, stage.html, serve.py)                │
                                   └──────────► build.sh ─► mix.mjs ─► ffmpeg ─► videos/olano-<demo>-<layout>.mp4
```

## Files you touch for a new video

- `demo/flow-<demo>.mjs`: `start`, `ready`, `captions` (eyebrow, two-line headline, one short line
  per step), `run()` with `mark('step')` at the start of every step, `export const voice = [...]`
  (one line per mark plus a last line for the end card), optional `team`, `init`, `brand`,
  `keyboardWords`, `device:'phone'`.
- `demo/teams/<demo>.py`: the made-up business, its agents and seeded data, plus a
  `ScriptedRunner` with steps (`wait`, `tool`, `text`, `approve`, `peer`, `write`). A step's
  `result`/`text`/`args` may be a callable `fn(ctx)` so a **real** tool call's output drives what is
  shown next.
- `demo/audio/<demo>/` (generated voice, committed) and a row in `demo/README.md`'s table.
- Shared files (`serve.py`, `record.mjs`, `stage.html`, `common.mjs`) only when strictly needed,
  and backward compatible.

For a connection announcement ("X connects to Olano": logo tiles, the real dashboard with camera
push-ins, no caption column, landscape only) copy `demo/flow-stripe.mjs`: `layout = 'wide'`,
`cam(target, { scale, ms })` / `cam(null)`, and `demo/connect-film.mjs` for the opening and closing
cards, the official marks (`simple-icons`) and page cuts. Show the route the product really has, and
stop where the take cannot truthfully go (`flow-notion.mjs` ends at "waiting for you to approve").

## Commands

```bash
SLOW=3 DEMO=<demo> demo/make.sh              # both layouts: record, voice, build
SLOW=3 DEMO=<demo> demo/make.sh landscape    # one layout
DEMO=<demo> demo/build.sh landscape          # rebuild from recorded frames (voice change only)
OPENAI_API_KEY=… node demo/voiceover.mjs <demo> 0 3   # regenerate lines 0 and 3 only
DEMO=<demo> demo/clips.sh                    # one clip per chapter
```

A take runs the page at 1/SLOW speed. Run takes **one at a time** (`pgrep -fc "[r]ecord.mjs"` must be
0 or 1 before you start); parallel takes on one machine drop frames and clobber each other.
Voice is `gpt-4o-mini-tts`, voice `marin`, a few cents per video. No music (the owner asked for
voice only); `MUSIC=1` exists but is off.

## The rules that make the videos honest (non-negotiable)

1. **Everything on screen is the real product.** Real runtime API, real auth (sign in through the
   product, never fake CSS), real data written through the product. Only the model's wording is
   scripted.
2. **Live data must be real.** For an MCP server or a website, make the actual calls (official
   `mcp` SDK in the step's callable `result`, or Olano's own browser tools) and build the reply from
   what came back. If a service cannot be reached from this machine, do not fake its answer: drop
   the video or say so. Never claim on screen or in the voice that something happened when it did
   not (a payment, a push to GitHub, a sent message).
3. **The voice never states live numbers** (prices, odds, scores, weather); they date the video.
   The screen shows them.
4. **Made-up businesses and people, never reused** across videos (check the README's team column).
   Real public figures only as the subject of public data (a chess rating), never as users.
5. **Money and accounts:** Stripe only with the sandbox key (`sk_test_`), never any live key or
   webhook secret. Amazon and similar: read and search only, never cart, sign-in or purchase.
6. **Odds, health, finance:** frame as information ("the market thinks", "not dietary advice"),
   never advice.
7. **Do not redo a video that already exists** (check the README table); make the new one cover
   what no existing video shows.
8. Never use the em dash character in captions, voice, code or commit messages (repo rule).

## Writing captions and voice

- One story per video, 40 to 65 s, 4 to 7 steps. Write the caption/voice table first.
- Caption: eyebrow 2 to 3 words, headline 2 to 5 words on two lines, one short line under it.
- Voice line says the same thing in other words (do not read the caption), shorter than its step
  (about 2.5 words a second). Name a person before saying "they"; use they/them by default.

## Check every take (never ship unseen)

```bash
ffmpeg -i videos/olano-<demo>-portrait.mp4 -vf "fps=1/3,scale=240:-1,tile=8x2" -frames:v 1 sheet.jpg
ffmpeg -ss 18 -i videos/olano-<demo>-landscape.mp4 -frames:v 1 frame.jpg
```

Look for text outside cards, a spinner or blank frame, wrong date, a caption that does not match
the screen, a table wider than the phone. Check `mix.mjs`'s timings: no voice line overruns its step.
Recording finds real product bugs: fix them in the product (separate PR), never hide them.

## Environment facts that cost time before

- **Docker is installed but not running** in a fresh agent session; one failed `docker info` is not
  a capability check. Start `dockerd` (delete a stale `/var/run/docker.pid` only if `pgrep -x
  dockerd` finds nothing). Docker Hub pulls half-fail behind the proxy; pull from
  `mirror.gcr.io/library/...` and retag.
- **Network allowlist:** a host an MCP server or website needs may be blocked by the session's
  proxy (403 on CONNECT). Ask the owner to add the exact hosts to the environment; do not route
  around it. Known blocked: YouTube (bot wall), checkout.stripe.com, Amazon image CDNs.
- Node tools need `NODE_USE_ENV_PROXY=1` for outbound fetch behind the proxy. Live browser
  containers cannot reach the host proxy, so website videos use the browser in Headless mode.
- Chromium blocks the framed app without `--disable-features=LocalNetworkAccessChecks,BlockInsecurePrivateNetworkRequests`
  (already in `record.mjs`).

## Publishing

Videos are **not committed**. Upload both layouts to a GitHub release on olano-ai/olano named
`demo-videos-N` (never a `v*` tag: that runs the product release workflow; not marked latest), and
link each README row to `releases/download/demo-videos-N/olano-<demo>-<layout>.mp4`. Commit the
sources (`flow`, `teams`, `audio`, README) via a PR. For hand-off, zip the MP4s with a README that
gives the posting order (dated videos first) and the release title and description.
