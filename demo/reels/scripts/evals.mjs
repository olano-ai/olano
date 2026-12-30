// Reel `evals`, for developers: Olano's agent evals, run by promptfoo (MIT, not made by Olano). The demo
// video `evals` (demo/flow-evals.mjs, demo/teams/evals.py) shows both real runs.
// Facts each scene depicts:
//   notice    the unit tests use a scripted model, so a reworded description passes them (evals/README.md).
//   toolrun   the real run: document cases fail with the short text, then 3 of 3 pass.
//   notice    evals/ is developer tooling in olano-ai/olano; it runs before a release.
// Captions hidden with `~`: none.
export default {
  voice: {
    tempo: 1.0, maxPause: 0.32, start: 0.15,
    text: `Your tests pass. | Your agent is broken. |
      Someone shortened | a tool's description. | The code is fine, | but the agent stopped | reading its documents. |
      So we test the agent. | A real question | to a real model. | The check fails. | Fix the text, | and it passes. |
      Olano runs these | before a release, | with promptfoo, | an open source tool.`,
  },
  keywords: ['broken', 'description', 'stopped', 'the agent', 'fails', 'passes', 'promptfoo'],
  scenes: [
    { at: 'Your tests pass', scene: 'mascot', orbit: ['check', 'code', 'x'] },
    { at: 'Someone shortened', lead: 0.2, scene: 'notice', icon: 'code', label: 'Example from a demo',
      rows: [{ text: '1 line changed' }, { text: 'Unit tests: fine' }, { text: '0 document searches', no: true }],
      cues: { r0: 'Someone shortened', r1: 'The code is fine', r2: 'but the agent stopped' } },
    { at: 'So we test', lead: 0.2, scene: 'toolrun', agent: 'Assay', avatar: 'shield',
      q: 'Did that break anything?', label: 'Example from a demo',
      rows: [{ tool: 'evals', arg: 'failed' }, { tool: 'edit', arg: 'description' }, { tool: 'evals', arg: '3 of 3 pass' }],
      cues: { q: 'So we test the agent', r0: 'The check fails', r1: 'Fix the text', r2: 'and it passes' } },
    { at: 'Olano runs these', lead: 0.2, scene: 'notice', icon: 'check',
      rows: [{ text: 'Answers and tool use' }, { text: 'Open, in our repo' }],
      cues: { r0: 'Olano runs these', r1: 'with promptfoo' } },
  ],
  end: { line: 'Test the agent, not just the code.', hold: 2.8 },
};
