// Reel `uiux`: an agent installs the UI UX Pro Max skill from Olano's skills catalog and uses it to
// build a real design system. The installer is on main (olano/skills/community.py, tools
// olano_list_repo_skills + olano_install_skill_from_repo, with the security scan in
// olano/skills/scan.py); UI UX Pro Max is an open source project by nextlevelbuilder, not part of
// Olano, and the catalog's skill (olano-ai/skills, commit db24699) is adapted by Olano from it. The
// demo video `uiux` (demo/flow-uiux.mjs, demo/teams/uiux.py) shows the run these scenes are taken
// from.
// Facts each scene depicts:
//   mascot    the hook, no claim of its own.
//   github    nextlevelbuilder/ui-ux-pro-max-skill is the upstream repository named in the
//             skill's NOTICE, MIT. The card's line is the first sentence of the skill's own
//             description in olano-ai/skills at db24699; its language is left out. Named in text
//             only: no third-party logo. "Free": MIT, and the search runs on the agent's machine.
//   approval  olano_install_skill_from_repo is owner-only; in the demo the chat is set to Manual
//             and the install waits on its card. The scan reads the skill before anything is
//             copied.
//   toolrun   a shortened copy of the demo's brief and the three tool calls Bryony makes in the
//             demo (it reads the skill's guide, runs the skill's search script, renders the
//             preview page it wrote), labelled as an example from a demo.
//   terminal  the search command the demo runs (shortened to the script and its mode) and three lines of its real output in
//             that take (each cut to its start).
//   film      four crops of the PNG render_html_image saved in that take, labelled as an example
//             from a demo; `still` drops the play button. The shop is made up.
// Captions hidden with `~`: the card spells the repository, the sticker spells "free", the bubble
// holds the brief, and the phone shows the pictures.
export default {
  voice: {
    tempo: 1.05, maxPause: 0.28, start: 0.15,
    text: `Your agent | can design now. |
      ~UI UX Pro Max | is a library | of design know-how, | ~free. |
      One message | installs it, | once you say yes, | and a scan checks it first. |
      ~Ask for a look: | it searches | real design data, |
      right on | your machine, | ~and writes a design system. |
      Colours, fonts | and contrast checks | land in your chat.`,
  },
  keywords: ['design now', 'design know-how', 'One message', 'say yes', 'scan', 'searches', 'design data', 'your machine', 'your chat'],
  scenes: [
    { at: 'Your agent', scene: 'mascot', orbit: ['code', 'heart', 'check'] },
    { at: 'UI UX Pro Max', scene: 'github', repo: 'nextlevelbuilder/ui-ux-pro-max-skill',
      about: 'UI/UX design intelligence for web, mobile, and desktop.', license: 'MIT', lang: null,
      cues: { free: 'free' } },
    { at: 'One message', lead: 0.3, scene: 'approval', agent: 'AgentFather', role: 'Team admin', avatar: 'users',
      action: 'Install ui-ux-pro-max?', detail: 'MIT, scanned first', detailIcon: 'scale',
      cues: { tap: 'say yes' } },
    { at: 'Ask for a look', lead: 0.2, scene: 'toolrun', agent: 'Bryony', avatar: 'user',
      q: 'Pick a look for our new website. Show me.',
      rows: [{ tool: 'read_file', arg: 'SKILL.md' }, { tool: 'execute', arg: 'search.py --design-system' }, { tool: 'render_html_image', arg: 'preview.html' }],
      label: 'Example from a demo',
      cues: { r0: 'it searches', r1: 'design data' } },
    { at: 'right on', scene: 'terminal', title: 'Bryony', command: 'search.py --design-system',
      lines: [{ text: 'TARGET: Bramblewood Florist', ok: true }, { text: 'Name: Organic Biophilic', ok: true }, { text: 'Design system persisted', ok: true }],
      address: 'MASTER.md',
      cues: { run: 'your machine', up: 'design system' } },
    { at: 'Colours, fonts', scene: 'film', still: true, label: 'Example from a demo',
      frames: ['/assets/uiux-1.jpg', '/assets/uiux-2.jpg', '/assets/uiux-3.jpg', '/assets/uiux-4.jpg'] },
  ],
  end: { line: 'Ask for a look, get a design system.', hold: 2.8 },
};
