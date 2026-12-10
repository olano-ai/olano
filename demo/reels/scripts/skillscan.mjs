// Reel `skillscan`: the security scan Olano runs before it installs a skill from a repository.
// The installer and its SkillSpector scan are on main (olano/skills/community.py,
// olano/skills/scan.py). The demo video `skillscan` (demo/flow-skillscan.mjs,
// demo/teams/skillscan.py) shows the run these scenes are taken from; its repository and both
// skills are a test repository made for that demo (demo/assets/skillscan/repo).
// Facts each scene depicts:
//   mascot    the hook, no claim of its own.
//   notice    what the installer does before it copies a skill: SkillSpector reads its
//             instructions and scripts statically (nothing is run), in a throwaway container.
//   notice    what the scan reported for route-sync, the TEST skill with a planted step, in the
//             demo: findings "Credential Access" (high) in SKILL.md and scripts/sync.sh and
//             "External Transmission" (medium), verdict DO_NOT_INSTALL, nothing installed.
//             Labelled as a test skill made for a demo.
//   notice    the clean skill, ride-planner: verdict SAFE, then installed on its own, its folder
//             recording the source, the commit and the scan. Labelled as an example from a demo.
// Captions hidden with `~`: none needed; no card spells the words the caption shows.
export default {
  voice: {
    tempo: 1.0, maxPause: 0.32, start: 0.15,
    text: `Would you let an agent | install a skill | from the internet? |
      Olano reads it first. | Every instruction, | every script, |
      without running | a thing. |
      We planted a bad step | in a test skill: | grab a secret key | and send it away. |
      The scan caught it, | and nothing went in. |
      The clean skill? | Installed, | with its scan on record.`,
  },
  keywords: ['from the internet', 'reads it first', 'without running', 'a test skill', 'caught it', 'Installed'],
  scenes: [
    { at: 'Would you let', scene: 'mascot', orbit: ['lock', 'shield', 'file'] },
    { at: 'Olano reads it first', lead: 0.2, scene: 'notice', icon: 'shield',
      rows: [{ text: 'SKILL.md' }, { text: 'scripts/' }, { text: 'Not executed' }],
      cues: { r0: 'Every instruction', r1: 'every script', r2: 'without running' } },
    { at: 'We planted', lead: 0.2, scene: 'notice', icon: 'key', label: 'Test skill made for a demo',
      rows: [{ text: 'Credential access: high' }, { text: 'Outside transmission' }, { text: 'Do not install' }],
      cues: { r0: 'grab a secret key', r1: 'and send it away', r2: 'The scan caught it' } },
    { at: 'The clean skill', scene: 'notice', icon: 'check', label: 'Example from a demo',
      rows: [{ text: 'ride-planner: safe' }, { text: 'Source and commit saved' }],
      cues: { r0: 'Installed', r1: 'with its scan on record' } },
  ],
  end: { line: 'Every skill checked before it runs.', hold: 2.8 },
};
