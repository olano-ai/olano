// Reel `x402`: an agent pays for one report, after a person accepts the price. x402 is an open
// standard for paying per HTTP request (x402-foundation/x402, Apache-2.0; not part of Olano). The
// example is demos/x402-paid-data in olano-ai/examples; the demo video `x402` (demo/flow-x402.mjs,
// demo/teams/x402.py) shows the run these scenes are taken from. The school and the seller are made up.
// Facts each scene depicts:
//   mascot    the hook, no claim of its own.
//   notice    x402 needs no account or API key with the seller: the price comes in the answer to the
//             request (HTTP 402) and the payment goes with the next one.
//   toolrun   the demo's two check_price calls: the free listing, then the report's price. Neither
//             signs or spends anything.
//   approval  the demo's card for buy_data ($0.02, the seller). The card shows in a chat set to Manual;
//             in the default Auto mode the payment goes through without one, so the voice names Manual.
//   notice    the payment settled in test USDC on Base Sepolia, a public test network; the reply gave
//             the slot from the paid report and the link to the transaction.
// Captions hidden with `~`: none.
export default {
  voice: {
    tempo: 1.0, maxPause: 0.32, start: 0.15,
    text: `Your agent can pay | for one web page. |
      No subscription, | no sign-up. | That's x402, | an open standard. |
      This one plans | kayak lessons. | It reads the free page, | then finds a better report, | for a price. |
      In Manual mode, | it stops there. | You see the cost | and say yes. |
      It pays, | in test money here, | reads the report | picks the slot, | and hands you | the receipt.`,
  },
  keywords: ['one web page', 'x402', 'kayak lessons', 'free page', 'for a price', 'Manual mode', 'say yes', 'test money', 'the receipt'],
  scenes: [
    { at: 'Your agent can pay', scene: 'mascot', orbit: ['card', 'file', 'check'] },
    { at: 'No subscription', lead: 0.2, scene: 'notice', icon: 'card',
      rows: [{ text: 'Monthly plan', no: true }, { text: 'Seller account', no: true }, { text: 'Pay per request' }],
      cues: { r0: 'No subscription', r1: 'no sign-up', r2: "That's x402" } },
    { at: 'This one plans', lead: 0.2, scene: 'toolrun', agent: 'Saltmarsh planner', avatar: 'calendar',
      q: 'Is Saturday good for beginners?', label: 'Example from a demo',
      rows: [{ tool: 'check_price', arg: '/catalog' }, { tool: 'check_price', arg: '/reports' }],
      cues: { q: 'This one plans', r0: 'It reads the free page', r1: 'then finds a better report' } },
    { at: 'In Manual mode', lead: 0.2, scene: 'approval', agent: 'Saltmarsh planner', role: 'Lessons', avatar: 'calendar',
      action: 'Buy for $0.02?', detail: 'Harwick Bay tide report', detailIcon: 'file',
      cues: { tap: 'say yes' } },
    { at: 'It pays', lead: 0.1, scene: 'notice', icon: 'check', label: 'Example from a demo',
      rows: [{ text: '$0.02 on a test network' }, { text: 'Hourly tides and wind' }, { text: 'Best: 10:00 to 12:00' }],
      cues: { r0: 'It pays', r1: 'reads the report', r2: 'picks the slot' } },
  ],
  end: { line: 'You approve the price.', hold: 2.8 },
};
