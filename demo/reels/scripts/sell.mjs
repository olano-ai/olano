// Reel `sell`: an agent sold by the month. Real feature: the agent's Monetization tab (free trial, a
// Stripe price, Telegram Stars), Stripe keys in the vault, the paywall on Telegram with a real Stripe
// Checkout link, and customer service mode (per-customer memory). Demo videos `monetization` and
// `customers` (demo/README.md); docs/user-guide/feature-guides/subscriptions-and-monetization.md and
// multi-user.md. The plan values are the demo's, labelled as an example. Stars are paid inside a
// Telegram bot, which the plan card says.
export default {
  voice: {
    tempo: 1.06, maxPause: 0.26, start: 0.15,
    text: `Build an AI agent | once. | Charge for it | every month. |
      Open the | Monetization tab. | Set a free trial, | then a price | with Stripe | or Telegram Stars. |
      Your Stripe key | stays in the Vault, | never in the config. |
      Customers chat | on Telegram. | When the trial ends, | the paywall | sends a real | Stripe checkout link. |
      Turn on | customer service mode, | and every customer | gets their own | private memory.`,
  },
  keywords: ['once', 'every month', 'Monetization', 'free trial', 'Telegram Stars', 'Vault', 'paywall', 'checkout', 'private memory'],
  scenes: [
    { at: 'Build an AI agent', scene: 'mascot', tag: 'Paid monthly', orbit: ['card', 'star', 'repeat'], cues: { orbit: 'once', team: 'every month' } },
    { at: 'Open the', scene: 'plan', title: 'Paid subscriptions',
      rows: [
        { icon: 'clock', label: 'Free trial', value: '3 days' },
        { icon: 'card', label: 'Stripe', sub: 'Your Stripe price', value: '$9 / month' },
        { icon: 'star', label: 'Telegram Stars', sub: 'Paid inside your Telegram bot', value: '450 / month' },
      ],
      foot: 'Users will see: $9/month or 450 Stars/month', label: 'Example plan from a demo',
      cues: { r0: 'free trial', r1: 'Stripe', r2: 'Telegram Stars' } },
    { at: 'Your Stripe key', scene: 'vault', agent: 'Lumi',
      secrets: [{ name: 'STRIPE_API_KEY', mask: 'sk_test_••••••••' }, { name: 'STRIPE_WEBHOOK_SECRET', mask: 'whsec_••••••' }],
      config: ['monetization: {', '  trial_days: 3,', '  plan: { stars_amount: 450 },', '}'],
      stamp: 'No keys in here', cues: { config: 'never in the config' } },
    { at: 'Customers chat', scene: 'tgchat', bot: 'Lumi', sub: 'Spanish tutor bot', icon: 'bubble',
      messages: [
        { who: 'user', text: 'Hola! Am I on the free trial?' },
        { who: 'bot', text: 'Yes! Try this one: «Un café con leche, por favor.»' },
        { divider: 'Three days later', cue: 'trial' },
        { who: 'user', text: 'One more lesson?', cue: 'ends' },
        { who: 'bot', text: 'Keep practising with Lumi every day. ($9/month or 450 Stars/month)',
          buttons: ['Subscribe with Stripe', 'Pay with Telegram Stars'], cue: 'paywall' },
      ],
      checkout: { title: 'Stripe Checkout', url: 'checkout.stripe.com/c/pay/cs_test_…', sub: 'Test mode in the demo' },
      cues: { trial: 'When the trial', ends: 'ends', paywall: 'the paywall', checkout: 'Stripe checkout link' } },
    { at: 'Turn on', scene: 'private', tag: 'Customer service mode',
      customers: [{ name: 'Hana', fact: 'Practising café Spanish' }, { name: 'Leo', fact: 'Exam on Friday' }, { name: 'Mia', fact: 'Likes short lessons' }],
      cues: { memory: 'private memory' } },
  ],
  end: { line: 'Sell your agent by the month.', hold: 2.8 },
};
