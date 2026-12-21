// Film `google`: connecting Google to Olano. Landscape 1920x1080, silent (no voice, no captions): a
// feature announcement in the form of a short product animation. Build:
//
//   node demo/reels/make.mjs google --sheet       -> out/olano-reel-google.mp4 (+ contact sheet)
//   node demo/reels/make.mjs google --no-sfx      -> fully silent (by default: a quiet pop on each click)
//
// A silent film has no spoken words to anchor to, so it is placed on an explicit timeline:
// `duration` is the length in seconds, each scene has `t` (its start) and its cues are seconds from
// that start. The scenes are in components-film.js and move their own camera.
//
// What is shown, and where each fact was verified:
// - Five Google services, one connection: Gmail, Calendar, Drive, Docs, Sheets
//   (olano/tools/google_tools.py: module docstring and _SCOPES; 10 + 9 + 8 + 5 + 17 = 49 tools; the
//   card text "Gmail, Google Calendar, Drive, Docs, and Sheets for reading, sending, and managing
//   content." is svc.google.desc in olano/dashboard_2.0/src/views/connections/strings.ts).
// - Connections has one card per service with a status badge, the tools it brings, Connect and Setup
//   guide; the tools turn green once connected; System (shared) and Per agent scopes
//   (docs/user-guide/dashboard/connections.md; the page as recorded in demo/videos/olano-connect-landscape.mp4).
// - You approve on Google's own consent screen in your browser, through Olano's app on Olano Cloud or
//   your own OAuth app when self-hosted ("Waiting for you to approve in the browser…", "Connected
//   successfully!" are panel.awaiting / panel.connected in the same strings.ts; connections.md and
//   docs/user-guide/feature-guides/mcp-servers.md for which install gets which method).
// - "Ask before write actions" is the switch in the agent's Oversight card (ov.askWrite in
//   olano/dashboard_2.0/src/views/agents/strings.ts, security.hitl_write_tools). Its hint names sending
//   email, creating calendar events and uploading to Drive; gmail_send, calendar_create_event and
//   drive_upload are in the write_external approval category (olano/security/hitl_policy.py), reads are
//   in no category (docs/user-guide/feature-guides/human-in-the-loop.md).
// - "Open source": MIT, LICENSE. "Tokens are stored only on your deployment": official.intro in the
//   connections strings.ts and connections.md.
// No Google or other third-party logo is used: services are named in text with neutral glyphs.
export default {
  format: 'landscape',
  silent: true,
  duration: 22,
  scenes: [
    { t: 0, scene: 'pairintro', headline: 'Connect Google to your AI team', sub: 'Gmail, Calendar, Drive, Docs and Sheets. One sign-in.',
      cues: { join: 0.95, headline: 1.45, sub: 1.95 } },
    { t: 3.3, scene: 'connectpage', cues: { click: 2.5, modal: 2.95, click2: 5.0, done: 6.3 } },
    { t: 10.6, scene: 'googletools', cues: { on: 0.6, control: 3.0, click: 4.3, approval: 4.85, pullback: 6.3 } },
    { t: 18.3, scene: 'pairoutro', line: 'Open source. Tokens are stored only on your deployment.', url: 'github.com/olano-ai/olano' },
  ],
};
