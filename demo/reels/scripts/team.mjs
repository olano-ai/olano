// Reel `team`, the series opener: what Olano is, in one breath.
//
// voice.text is what the voice says. A `|` ends a caption phrase (the TTS never sees it): the phrase
// shows whole, two to four words, and the word being spoken is highlighted. The FIRST phrase is the
// hook: it is on screen from the first frame (the cover), so make it the reel's key phrase.
// A phrase that starts with `~` is spoken but NOT captioned: use it whenever the graphic already
// shows those words at that moment (the 24/7 badge, the wordmark, the FREE sticker). A word is never
// on screen twice: either hide the caption, or make the graphic show something complementary.
// keywords: at most one per phrase is drawn in the accent colour (matched case-insensitively,
// ignoring punctuation; multi-word keywords colour the whole span).
// scenes: in order. `at` is a phrase of the voiceover; the scene cuts in as its first word is said
// (searching forward from the previous scene's anchor). `cues` name moments inside the scene the same
// way (searched from the scene's own anchor); the component reads them as absolute times, the camera
// punches in on each one and the sound mix puts a small pop there.
export default {
  voice: {
    text: `This AI team runs your business, | ~24/7. |
      It's open source, | and it's called | ~Olano. |
      Each agent | has a job: | sales, | support, | the books. |
      They talk | to each other, | remember | what matters, | and ask you | before anything risky. |
      Chat with them | from the dashboard, | your phone, | or Telegram. |
      And it's completely | ~free | on GitHub.`,
  },
  keywords: ['AI team', 'open source', 'job', 'sales', 'support', 'books', 'each other', 'remember', 'ask you', 'risky', 'dashboard', 'phone', 'Telegram', 'GitHub'],
  scenes: [
    { at: 'This AI team', scene: 'mascot' },
    { at: 'runs your business', scene: 'business', lead: 0.02, cues: { ring: '24/7' } },
    { at: "It's open source", scene: 'brand', tag: 'MIT licensed', cues: { name: 'Olano' } },
    { at: 'Each agent', scene: 'agents', cues: { sales: 'sales', support: 'support', books: 'books' },
      agents: [
        { name: 'Maya', icon: 'trend' },
        { name: 'Theo', icon: 'headset' },
        { name: 'Iris', icon: 'ledger' },
      ] },
    { at: 'They talk', scene: 'handoff', from: 'Theo', to: 'Iris', message: 'Is order 1042 paid?', reply: 'Paid on Tuesday.',
      cues: { reply: 'each other' } },
    { at: 'remember', scene: 'memory', fact: 'Prefers WhatsApp', facts: ['Ships on Tuesdays', 'VIP: Lena Park'] },
    { at: 'and ask you', scene: 'approval', agent: 'Iris', role: 'Bookkeeper', action: 'Send 40 invoices?', detail: 'Email to 40 customers',
      cues: { tap: 'risky' } },
    { at: 'Chat with them', scene: 'channels', cues: { dashboard: 'dashboard', phone: 'phone', telegram: 'Telegram' } },
    { at: "And it's", scene: 'github', repo: 'olano-ai/olano', about: 'The runtime for a team of AI agents.',
      cues: { free: 'free' } },
  ],
  end: { line: 'Your AI team. Open source.', hold: 2.8 },
};
