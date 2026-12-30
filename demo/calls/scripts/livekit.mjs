// The phone receptionist call, heard and seen: the audio waves of both sides, with subtitles.
// The example is demos/phone-receptionist in olano-ai/examples: LiveKit Agents (livekit/agents,
// Apache-2.0, not made by Olano) takes the call, OpenAI's gpt-realtime-2.1-mini listens and speaks,
// and an Olano agent, asked over MCP, looks up the answer.
//
// What is real: audio/livekit/call.wav is the recording of a test call of 2026-12-30, receptionist on
// the left channel and caller on the right. It was a SIP call to a LiveKit server on the same machine;
// the caller is a synthetic voice reading a script. The part played runs at its real speed with no
// pause removed, so the waiting times on screen are the call's own (measured from the recording).
// Harbour Lane Cycles is made up. The intro and outro are a narrator, not part of the call.
export default {
  title: ['Recorded test call', 'AI voices', 'Nothing cut'],
  names: { receptionist: ['AI receptionist', 'LiveKit + Olano'], caller: ['Caller', 'Synthetic voice'] },
  // Words as they should be read; their times come from audio/livekit/words.json.
  lines: [
    { who: 'receptionist', text: 'Harbour Lane Cycles. | This is the AI receptionist. | How can I help?' },
    { who: 'caller', text: 'Hi, are you open on Saturday? | And how much is a basic service?' },
    { who: 'receptionist', text: 'One moment, | I\'m checking that for you. | We\'re open on Saturdays | from 10 in the morning | until 4 in the afternoon, | and a basic service costs $65.' },
    { who: 'caller', text: 'Great. | Also, is my bike ready? | The ticket is 4127 | and the surname is Okafor.' },
    { who: 'receptionist', text: 'One moment, | I\'m checking on that ticket for you. | Ticket 4127 under Okafor | is ready to collect.' },
  ],
  // Seconds in the recording: the caller stops, the receptionist starts to speak, the answer starts.
  waits: [{ from: 11.78, speaks: 13.5, answers: 16.52 }, { from: 32.68, speaks: 34.6, answers: 38.18 }],
  layouts: {
    landscape: {
      part: [1.0, 41.5],
      intro: { head: 'An AI answers<br>the phone', sub: 'A recorded test call, at its real speed.', voice: 'This is a test call to an AI receptionist. Nothing is cut, so you hear how long a caller really waits.' },
      outro: { voice: 'LiveKit carries the call, and an Olano agent looks up the answer in the shop\'s own files. You pay for the AI models by the minute, and for a phone line if you add one.' },
    },
    reel: {
      part: [25.7, 41.4],
      intro: { head: 'An AI answers<br>the phone', sub: 'Test call. Nothing cut.', voice: 'This is an AI answering the phone, and nothing is cut.' },
      outro: { voice: 'LiveKit takes the call. An Olano agent finds the answer. You pay for what you use.' },
    },
  },
  // Models: measured on three test calls of the same day, at OpenAI's list prices. Line and number:
  // LiveKit's list prices. Sources and the sums are in the example's README, "What it costs".
  cost: {
    head: 'What it costs',
    rows: [['AI models', '$0.02 a minute'], ['US phone line', '$0.01 a minute'], ['US number', '$1 a month'], ['LiveKit and Olano software', 'free']],
    note: 'Models measured on test calls. List prices of OpenAI and LiveKit, 30 December 2026. First number free. The test used a local line.',
  },
  end: 'Your agent, on the phone.',
};
