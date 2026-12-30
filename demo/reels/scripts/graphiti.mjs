// Reel `graphiti`: an agent answers what was true at a past date with Graphiti (getzep/graphiti,
// Apache-2.0, by Zep, not made by Olano). The demo video `graphiti` (demo/flow-graphiti.mjs,
// demo/teams/graphiti.py) shows the run; the example is mcp/graphiti in olano-ai/examples.
// Facts each scene depicts:
//   notice    a made-up customer's fee: $1,200 from March 2025, $1,650 from October 2025, $1,540 from
//             July 2026; the replaced ones are kept with an end date.
//   toolrun   search_memory_facts, then the two invoices' own fees.
//   notice    self-hosted: Graphiti runs in Docker, needs an OpenAI key, and has no password.
// Captions hidden with `~`: none.
export default {
  voice: {
    tempo: 1.0, maxPause: 0.32, start: 0.15,
    text: `Your agent forgets | when things changed. |
      A customer | disputes an old invoice. | The fee has changed | twice since then. |
      Graphiti keeps | a date on every fact. | The old fee stays, | with an end date. |
      So ask your agent | what applied in August, | and what applied in January, | and it finds both. |
      It's open source, | it runs on your machine, | and it works | with Olano agents.`,
  },
  keywords: ['when things changed', 'old invoice', 'twice', 'every fact', 'end date', 'August', 'January', 'open source', 'Olano agents'],
  scenes: [
    { at: 'Your agent forgets', scene: 'mascot', orbit: ['clock', 'file', 'x'] },
    { at: 'A customer', lead: 0.2, scene: 'notice', icon: 'ledger', label: 'Example from a demo',
      rows: [{ text: 'Invoice disputed', no: true }, { text: 'Which fee applied?' }],
      cues: { r0: 'A customer', r1: 'The fee has changed' } },
    { at: 'Graphiti keeps', lead: 0.2, scene: 'notice', icon: 'clock', label: 'Example from a demo',
      rows: [{ text: 'Mar 2025: $1,200' }, { text: 'Oct 2025: $1,650' }, { text: 'Jul 2026: $1,540' }],
      cues: { r0: 'Graphiti keeps', r1: 'a date on every fact', r2: 'The old fee stays' } },
    { at: 'So ask your agent', lead: 0.2, scene: 'toolrun', agent: 'Rowan', avatar: 'ledger',
      q: 'Which fee applied?', label: 'Example from a demo',
      rows: [{ tool: 'search', arg: 'monthly fee' }, { tool: 'Aug 2025', arg: '$1,200' }, { tool: 'Jan 2026', arg: '$1,650' }],
      cues: { q: 'So ask your agent', r0: 'what applied in August', r1: 'and what applied in January', r2: 'and it finds both' } },
    { at: "It's open source", lead: 0.2, scene: 'notice', icon: 'check',
      rows: [{ text: 'Graphiti, by Zep' }, { text: 'Docker + a model key' }, { text: 'Add it on the MCP tab' }],
      cues: { r0: "It's open source", r1: 'it runs on your machine', r2: 'and it works' } },
  ],
  end: { line: 'What was true, and when.', hold: 2.8 },
};
