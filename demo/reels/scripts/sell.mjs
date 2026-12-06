// Reel `sell`: an agent sold by the month. Real feature: the agent's Monetization tab (free trial, a
// Stripe price, Telegram Stars), Stripe keys in the vault, the paywall on Telegram with a real Stripe
// Checkout link, and customer service mode (per-customer memory). Demo videos `monetization` and
// `customers` (demo/README.md); docs/user-guide/feature-guides/subscriptions-and-monetization.md and
// multi-user.md. The plan values are the demo's, labelled as an example. Stars are paid inside a
// Telegram bot. The plan rows show amounts only (3 days, $9, 450): the caption names each one.
export default {
  voice: {
    tempo: 1.06, maxPause: 0.26, start: 0.15,
    text: `Build an AI agent once. | Charge for it | every month. |
      Open the | ~Monetization tab. | Set a free trial, | then a price | with Stripe | or Telegram Stars. |
      Your Stripe key | stays in the Vault, | never in the config. |
      Customers chat | on Telegram. | When the trial ends, | the paywall | sends a real | ~Stripe checkout link. |
      Turn on | customer service mode, | and every customer | gets their own | private memory.`,
  },
  keywords: ['once', 'every month', 'free trial', 'Stripe', 'Telegram Stars', 'Vault', 'never', 'Telegram', 'trial ends', 'paywall', 'real', 'customer service mode', 'every customer', 'private memory'],
  scenes: [
    { at: 'Build an AI agent', scene: 'mascot', orbit: ['card', 'star', 'repeat'] },
    { at: 'Open the', scene: 'plan', title: 'Paid subscriptions',
      rows: [
        { icon: 'clock', value: '3 days' },
        { icon: 'card', value: '$9 / month' },
        { icon: 'star', value: '450 / month' },
      ],
      label: 'Example plan from a demo',
      cues: { tab: 'Monetization', r0: 'free trial', r1: 'Stripe', r2: 'Telegram Stars' } },
    { at: 'Your Stripe key', scene: 'vault', agent: 'Lumi', sub: 'secrets',
      secrets: [{ mask: 'sk_test_••••••••' }, { mask: 'whsec_••••••••' }],
      config: ['monetization: {', '  trial_days: 3,', '  plan: { stars_amount: 450 },', '}'],
      stamp: 'No keys in here', cues: { config: 'never in the config' } },
    { at: 'Customers chat', scene: 'tgchat', bot: 'Lumi', sub: 'Spanish tutor bot', icon: 'bubble',
      messages: [
        { who: 'user', text: 'Hola! Can I try a lesson?' },
        { who: 'bot', text: 'Sí! Say this: «Un café con leche, por favor.»' },
        { divider: 'Three days later', cue: 'trial' },
        { who: 'user', text: 'One more lesson?', cue: 'ends' },
        { who: 'bot', text: 'Keep practising every day: $9 a month, or 450 Stars.',
          buttons: ['Subscribe by card', 'Pay with Stars'], cue: 'paywall' },
      ],
      checkout: { title: 'Stripe Checkout', url: 'checkout.stripe.com/c/pay', sub: 'Test mode, demo' },
      cues: { trial: 'When the trial', ends: 'ends', paywall: 'the paywall', checkout: 'Stripe checkout link' } },
    { at: 'Turn on', scene: 'private',
      customers: [{ name: 'Hana', fact: 'Practising café Spanish' }, { name: 'Leo', fact: 'Exam on Friday' }, { name: 'Mia', fact: 'Likes short lessons' }],
      cues: { memory: 'private memory' } },
  ],
  end: { line: 'Sell your agent by the month.', hold: 2.8 },
};
