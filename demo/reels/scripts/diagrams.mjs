// Reel `diagrams`: an agent draws a diagram and sends it as an image.
// Facts each scene depicts:
//   mascot    the hook, no claim of its own.
//   chat      the question a person types. No answer value is claimed.
//   diagram   with the community `diagram-design` Agent Skill (cathrynlavery/diagram-design, MIT, not
//             bundled with Olano) in the home skills folder, an agent writes one HTML file and the
//             built-in render_html_image tool turns it into a PNG. Run for real on 2026-12-09
//             (olano-ai/examples integrations/diagram-design). The boxes are an illustration of
//             that sample's content, not a screenshot. The skill is named in text only.
//   channels  a file an agent names in its reply shows inline in the dashboard and the phone app
//             and is attached on a messenger (docs/user-guide: hand-off rule, media in chat).
//   notice    Olano loads Agent Skills as they are; rendering is local (bundled browser, no API
//             key); the skill is MIT licensed.
// Captions hidden with `~`: the stamp spells "image", the scene shows the three surfaces.
export default {
  voice: {
    tempo: 1.05, maxPause: 0.28, start: 0.15,
    text: `Your AI can draw | diagrams now. |
      Add one | open skill. |
      Ask for | an architecture, | a flowchart, | an org chart. |
      It draws it, | and sends you | ~an image. |
      In the dashboard, | on your phone, | or in Telegram. |
      No design tool. | No extra key.`,
  },
  keywords: ['draw', 'diagrams', 'open skill', 'architecture', 'flowchart', 'org chart', 'draws it', 'dashboard', 'phone', 'Telegram', 'No design tool', 'No extra key'],
  scenes: [
    { at: 'Your AI can draw', scene: 'mascot', orbit: ['org', 'cube', 'file'] },
    { at: 'Add one', scene: 'github', repo: 'cathrynlavery/diagram-design', about: 'An Agent Skill that draws 54 kinds of diagram.', lang: 'HTML',
      cues: { free: 'open skill' } },
    { at: 'Ask for', scene: 'diagram', file: 'how-a-reply-is-made', stamp: 'PNG',
      nodes: [{ label: 'Person', icon: 'user' }, { label: 'Agent', icon: 'cpu' }, { label: 'Tools', icon: 'tool' }, { label: 'Memory', icon: 'disk' }],
      cues: { n0: 'Ask for', n1: 'an architecture', n2: 'a flowchart', n3: 'an org chart', stamp: 'an image' } },
    { at: 'In the dashboard', scene: 'channels', cues: { dashboard: 'dashboard', phone: 'phone', telegram: 'Telegram' } },
    { at: 'No design tool', scene: 'notice', icon: 'check',
      rows: [{ text: 'Rendered on your box' }, { text: 'MIT licensed skill' }, { text: 'Works with any agent' }],
      cues: { r0: 'No design tool', r1: 'No extra', r2: 'key' } },
  ],
  end: { line: 'Ask for a diagram. Get an image.', hold: 2.8 },
};
