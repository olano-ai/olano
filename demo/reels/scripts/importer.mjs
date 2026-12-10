// Reel `importer`: moving an assistant from OpenClaw to Olano in one conversation.
// The importer is the built-in olano-import skill (olano/skills/built_in/olano-import/). The demo
// video `importer` (demo/flow-importer.mjs, demo/teams/importer.py) shows the run these scenes are
// taken from; its studio, Pebblewick Pottery, and its OpenClaw home are made up for that demo
// (demo/assets/import/pebblewick).
// Facts each scene depicts:
//   mascot    the hook, no claim of its own.
//   notice    what the plan lists for the moved agent: its persona files (SOUL.md, USER.md),
//             MEMORY.md and the recent daily notes, the firing-log skill and the scheduled jobs.
//             Labelled as an example from a demo.
//   notice    the plan is written to plan.md and nothing else is written until the person says
//             yes; then the plan's steps are applied with AgentFather's admin tools.
//   notice    the check: AgentFather asks Slip when the kiln fires with olano_test_agent, and
//             Slip answers from its moved MEMORY.md. Labelled as an example from a demo.
//   notice    the Telegram bot token is never copied: the plan lists it by name and it goes in
//             through the secure form (magic_link_request_secret).
// Captions hidden with `~`: none needed; no card spells the words the caption shows.
export default {
  voice: {
    tempo: 1.0, maxPause: 0.32, start: 0.15,
    text: `Moving off OpenClaw? | Zip the folder | and drop it in the chat. |
      AgentFather reads it | and shows you a plan: | who it is, | what it remembers, |
      what it runs every week. | Nothing changes | until you say yes. |
      Then it moves in, | and gets tested | on its own notes. |
      The bot token? | Never copied.`,
  },
  keywords: ['OpenClaw', 'drop it in the chat', 'a plan', 'say yes', 'its own notes', 'Never copied'],
  scenes: [
    { at: 'Moving off', scene: 'mascot', orbit: ['folder', 'chat', 'users'] },
    { at: 'AgentFather reads it', lead: 0.2, scene: 'notice', icon: 'folder', label: 'Example from a demo',
      rows: [{ text: 'SOUL.md, USER.md' }, { text: 'MEMORY.md + notes' }, { text: 'firing-log, 2 jobs' }],
      cues: { r0: 'who it is', r1: 'what it remembers', r2: 'what it runs' } },
    { at: 'Nothing changes', lead: 0.2, scene: 'notice', icon: 'lock',
      rows: [{ text: 'plan.md only' }, { text: 'Applied step by step' }],
      cues: { r0: 'Nothing changes', r1: 'Then it moves in' } },
    { at: 'and gets tested', lead: 0.1, scene: 'notice', icon: 'chat', label: 'Example from a demo',
      rows: [{ text: 'Kiln: Thursdays' }, { text: 'From MEMORY.md' }],
      cues: { r0: 'and gets tested', r1: 'on its own notes' } },
    { at: 'The bot token', scene: 'notice', icon: 'key',
      rows: [{ text: 'TELEGRAM_BOT_TOKEN' }, { text: 'Secure form' }],
      cues: { r0: 'The bot token', r1: 'Never copied' } },
  ],
  end: { line: 'Bring your assistant. Keep its memory.', hold: 2.8 },
};
