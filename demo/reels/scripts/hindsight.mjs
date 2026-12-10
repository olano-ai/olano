// Reel `hindsight`: an agent keeps what customers tell it in Hindsight, an open-source memory
// server, added as an MCP server. The demo video `hindsight` (demo/flow-hindsight.mjs,
// demo/teams/hindsight.py) shows the run these scenes are taken from; Larkspur Bouldering and
// its member are made up for that demo.
// Facts each scene depicts:
//   mascot    the hook, no claim of its own.
//   notice    Hindsight runs in Docker on the same machine and is added in the agent's MCP tab
//             as one memory bank; three of its thirty-six tools are switched on (retain,
//             recall, reflect).
//   notice    in an earlier chat the member said what they need once; the agent called retain.
//             Labelled as an example from a demo.
//   notice    the agent's own memory tools are switched off, and its memory file holds nothing
//             about the member. Labelled as an example from a demo.
//   notice    a new chat with no history: the agent called recall and answered with what the
//             member said before. Labelled as an example from a demo.
// Captions hidden with `~`: none needed; no card spells the words the caption shows.
export default {
  voice: {
    tempo: 1.0, maxPause: 0.32, start: 0.15,
    text: `Tired of customers repeating themselves? | Give your agent a memory server. |
      Hindsight, | open source, | runs on your own machine. | Three tools on, | that's all. |
      A climber explains their needs once. | The agent files it away. |
      Not in its own notes, | its built-in memory is switched off. |
      Later, in a brand new chat, | it already knows them.`,
  },
  keywords: ['repeating themselves', 'Hindsight', 'Three tools', 'once', 'switched off', 'already knows'],
  scenes: [
    { at: 'Tired of', scene: 'mascot', orbit: ['chat', 'user', 'clock'] },
    { at: 'Hindsight,', lead: 0.2, scene: 'notice', icon: 'plug',
      rows: [{ text: 'MCP server in Docker' }, { text: '3 of 36 enabled' }],
      cues: { r0: 'runs on your own machine', r1: 'Three tools on' } },
    { at: 'A climber', lead: 0.2, scene: 'notice', icon: 'bubble', label: 'Example from a demo',
      rows: [{ text: 'Belay, shoes, evenings' }, { text: 'Saved with retain' }],
      cues: { r0: 'A climber', r1: 'files it away' } },
    { at: 'Not in its own', lead: 0.2, scene: 'notice', icon: 'folder', label: 'Example from a demo',
      rows: [{ text: 'MEMORY.md: empty' }, { text: 'Writers turned off' }],
      cues: { r0: 'Not in its own', r1: 'switched off' } },
    { at: 'Later, in', lead: 0.1, scene: 'notice', icon: 'key', label: 'Example from a demo',
      rows: [{ text: 'No chat history' }, { text: 'Recalled from Hindsight' }],
      cues: { r0: 'brand new chat', r1: 'already knows' } },
  ],
  end: { line: 'Memory in a server you run.', hold: 2.8 },
};
