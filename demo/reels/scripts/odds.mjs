// Reel `odds`: an agent reads prediction markets through public MCP servers.
// Real feature: Kalshi's official MCP server (https://api.elections.kalshi.com/mcp) and pdata's public
// server (https://api.pdata.world/mcp), each added as a custom MCP server with no account; demo videos
// `kalshi` and `markets` (demo/README.md). The values on the cards are the ones those videos captured,
// labelled as an example; the voice says no number. Information only, never a suggestion to trade.
// Captions hidden with `~` are the ones a graphic spells out at that moment: the badge, the question
// in the chat bubble, the two market names on their cards (see scripts/team.mjs for the rules).
export default {
  voice: {
    text: `Your AI reads prediction markets. |
      Plug in | Kalshi's official | MCP server. | ~No account | ~needed. |
      Ask it: | ~will the Fed | ~cut rates | ~in December? |
      You get | the market's odds | in plain words, | with a link | to check it. |
      Add pdata, | and it lines up | ~Polymarket | ~and Kalshi, | right where | they disagree. |
      It's information, | not betting advice.`,
  },
  keywords: ['prediction markets', 'MCP server', 'Ask it', 'odds', 'plain words', 'link', 'pdata', 'disagree', 'information', 'not betting advice'],
  scenes: [
    { at: 'Your AI', scene: 'mascot', orbit: ['percent', 'trend', 'link'] },
    { at: 'Plug in', scene: 'mcp', title: 'Add a server', url: 'api.elections.kalshi.com/mcp', transport: 'HTTP',
      tools: ['search_markets', 'get_event_odds', 'get_market_links'], badge: 'No account needed',
      cues: { ready: 'MCP server', badge: 'No account' } },
    { at: 'Ask it', scene: 'chat', agent: 'tobi', q: 'What are the odds the Fed cuts rates in December?',
      steps: ['search_markets', 'get_event_odds', 'get_market_links'],
      pre: 'about', big: '2%', bigSub: 'A December cut, of any size',
      link: 'Open on Kalshi',
      foot: "Traders' prices. They move all day.",
      label: 'Example from a demo',
      cues: { q: 'will the Fed', answer: "the market's odds", link: 'with a link', foot: 'to check it' } },
    { at: 'Add pdata', scene: 'versus', kicker: 'Same question, two markets',
      question: 'Argentina presidential election, first round: Javier Milei',
      left: { name: 'Polymarket', value: 54 }, right: { name: 'Kalshi', value: 60 }, gap: '6 pts apart',
      label: 'Example from a demo',
      cues: { left: 'Polymarket', right: 'and Kalshi', gap: 'disagree' } },
    { at: "It's information", scene: 'notice', icon: 'shield',
      rows: [{ text: 'Prices set by traders' }, { text: 'A source to check' }, { text: 'No bets placed' }],
      cues: { r0: "It's information", r1: 'not betting', r2: 'advice' } },
  ],
  end: { line: 'Ask the market, in plain words.', hold: 2.8 },
};
