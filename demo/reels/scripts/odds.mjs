// Reel `odds`: an agent reads prediction markets through public MCP servers.
// Real feature: Kalshi's official MCP server (https://api.elections.kalshi.com/mcp) and pdata's public
// server (https://api.pdata.world/mcp), each added as a custom MCP server with no account; demo videos
// `kalshi` and `markets` (demo/README.md). The values on the cards are the ones those videos captured,
// labelled as an example; the voice says no number. Information only, never a suggestion to trade.
export default {
  voice: {
    text: `Your AI | can now read | prediction markets. |
      Plug in | Kalshi's official | MCP server. | No account | needed. |
      Ask it: | will the Fed | cut rates | in December? |
      You get | the market's odds | in plain words, | with a link | to the market. |
      Add pdata, | and it lines up | Polymarket | and Kalshi, | right where | they disagree. |
      It's information, | not betting advice.`,
  },
  keywords: ['prediction markets', 'No account', 'Fed', 'plain words', 'disagree', 'information'],
  scenes: [
    { at: 'Your AI', scene: 'mascot', tag: 'Prediction markets', orbit: ['percent', 'trend', 'link'], cues: { team: 'prediction markets' } },
    { at: 'Plug in', scene: 'mcp', url: 'api.elections.kalshi.com/mcp', transport: 'HTTP',
      tools: ['search_markets', 'get_event_odds', 'get_market_links'], badge: 'No account',
      cues: { ready: 'MCP server', badge: 'No account' } },
    { at: 'Ask it', scene: 'chat', agent: 'tobi', q: 'What are the odds the Fed cuts rates in December?',
      steps: ['search_markets', 'get_event_odds', 'get_market_links'],
      answer: 'The market puts a December cut, of any size, at about **2%**.',
      link: 'Open this market on Kalshi',
      foot: "These are traders' prices, not a forecast of mine, and they move all day.",
      label: 'Example answer, captured in a demo',
      cues: { answer: "the market's odds", link: 'with a link', foot: 'to the market' } },
    { at: 'Add pdata', scene: 'versus', kicker: 'Same question, two markets',
      question: 'Argentina presidential election, first round: Javier Milei',
      left: { name: 'Polymarket', value: 54 }, right: { name: 'Kalshi', value: 60 }, gap: '6 pts apart',
      label: 'Example from a demo, via pdata',
      cues: { left: 'Polymarket', right: 'Kalshi', gap: 'disagree' } },
    { at: "It's information", scene: 'notice', title: 'Information, not advice', icon: 'shield',
      rows: [{ text: 'Market prices, in plain words' }, { text: 'A link to check the source' }, { text: 'No account, no bets placed' }],
      cues: { r0: "It's information", r1: 'not betting', r2: 'advice' } },
  ],
  end: { line: 'Ask the market, in plain words.', hold: 2.8 },
};
