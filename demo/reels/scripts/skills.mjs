// Reel `skills`: an agent installs a community Agent Skill from a GitHub repository.
// NOT YET RELEASED: the feature is on branch claude/funny-planck-qord5b (olano/skills/community.py,
// tools olano_list_repo_skills + olano_install_skill_from_repo). Publish only after it ships.
// Facts each scene depicts:
//   mascot    the hook, no claim of its own.
//   github    mvanhorn/last30days-skill is a real public repository, MIT licensed, Python; it was
//             installed with the tool on 2026-12-09 (olano-prototypes integration-radar/2026-12-09).
//             The repo is named in text only: no third-party logo.
//   approval  olano_install_skill_from_repo is owner-only and always asks a human to approve.
//   notice    the installer reads the repository's license (a non-permissive or missing one is
//             refused unless the owner accepts it), writes the source and commit beside the skill,
//             and installs into the home skills folder that every agent reads.
// Captions hidden with `~`: the sticker spells "free", the card spells the question.
export default {
  voice: {
    tempo: 1.05, maxPause: 0.28, start: 0.15,
    text: `Teach your AI | a new skill, | in one message. |
      Open skills | are all over GitHub, | ~free | to use. |
      Send your agent | the link. |
      It checks | the license, | and asks you | before it installs. |
      Then your whole team | of agents | can use it.`,
  },
  keywords: ['new skill', 'one message', 'Open skills', 'GitHub', 'the link', 'license', 'asks you', 'whole team'],
  scenes: [
    { at: 'Teach your AI', scene: 'mascot', orbit: ['bulb', 'tool', 'link'] },
    { at: 'Open skills', scene: 'github', repo: 'mvanhorn/last30days-skill', about: 'Research any topic from the last 30 days.',
      cues: { free: 'free' } },
    { at: 'It checks', lead: 0.3, scene: 'approval', agent: 'AgentFather', role: 'Team admin', avatar: 'users',
      action: 'Install this skill?', detail: 'MIT, from GitHub', detailIcon: 'scale',
      cues: { tap: 'before it installs' } },
    { at: 'Then your whole team', scene: 'notice', icon: 'check',
      rows: [{ text: 'License checked' }, { text: 'Source recorded' }, { text: 'Shared with every agent' }],
      cues: { r0: 'Then your whole team', r1: 'of agents', r2: 'can use it' } },
  ],
  end: { line: 'New skills, one message away.', hold: 2.8 },
};
