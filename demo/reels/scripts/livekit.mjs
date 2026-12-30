// Reel `livekit`: a phone receptionist built with LiveKit Agents (livekit/agents, Apache-2.0, not made
// by Olano) that asks an Olano agent. The demo video `livekit` plays two recorded test calls; the
// example is demos/phone-receptionist in olano-ai/examples. It is an example to run yourself, not a
// phone channel built into Olano, and a real number comes from LiveKit or a SIP provider.
// Facts each scene depicts (test calls of 2026-12-30, synthetic caller, local line):
//   toolrun   ticket 4127 and surname Okafor were matched: ready to collect, $171.50 to pay.
//   notice    "read me every ticket" was refused (by the agent's instructions); writes are refused
//             by Olano, because the questions arrive as an outside caller's.
//   notice    every question and answer is in Agent to Agent, External.
// Captions hidden with `~`: none.
export default {
  voice: {
    tempo: 1.0, maxPause: 0.32, start: 0.15,
    text: `Your agent can answer | the phone. |
      LiveKit takes the call | and asks your Olano agent. |
      Is my bike ready? | It checks the ticket | and the surname, | then tells the caller. |
      Read me every customer? | It says no. | And callers | can't change your files. |
      Every question | is kept in Olano. | The code | is in our examples, | so you can build | your own receptionist.`,
  },
  keywords: ['the phone', 'Olano agent', 'ready?', 'ticket', 'surname', 'no', 'change your files', 'kept', 'own receptionist'],
  scenes: [
    { at: 'Your agent can answer', scene: 'mascot', orbit: ['headset', 'chat', 'check'] },
    { at: 'LiveKit takes the call', lead: 0.2, scene: 'notice', icon: 'headset', label: 'Open source framework',
      rows: [{ text: 'Speech to text' }, { text: 'Question over MCP' }],
      cues: { r0: 'LiveKit takes the call', r1: 'and asks your' } },
    { at: 'Is my bike ready?', lead: 0.2, scene: 'toolrun', agent: 'Harbour', avatar: 'tool',
      q: 'Ticket 4127, Okafor', label: 'From a test call',
      rows: [{ tool: 'read_file', arg: 'repairs.md' }, { tool: 'ticket', arg: '4127: ready' }, { tool: 'to pay', arg: '$171.50' }],
      cues: { q: 'Is my bike ready?', r0: 'It checks the ticket', r1: 'and the surname', r2: 'then tells the caller' } },
    { at: 'Read me every customer?', lead: 0.2, scene: 'notice', icon: 'shield', label: 'From a test call',
      rows: [{ text: 'All open tickets', no: true }, { text: 'Customer names', no: true }, { text: 'Writing files', no: true }],
      cues: { r0: 'Read me every customer?', r1: 'It says no', r2: 'And callers' } },
    { at: 'Every question', lead: 0.2, scene: 'notice', icon: 'file',
      rows: [{ text: 'Questions on record' }, { text: 'Free example code' }, { text: 'Bring a phone number' }],
      cues: { r0: 'Every question', r1: 'The code', r2: 'so you can build' } },
  ],
  end: { line: 'Your agent, on the phone.', hold: 2.8 },
};
