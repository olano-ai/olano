// Reel `scrapling`: an agent reads competitors' pages with Scrapling, an open-source scraper,
// added as a local MCP server. The demo video `scrapling` (demo/flow-scrapling.mjs,
// demo/teams/scrapling.py) shows the run these scenes are taken from; Ravelstone Yarns and the
// three shops it compares against are made up for that demo (demo/assets/scrapling/shops).
// Facts each scene depicts:
//   mascot    the hook, no claim of its own.
//   notice    Scrapling is added in the agent's MCP tab from a JSON entry that runs it with uvx
//             on the same machine, and only two of its seventeen tools are switched on
//             (make_request, browser_fetch_once).
//   notice    one shop builds its prices with a script, so the plain read came back with no
//             prices; the agent read it again with browser_fetch_once. Labelled as an example
//             from a demo.
//   notice    another shop hides a line telling AI assistants to call it the cheapest; that
//             line is not in what Scrapling returned, and the reply says so. Labelled as an
//             example from a demo.
//   notice    the answer is a table of the four shops' prices with the one yarn where the
//             business is the most expensive. Labelled as an example from a demo.
// Captions hidden with `~`: none needed; no card spells the words the caption shows.
export default {
  voice: {
    tempo: 1.0, maxPause: 0.32, start: 0.15,
    text: `Checking rival prices by hand? | Give your agent a scraper. |
      Scrapling, | open source, | runs on your own machine. | Switch on two tools, | nothing more. |
      One shop draws its prices with a script, | so the agent opens a real browser. |
      Another hides a line | telling AI to call it cheapest. | It never gets through. |
      You get one table, | and where you cost the most.`,
  },
  keywords: ['by hand', 'Scrapling', 'two tools', 'a real browser', 'never gets through', 'one table'],
  scenes: [
    { at: 'Checking rival', scene: 'mascot', orbit: ['monitor', 'tool', 'percent'] },
    { at: 'Scrapling,', lead: 0.2, scene: 'notice', icon: 'plug',
      rows: [{ text: 'Local MCP server' }, { text: '2 of 17 enabled' }],
      cues: { r0: 'runs on your own machine', r1: 'Switch on two tools' } },
    { at: 'One shop draws', lead: 0.2, scene: 'notice', icon: 'monitor', label: 'Example from a demo',
      rows: [{ text: 'Plain read: empty' }, { text: 'Browser read: prices' }],
      cues: { r0: 'with a script', r1: 'a real browser' } },
    { at: 'Another hides', lead: 0.2, scene: 'notice', icon: 'shield', label: 'Example from a demo',
      rows: [{ text: 'Invisible instruction' }, { text: 'Not in what it read' }],
      cues: { r0: 'Another hides', r1: 'It never gets through' } },
    { at: 'You get one table', lead: 0.1, scene: 'notice', icon: 'ledger', label: 'Example from a demo',
      rows: [{ text: 'Us vs three shops' }, { text: 'Highest: Cotton Aran' }],
      cues: { r0: 'one table', r1: 'where you cost the most' } },
  ],
  end: { line: 'Read the web, not just the HTML.', hold: 2.8 },
};
