// Reel `local`: Olano is open source and runs on your own laptop.
// Facts each scene depicts:
//   laptop (hero)  the hook: Olano installs on your own machine (docs/user-guide/getting-started.md).
//   clouds         Muse (Meta), Grok Bot (xAI) and dots (OpenAI) are always-on AI agents that run on the
//                  vendor's cloud computer, on models the vendor chooses (the vendors' own pages, Oct to
//                  Nov 2026). Names in plain text, no logos; nothing is said about their quality, price,
//                  safety or data practices.
//   brand          Olano is the same idea (an always-on AI team: scheduler, memory, approvals), not a
//                  feature-for-feature claim. MIT licensed (LICENSE).
//   github         the source is at github.com/olano-ai/olano, MIT License, free.
//   terminal       the one-line Docker install (the real command and the installer's own lines, as in
//                  the install demo, demo/flow-install.mjs); the dashboard opens at localhost:3200.
//   laptop         with a local model through Ollama, no model call leaves your machine (with a cloud
//                  model, prompts go to that provider: the voice says "add a local model" first).
//   datafolder     everything the install keeps is the data directory next to the compose file
//                  (~/olano/data): agents, conversations, skills, config (deploy/self-host).
//   compare        closed source, the vendor's models, the vendor's cloud; Olano: open source, any model
//                  you pick, your machine.
// Captions hidden with `~`: the three product names (their cards spell them) and "Olano" (the wordmark).
export default {
  voice: {
    tempo: 1.06, maxPause: 0.26, start: 0.15,
    text: `Own your AI team. |
      ~Muse, | ~Grok Bot, | ~dots: | always-on agents | in the vendor's cloud, | on the vendor's models. |
      ~Olano | is the same idea: | an AI team | that keeps working. | But it's | open source. |
      One line | installs it | on your laptop. |
      Add a local model, | and nothing | leaves your machine. |
      Your data? | A folder | on your disk. |
      Your source, | your models, | your machine.`,
  },
  keywords: ['Own', 'always-on', 'cloud', 'models', 'same idea', 'keeps working', 'open source', 'One line', 'your laptop', 'local model', 'nothing', 'folder', 'your disk', 'source', 'your models', 'machine'],
  scenes: [
    { at: 'Own your AI team', scene: 'laptop', hero: true, orbit: ['code', 'cpu', 'lock'] },
    { at: 'Muse', scene: 'clouds', lead: 0.02,
      items: [{ name: 'Muse', by: 'Meta' }, { name: 'Grok Bot', by: 'xAI' }, { name: 'dots', by: 'OpenAI' }],
      cues: { n0: 'Muse', n1: 'Grok Bot', n2: 'dots', cloud: "in the vendor's cloud", models: "on the vendor's models" } },
    { at: 'Olano', scene: 'brand', tag: 'MIT licensed', cues: { name: 'Olano' } },
    { at: "But it's", scene: 'github', repo: 'olano-ai/olano', about: 'The runtime for a team of AI agents.', cues: { free: 'open source' } },
    { at: 'One line', scene: 'terminal', title: 'bash',
      command: 'curl -fsSL https://raw.githubusercontent.com/olano-ai/olano/main/install.sh | bash',
      lines: [
        { ok: true, text: 'Files are in /home/you/olano' },
        { text: 'Pulling the images…' },
        { text: 'Starting…' },
      ],
      address: 'localhost:3200', cues: { run: 'installs it', up: 'on your laptop' } },
    { at: 'Add a local model', scene: 'laptop', chip: 'Ollama', cues: { chip: 'local model', fence: 'nothing' } },
    { at: 'Your data', scene: 'datafolder', path: '~/olano/data',
      items: [{ name: 'agents/' }, { name: 'sessions/' }, { name: 'skills/' }, { name: 'config.yaml', file: true }],
      cues: { open: 'A folder' } },
    { at: 'Your source', scene: 'compare',
      rows: [
        { icon: 'code', them: 'Closed', us: 'Open' },
        { icon: 'cpu', them: 'Theirs', us: 'Any' },
        { icon: 'laptop', them: 'Cloud', us: 'Laptop' },
      ],
      cues: { r0: 'Your source', r1: 'your models', r2: 'your machine' } },
  ],
  end: { line: 'Open source. Yours to run.', hold: 2.8 },
};
