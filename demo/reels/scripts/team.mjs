// Reel `team`, the series opener: what Olano is, in one breath.
//
// voice.text is what the voice says. A `|` ends a caption phrase (the TTS never sees it): each phrase
// fills the caption band word by word and is replaced by the next one.
// keywords: at most one per phrase is boxed in the accent colour (matched case-insensitively,
// ignoring punctuation; multi-word keywords box the whole span).
// scenes: in order. `at` is a phrase of the voiceover; the scene cuts in as its first word is said
// (searching forward from the previous scene's anchor). `cues` name moments inside the scene the same
// way (searched from the scene's own anchor); the component reads them as absolute times.
export default {
  voice: {
    text: `Someone built | an open-source | AI team | that runs your business, | 24/7. |
      It's called | Olano. |
      Each agent | has a job: | sales, | support, | the books. |
      They talk | to each other, | remember | what matters, | and ask you | before anything risky. |
      Chat with them | from the dashboard, | your phone, | or Telegram. |
      And it's completely | free | on GitHub.`,
  },
  keywords: ['open-source', '24/7', 'Olano', 'job', 'each other', 'remember', 'ask you', 'phone', 'free'],
  scenes: [
    { at: 'Someone built', scene: 'mascot', tag: 'AI team', cues: { team: 'AI team' } },
    { at: 'that runs your business', scene: 'business', cues: { ring: '24/7' } },
    { at: "It's called", scene: 'brand', cues: { name: 'Olano' } },
    { at: 'Each agent', scene: 'agents', cues: { sales: 'sales', support: 'support', books: 'books' },
      agents: [
        { name: 'Maya', role: 'Sales', icon: 'trend' },
        { name: 'Theo', role: 'Support', icon: 'headset' },
        { name: 'Iris', role: 'Bookkeeper', icon: 'ledger' },
      ] },
    { at: 'They talk', scene: 'handoff', from: 'Theo', to: 'Iris', message: 'Is order 1042 paid?', reply: 'Paid on Tuesday.',
      cues: { reply: 'each other' } },
    { at: 'remember', scene: 'memory', fact: 'Prefers WhatsApp', facts: ['Ships on Tuesdays', 'VIP customer: Lena Park'] },
    { at: 'and ask you', scene: 'approval', agent: 'Iris', role: 'Bookkeeper', action: 'Send 40 invoices?', detail: 'Email to 40 customers',
      cues: { tap: 'risky' } },
    { at: 'Chat with them', scene: 'channels', cues: { dashboard: 'dashboard', phone: 'phone', telegram: 'Telegram' } },
    { at: "And it's", scene: 'github', repo: 'olano-ai/olano', about: 'The open-source runtime for a team of AI agents.',
      cues: { free: 'free', github: 'GitHub' } },
  ],
  end: { line: 'Your AI team. Open source.', hold: 2.8 },
};
