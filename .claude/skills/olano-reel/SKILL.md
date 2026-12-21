---
name: olano-reel
description: Make a short viral explainer reel for Olano (9:16, 18 to 30 s, motion graphics with word-by-word karaoke captions and a punchy voiceover, no screen recording, no presenter) with the reel engine in the olano-ai/olano repo's demo/reels/ folder. Use when asked for a reel, TikTok, Instagram Reel, YouTube Short, X video, "something viral" or a social clip about Olano or one of its features. For a full dashboard walkthrough in landscape and portrait, use the olano-demo-video skill instead.
---

# Olano reels

Fast creator-style reels: one hook sentence said in the first two seconds, then 4 to 6 quick beats,
each a bold animated card depicting a real Olano feature, with big karaoke captions and light sound
effects. Rendered frame by frame from HTML, so the result never stutters and any reel rebuilds in
about a minute with no API calls once its voice exists.

The engine lives in this repo's `demo/reels/`.

```
scripts/<id>.mjs ─► make.mjs ─► voice (gpt-4o-mini-tts) ─► words (whisper-1, aligned to the script)
                              ─► reel.html + components.js, window.seek(t) per frame, Playwright, 30 fps
                              ─► ffmpeg: pauses trimmed, -14 LUFS, sfx mixed ─► out/olano-reel-<id>.mp4
```

## Commands

```bash
node demo/reels/make.mjs <id>                 # build (makes the voice only if the text changed)
node demo/reels/make.mjs <id> --sheet         # plus out/olano-reel-<id>-sheet.jpg (2 fps contact sheet)
node demo/reels/make.mjs <id> --stills 1.2,5  # full-size PNGs of those moments
node demo/reels/make.mjs <id> --audio         # remix sound only
node demo/reels/make.mjs <id> --no-sfx        # (or SFX=0) no whoosh/pop
```

`audio/<id>/` (voice, word timings) is committed; `.work/` and `out/` are gitignored. A new voice
take plus transcription costs well under a cent. Fonts (Poppins, JetBrains Mono) install into
`.work/` on first run; the build fails if a weight did not load.

## Writing a reel (scripts/<id>.mjs)

Copy `scripts/team.mjs`; its header documents the format:

- `voice.text`: what is said. `|` ends a caption phrase (2 to 4 words). The **first phrase is the
  hook and the cover**: it is on screen from frame one, so make it the reel's key phrase.
  A phrase starting with `~` is spoken but **not captioned**: use it whenever the graphic already
  shows those words.
- `keywords`: at most one per phrase is drawn in orange.
- `scenes`: each `at` a phrase of the voice (the scene cuts in on its first word), `scene` a
  component from `components.js`, `cues` named moments inside it (each gets a camera punch and a
  pop). A new kind of graphic is one new component.
- `end`: the end card line and hold (logo, "olano.ai", "github.com/olano-ai/olano").
- Put a header comment listing the real feature each scene depicts and where it was verified.

## Landscape, silent films (feature announcements)

`scripts/google.mjs` is the model: `format: 'landscape'` (1920x1080) and `silent: true` (no voice, no
captions, no end card). With no spoken words to anchor to, the script is an explicit timeline:
`duration`, each scene's `t` in seconds, and cues in seconds from the scene's start. The scenes live
in `components-film.js`, are drawn in video pixels and move their own camera (`camera(world, keys)`,
`pointer(world, keys, clicks)`): logo pair intro, a stylised dashboard page with a push-in and a
click, a connect panel, a service grid, a control row, an outro. Sound is silence plus a quiet pop on
every cue named `click*` (`--no-sfx` for none). The truth rules below apply unchanged: the UI text is
the product's own, and third-party services are named in text with neutral glyphs, never their logos.

## The style (what the owner approved; keep it)

- Dark, warm background with moving orange glows; **one accent: Olano orange `#ff6a3d`**.
- **The real olano.ai logo** (`assets/logo-mark.svg`, the octagon network with node dots) in orange
  on a **white rounded tile**, everywhere. Wordmark "olano.ai" in Poppins Medium with ".ai" orange.
  Never the dashboard favicon or a dark tile.
- **Captions:** Poppins ExtraBold, large, the spoken word on a solid orange highlight with dark
  text, key word orange; white words with a dark shadow. **No outlined boxes, no corner dots, no
  thin glowing frames** (the owner rejected those).
- **No word on screen twice:** if a graphic shows a word (24/7, the wordmark, FREE, a name, a card
  title), hide that caption with `~` or make the graphic show something complementary.
- Big bold cards, nothing under ~28px at 1080 wide; whip transitions, punch-ins, a progress bar.
- **Safe zones:** content within x 70 to 940, graphics y about 235 to 1255, captions about 1260 to
  1500; keep clear of the top ~220px and bottom ~420px (platform UI) and the right ~140px.
- **No presenter or avatar.** No third-party logos: name services in text only (Kalshi, Stripe,
  Telegram, Muse, Grok Bot, dots).

## Truth rules

- Every claim must be true of Olano: check `docs/user-guide/` and the demo videos before writing.
  Verify competitor facts from their own pages; compare only on facts (where it runs, whose
  models, open or closed source), never quality, price or safety.
- The voice never states live numbers; cards may show real values captured in a demo, labelled
  "example from a demo".
- Odds and health reels end on "information, not betting advice" / "not dietary advice".
- Careful phrasings that are true: "pair it with a local model and nothing leaves your machine"
  (not "fully local" alone); data lives in `~/olano/data` for the one-line install.
- Never use the em dash character anywhere (repo rule).

## Check every reel (never ship unseen)

Render with `--sheet`, read the contact sheet and at least 8 full-size stills: no caption/graphic
duplicate, no tiny or dim text, nothing in the safe zones, no empty beat longer than about a
second, the first frame works as a cover, the hook lands within 2 s.

## Hand-off

Zip the MP4s (`out/olano-reel-*.mp4`) for the owner. Offer a post per platform: X (two or three
hashtags, link to github.com/olano-ai/olano), Instagram (hook first line, checklist, "link in bio",
10 to 15 hashtags), TikTok (short caption, hashtags). Commit scripts, components and `audio/<id>/`
via a PR to olano-ai/olano.
