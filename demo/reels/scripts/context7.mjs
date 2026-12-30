// Reel `context7`: an agent reads current library documentation with Context7 (upstash/context7, an
// open source project by Upstash, not made by Olano) before it writes code. The demo video
// `context7` (demo/flow-context7.mjs, demo/teams/context7.py) shows the run these scenes come from.
// Facts each scene depicts (example mcp/context7 in olano-ai/examples, measured 2026-12-30):
//   notice    mcp 2.x renamed FastMCP to MCPServer; a script written without a lookup stops at the
//             import. The task was picked because the library had changed.
//   toolrun   the two Context7 tools, resolve-library-id and query-docs, then the script is run.
//   notice    Context7 is in Olano's MCP directory and needs no account for public libraries
//             (within its monthly allowance for keyless use).
// Captions hidden with `~`: none.
export default {
  voice: {
    tempo: 1.0, maxPause: 0.32, start: 0.15,
    text: `Your agent writes | outdated code. |
      It learned a library | long ago. | Then a class | got a new name, | and the script | won't start. |
      Context7 | gives your agent | the current docs. | It finds the library, | reads your version, | then writes the code | and runs it. |
      It's in Olano's directory. | Two tools, | no account needed, | so add it | to your agent.`,
  },
  keywords: ['outdated code', 'long ago', 'new name', 'Context7', 'current docs', 'your version', 'runs it', 'no account needed', 'your agent'],
  scenes: [
    { at: 'Your agent writes', scene: 'mascot', orbit: ['code', 'file', 'x'] },
    { at: 'It learned a library', lead: 0.2, scene: 'notice', icon: 'clock', label: 'Example: mcp 2.3.0',
      rows: [{ text: 'It knows: FastMCP', no: true }, { text: 'Now: MCPServer' }, { text: 'Import error', no: true }],
      cues: { r0: 'It learned a library', r1: 'Then a class', r2: 'and the script' } },
    { at: 'Context7', lead: 0.2, scene: 'toolrun', agent: 'Fernwick', avatar: 'code',
      q: 'Write a server on mcp 2.3.0', label: 'Example from a demo',
      rows: [{ tool: 'resolve', arg: 'python-sdk' }, { tool: 'query-docs', arg: 'v2.3.0' }, { tool: 'run', arg: 'server.py' }],
      cues: { q: 'Context7', r0: 'It finds the library', r1: 'reads your version', r2: 'and runs it' } },
    { at: "It's in Olano's directory", lead: 0.2, scene: 'notice', icon: 'check',
      rows: [{ text: 'Search, then Connect' }, { text: 'Find a library' }, { text: 'Read its docs' }],
      cues: { r0: "It's in Olano's directory", r1: 'Two tools', r2: 'no account needed' } },
  ],
  end: { line: 'Code for the version you use.', hold: 2.8 },
};
