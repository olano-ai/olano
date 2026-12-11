// Reel `kokoro`: an agent turns trip notes into a spoken briefing with Kokoro, an open-weight
// text-to-speech model served by Kokoro-FastAPI in Docker on the same machine. The demo video
// `kokoro` (demo/flow-kokoro.mjs, demo/teams/kokoro.py) shows the run these scenes are taken
// from; Wrackline Sea Kayaks and its trip are made up for that demo.
// Facts each scene depicts:
//   mascot    the hook, no claim of its own.
//   notice    Kokoro-FastAPI runs in Docker on the same machine; Config, Speech sets
//             text-to-speech to Custom (self-hosted) with its local URL and no API key; the
//             play button there reads a real sample through it.
//   notice    the agent reads tomorrow's trip notes file and calls text_to_speech. Labelled as
//             an example from a demo.
//   notice    the reply names the saved Ogg file, the chat shows it with a player, Download and
//             Open in Files. Labelled as an example from a demo.
// Captions hidden with `~`: none needed; no card spells the words the caption shows.
export default {
  voice: {
    tempo: 1.0, maxPause: 0.32, start: 0.15,
    text: `Still typing out the same briefing every night? | Give your agent a voice. |
      Kokoro, | an open model, | runs in a container on your own machine. | No API key. |
      Ask for tomorrow's briefing. | The agent reads the trip notes | and speaks them. |
      Out comes a voice note, | saved and ready to send.`,
  },
  keywords: ['same briefing', 'a voice', 'Kokoro', 'No API key', 'trip notes', 'ready to send'],
  scenes: [
    { at: 'Still typing', scene: 'mascot', orbit: ['chat', 'clock', 'user'] },
    { at: 'Kokoro,', lead: 0.2, scene: 'notice', icon: 'cpu',
      rows: [{ text: 'Speech server in Docker' }, { text: 'Custom (self-hosted)' }],
      cues: { r0: 'runs in a container', r1: 'No API key' } },
    { at: 'Ask for', lead: 0.2, scene: 'notice', icon: 'folder', label: 'Example from a demo',
      rows: [{ text: 'Read the trip file' }, { text: 'Called text_to_speech' }],
      cues: { r0: 'reads the trip notes', r1: 'speaks them' } },
    { at: 'Out comes', lead: 0.1, scene: 'notice', icon: 'disk', label: 'Example from a demo',
      rows: [{ text: 'Ogg file in the workspace' }, { text: 'Player, Download, Open' }],
      cues: { r0: 'Out comes', r1: 'saved and ready' } },
  ],
  end: { line: 'A voice made on your machine.', hold: 2.8 },
};
