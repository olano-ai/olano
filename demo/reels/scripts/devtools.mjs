// Reel `devtools`: an agent finds and fixes a slow, broken page with Chrome DevTools MCP
// (ChromeDevTools/chrome-devtools-mcp, by Google's Chrome DevTools team, not made by Olano). The demo
// video `devtools` (demo/flow-devtools.mjs, demo/teams/devtools.py) shows the run.
// Facts each scene depicts (example mcp/chrome-devtools in olano-ai/examples, 2026-12-30):
//   notice    the made-up kayak page: main image after 3,125 ms, 7 of 12 trips, one console error.
//   toolrun   performance_start_trace, list_console_messages, then the edits.
//   notice    379 ms, 12 of 12 trips, no console errors, from the second trace.
//   notice    self-hosted Olano, with Chrome on the same machine; not an Olano Cloud feature.
// Captions hidden with `~`: none.
export default {
  voice: {
    tempo: 1.0, maxPause: 0.32, start: 0.15,
    text: `Your agent can open | Chrome DevTools. |
      This page is slow, | and trips | are missing. |
      So the agent | records a trace, | reads the console, | finds both causes, | and fixes the code. |
      Then it measures again. | The image is fast, | the trips are back, | and there are | no errors. |
      It runs with Olano | on your own machine, | in a real browser | you can check yourself.`,
  },
  keywords: ['Chrome DevTools', 'slow', 'a trace', 'the console', 'both causes', 'measures again', 'fast', 'no errors', 'your own machine'],
  scenes: [
    { at: 'Your agent can open', scene: 'mascot', orbit: ['code', 'monitor', 'check'] },
    { at: 'This page is slow', lead: 0.2, scene: 'notice', icon: 'clock', label: 'Example from a demo',
      rows: [{ text: 'Image: 3,125 ms', no: true }, { text: 'Trips: 7 of 12', no: true }],
      cues: { r0: 'This page is slow', r1: 'and trips' } },
    { at: 'So the agent', lead: 0.2, scene: 'toolrun', agent: 'Wrenfield', avatar: 'code',
      q: 'Why is our page slow?', label: 'Example from a demo',
      rows: [{ tool: 'trace', arg: 'home page' }, { tool: 'console', arg: '1 error' }, { tool: 'edit', arg: 'app.js' }],
      cues: { q: 'So the agent', r0: 'records a trace', r1: 'reads the console', r2: 'and fixes the code' } },
    { at: 'Then it measures again', lead: 0.2, scene: 'notice', icon: 'check', label: 'Example from a demo',
      rows: [{ text: 'Image: 379 ms' }, { text: 'Trips: 12 of 12' }, { text: 'Console: clean' }],
      cues: { r0: 'Then it measures again', r1: 'the trips are back', r2: 'and there are' } },
    { at: 'It runs with Olano', lead: 0.2, scene: 'notice', icon: 'code',
      rows: [{ text: 'Self-hosted Olano' }, { text: 'Chrome + Node.js' }, { text: 'No account or key' }],
      cues: { r0: 'It runs with Olano', r1: 'on your own machine', r2: 'in a real browser' } },
  ],
  end: { line: 'Measure. Fix. Measure again.', hold: 2.8 },
};
