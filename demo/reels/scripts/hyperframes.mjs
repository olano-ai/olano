// Reel `hyperframes`: an agent installs the HyperFrames skills from Olano's skills catalog and
// renders a real video with them. The installer is on main (olano/skills/community.py, tools
// olano_list_repo_skills + olano_install_skill_from_repo, with the security scan in
// olano/skills/scan.py); HyperFrames is an open source project by HeyGen, not part of Olano, and
// the catalog's two skills (olano-ai/skills, commit db24699) are adapted by Olano from it. The
// demo video `hyperframes` (demo/flow-hyperframes.mjs, demo/teams/hyperframes.py) shows the run
// these scenes are taken from.
// Facts each scene depicts:
//   mascot    the hook, no claim of its own.
//   github    heygen-com/hyperframes is the real public repository of the project, Apache-2.0. The
//             card's line is the project's own description (npm, hyperframes@0.10.30, read
//             2026-12-10); its language is left out. Named in text only: no third-party logo.
//             "Free": the CLI is open source and renders on the agent's own machine.
//   approval  olano_install_skill_from_repo is owner-only; in the demo the chat is set to Manual
//             and the install waits on its card. It installs two skills, hyperframes and
//             hyperframes-cli, and the scan reads each one before anything is copied.
//   toolrun   a shortened copy of the demo's brief and three of the tool calls Rory makes in the
//             demo (it reads the skill's guide, writes the page, runs the check through the
//             skill's launcher, which runs `npx hyperframes`), labelled as an example from a demo.
//   terminal  the render command the launcher runs in the demo and three lines of the CLI's real
//             output from that take; the file name is the demo's.
//   film      four frames of the MP4 that take rendered (extracted with FFmpeg), labelled as an
//             example from a demo. The rink is made up.
// Captions hidden with `~`: the card spells the repository, the sticker spells "free", the bubble
// holds the brief, and the terminal shows the frames.
export default {
  voice: {
    tempo: 1.05, maxPause: 0.28, start: 0.15,
    text: `Your agent | can make videos now. |
      ~HyperFrames | turns a web page | into a video, | ~free. |
      One message | sets it up, | once you say yes, | and a scan checks it first. |
      ~Ask for a promo: | it writes the page, | checks it, |
      then renders it | in a browser, | ~frame by frame. |
      The finished video | lands right in your chat.`,
  },
  keywords: ['make videos', 'web page', 'One message', 'say yes', 'scan', 'writes the page', 'checks it', 'renders it', 'your chat'],
  scenes: [
    { at: 'Your agent', scene: 'mascot', orbit: ['film', 'code', 'play'] },
    { at: 'HyperFrames', scene: 'github', repo: 'heygen-com/hyperframes',
      about: 'Make videos with code and AI agents: write HTML, render MP4.', license: 'Apache-2.0', lang: null,
      cues: { free: 'free' } },
    { at: 'One message', lead: 0.3, scene: 'approval', agent: 'AgentFather', role: 'Team admin', avatar: 'users',
      action: 'Install 2 skills?', detail: 'Apache-2.0, scanned first', detailIcon: 'scale',
      cues: { tap: 'say yes' } },
    { at: 'Ask for a promo', lead: 0.2, scene: 'toolrun', agent: 'Rory', avatar: 'user',
      q: 'A 12-second promo: Friday disco skate, skate hire free.',
      rows: [{ tool: 'read_file', arg: 'SKILL.md' }, { tool: 'write_file', arg: 'index.html' }, { tool: 'execute', arg: 'npx hyperframes check' }],
      label: 'Example from a demo',
      cues: { r0: 'it writes', r1: 'the page', r2: 'checks it' } },
    { at: 'then renders it', scene: 'terminal', title: 'Rory', command: 'npx hyperframes render -o disco-skate.mp4',
      lines: [{ text: 'Streaming frame 360/360', ok: true }, { text: 'Assembling final video', ok: true }, { text: 'Render complete', ok: true }],
      address: 'disco-skate.mp4',
      cues: { run: 'in a browser', up: 'frame by frame' } },
    { at: 'The finished video', scene: 'film', label: 'Example from a demo',
      frames: ['/assets/hyperframes-1.jpg', '/assets/hyperframes-2.jpg', '/assets/hyperframes-3.jpg', '/assets/hyperframes-4.jpg'] },
  ],
  end: { line: 'Ask for a video, get a video.', hold: 2.8 },
};
