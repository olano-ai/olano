// Reel `seo`: community SEO skills installed from GitHub, scanned first, then used on a real site.
// The installer and its SkillSpector scan are on main (olano/skills/community.py,
// olano/skills/scan.py); claude-seo is a community project (AgriciDaniel/claude-seo), not part of
// Olano. The demo video `claudeseo` (demo/flow-claudeseo.mjs, demo/teams/claudeseo.py) shows the
// run these scenes are taken from.
// Facts each scene depicts:
//   mascot    the hook, no claim of its own.
//   github    AgriciDaniel/claude-seo is a real public repository, MIT (the license field of its
//             SKILL.md files, v2.7.1). The card's line is shortened from the `seo` skill's own
//             description. Named in text only: no third-party logo. "Free": MIT, and the audit
//             runs on the agent's own machine.
//   notice    what the installer does before it copies a skill: SkillSpector scans it (static, no
//             code is run) and the folder records the source and the exact commit. In the demo all
//             three skills came back with the verdict shown there.
//   toolrun   a shortened copy of the demo's brief and three of the tool calls Linden makes (it
//             reads the seo-audit skill, then fetches every page and every link with curl),
//             labelled as an example from a demo.
//   notice    the three fixes the demo's audit reported from the commands' output (a link to a page
//             that returns 404, a hero image of several megabytes, a page with no meta
//             description), labelled as an example from a demo. The shop is made up.
//   notice    the weekly task the demo booked with scheduler_create (named Weekly SEO audit, cron
//             0 8 * * 1, Europe/London), labelled as an example from a demo.
// Captions hidden with `~`: the card spells the repository and the sticker spells "free".
export default {
  voice: {
    tempo: 1.0, maxPause: 0.32, start: 0.15,
    text: `Your website, | audited by an agent. |
      ~claude-seo | is a | ~free | set of SEO skills. |
      One message | installs them, | and each one | is checked first. |
      Ask for an audit: | it fetches | every page | and link, |
      then tells you | what to fix first. |
      One more message | and it checks again | every Monday.`,
  },
  keywords: ['audited', 'SEO skills', 'One message', 'checked first', 'an audit', 'every page', 'what to fix', 'every Monday'],
  scenes: [
    { at: 'Your website', scene: 'mascot', orbit: ['link', 'check', 'tool'] },
    { at: 'claude-seo', scene: 'github', repo: 'AgriciDaniel/claude-seo',
      about: 'SEO analysis for any website: audits, technical SEO, images, schema.', license: 'MIT', lang: null,
      cues: { free: 'free' } },
    { at: 'One message', lead: 0.2, scene: 'notice', icon: 'shield',
      rows: [{ text: 'Scanned by SkillSpector' }, { text: 'Source and commit saved' }, { text: 'Then copied in' }],
      cues: { r0: 'installs them', r1: 'and each one', r2: 'is checked first' } },
    { at: 'Ask for an audit', lead: 0.2, scene: 'toolrun', agent: 'Linden', avatar: 'user',
      q: 'Audit our site and send me the top fixes.',
      rows: [{ tool: 'read_file', arg: 'seo-audit/SKILL.md' }, { tool: 'execute', arg: 'curl each page' }, { tool: 'execute', arg: 'curl each link' }],
      label: 'Example from a demo',
      cues: { r0: 'it fetches', r1: 'every page', r2: 'and link' } },
    { at: 'then tells you', scene: 'notice', icon: 'tool', label: 'Example from a demo',
      rows: [{ text: 'A broken link' }, { text: 'A heavy hero image' }, { text: 'No meta description' }],
      cues: { r0: 'then tells you', r1: 'what to fix', r2: 'first' } },
    { at: 'One more message', scene: 'notice', icon: 'check', label: 'Example from a demo',
      rows: [{ text: 'Weekly SEO audit' }, { text: '8:00, UK time' }],
      cues: { r0: 'and it checks again', r1: 'every Monday' } },
  ],
  end: { line: 'Skills you can check, doing real work.', hold: 2.8 },
};
