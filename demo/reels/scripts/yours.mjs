// Reel `yours`: each person on a team gets an agent of their own. Real features: Admin, Invite a
// teammate (a single-use link), Agent access (the agent's owner), the org chart (people and the agents
// they own), talk_to_agent between agents on a person's behalf, and a member's own view (only the
// agents granted, no admin pages). Demo video `seats` (Brightmoor Architects: Nadia, Tom, Ines; orla,
// tilde, cobb) and docs/user-guide/feature-guides/multi-user.md.
// The invite card's title is the first caption of its scene, so that caption is hidden (`~`).
export default {
  voice: {
    tempo: 1.06, maxPause: 0.26, start: 0.15,
    text: `Everyone gets their own AI agent. |
      ~Invite a teammate | with one link. |
      Give her a seat: | she owns | her own agent. |
      The org chart | shows every person | and the agent | they own. |
      Her agent | can ask | a colleague's agent | for help, | and bring the answer | back to her. |
      And she only sees | what's hers.`,
  },
  keywords: ['their own', 'one link', 'seat', 'she owns', 'org chart', 'every person', 'they own', 'can ask', "colleague's", 'help', 'back to her', 'only sees', 'hers'],
  scenes: [
    { at: 'Everyone gets', scene: 'pairs',
      pairs: [
        { person: { name: 'Nadia', role: 'Admin' }, agent: { name: 'orla', role: 'Practice lead', icon: 'org' } },
        { person: { name: 'Tom', role: 'Architect' }, agent: { name: 'tilde', role: 'Design', icon: 'sliders' } },
        { person: { name: 'Ines', role: 'Cost planner' }, agent: { name: 'cobb', role: 'Cost planning', icon: 'ledger' } },
      ],
      cues: { p0: 'gets', p1: 'their own', p2: 'AI agent' } },
    { at: 'Invite a teammate', scene: 'invite', title: 'Invite a teammate', email: 'ines@brightmoor.example', button: 'Send', ready: 'Ready',
      link: 'Single use. She sets her password.', cues: { link: 'one link' } },
    { at: 'Give her a seat', scene: 'seat', title: 'Access',
      rows: [
        { agent: 'orla', role: 'Practice lead', icon: 'org', owner: 'Nadia' },
        { agent: 'tilde', role: 'Design', icon: 'sliders', owner: 'Tom' },
        { agent: 'cobb', role: 'Cost planning', icon: 'ledger', owner: 'Ines', pending: true },
      ],
      cues: { seat: 'she owns' } },
    { at: 'The org chart', scene: 'orgchart',
      people: [{ name: 'Nadia', role: 'Admin' }, { name: 'Tom', role: 'Member' }, { name: 'Ines', role: 'Member' }],
      agents: [{ name: 'orla', role: 'Practice lead', icon: 'org' }, { name: 'tilde', role: 'Design', icon: 'sliders' }, { name: 'cobb', role: 'Cost planning', icon: 'ledger' }],
      cues: { links: 'and the agent' } },
    { at: 'Her agent', scene: 'relay',
      person: { name: 'Ines', role: 'Cost planner' },
      from: { name: 'cobb', role: 'Cost planning', icon: 'ledger' }, to: { name: 'tilde', role: "Tom's", icon: 'sliders' },
      m1: 'Cost the Fenwick extension', m2: 'Floor area, plan rev C?', m3: '42 m²', m4: 'Estimate saved',
      cues: { ask: "a colleague's agent", reply: 'for help', back: 'back to her' } },
    { at: 'And she only sees', scene: 'onlymine',
      views: [
        { name: 'Ines', agent: 'cobb', icon: 'ledger', note: 'No admin pages' },
        { name: 'Tom', agent: 'tilde', icon: 'sliders', note: 'No admin pages' },
      ],
      cues: { only: 'only sees' } },
  ],
  end: { line: 'Each person, their own agent.', hold: 2.8 },
};
