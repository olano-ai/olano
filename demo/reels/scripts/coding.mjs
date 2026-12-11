// Reel `coding`: an Olano agent hands a programming job to OpenCode, the open source coding agent.
// The feature is on main (olano/tools/coding_agent_tools.py, tools coding_agent_list +
// coding_agent_run, #61 and #63): available to anyone installing from source.
// Facts each scene depicts:
//   mascot    the hook, no claim of its own.
//   terminal  coding_agent_run starts `opencode acp` (the Agent Client Protocol server) inside the
//             agent's own Docker sandbox (refused on a managed box without one), in the project
//             folder it names, and passes OpenCode only the model key it needs, for that run. The agent and folder are the demo's (Folio,
//             projects/quillfeather-shop, a made-up shop).
//   approval  coding_agent_run is approved like a shell command (the shell category in
//             olano/security/hitl_policy.py, olano PR #70): under the Supervised and Locked-down
//             profiles, or with "Ask before shell commands", each run stops for a person, showing
//             the task and the folder, and a dashboard chat in Manual or Plan mode shows the card.
//             Under the default Trusted profile, in a chat's default Auto mode and on scheduled
//             runs it starts at once, which is why the line says "can".
//   notice    the real demo run (demo/flow-opencode.mjs, 2026-12-10): OpenCode read pricing.py,
//             changed `>` to `>=` on one line, ran `python -m unittest -v` and all 4 tests passed;
//             the card is labelled as an example from a demo, and the voice states no number.
//   handoff   resume_session_id continues the same OpenCode session; in the demo the follow-up added
//             a test for a member basket of exactly 40.00 and the tests passed again.
// Captions hidden with `~`: the terminal shows the name OpenCode.
export default {
  voice: {
    tempo: 1.0, maxPause: 0.32, start: 0.15,
    text: `Give your agent | a coding agent. |
      ~OpenCode | works inside | your agent's sandbox. |
      It can ask you | before every run, | showing the task | and the folder first. |
      It finds the bug, | runs the checks, | and lists | what it changed. |
      Then ask for more, | in the same session.`,
  },
  keywords: ['coding agent', "agent's sandbox", 'ask you', 'before every run', 'the task', 'the folder', 'the bug', 'checks', 'what it changed', 'ask for more', 'same session'],
  scenes: [
    { at: 'Give your agent', scene: 'mascot', orbit: ['code', 'tool', 'check'] },
    { at: 'OpenCode', scene: 'terminal', title: 'Folio', command: 'opencode acp',
      lines: [{ text: 'projects/quillfeather-shop', ok: true }, { text: 'Model key for this run only', ok: true }],
      address: 'OpenCode is on it',
      cues: { run: 'works inside', up: "your agent's sandbox" } },
    { at: 'It can ask you', lead: 0.3, scene: 'approval', agent: 'Folio', role: 'Shop developer', avatar: 'code',
      action: 'Start OpenCode?', detail: 'projects/quillfeather-shop', detailIcon: 'folder',
      cues: { tap: 'the folder first' } },
    { at: 'It finds the bug', scene: 'notice', icon: 'code', label: 'Example from a demo',
      rows: [{ text: 'Found: &gt; instead of &gt;=' }, { text: '4 of 4 passing' }, { text: 'pricing.py, one line' }],
      cues: { r0: 'It finds the bug', r1: 'runs the checks', r2: 'what it changed' } },
    { at: 'Then ask for more', scene: 'handoff', from: 'You', to: 'Folio',
      message: 'Add a test for exactly 40.00', reply: 'Added. Passing.',
      cues: { reply: 'same session' } },
  ],
  end: { line: 'Open source. In your sandbox.', hold: 2.8 },
};
