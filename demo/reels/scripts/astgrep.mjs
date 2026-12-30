// Reel `astgrep`: an agent searches code by structure with ast-grep (ast-grep/ast-grep, MIT, an open
// source tool not made by Olano). The demo video `astgrep` (demo/flow-astgrep.mjs,
// demo/teams/astgrep.py) shows the run these scenes are taken from; the shop is made up.
// Facts each scene depicts:
//   mascot    the hook, no claim of its own.
//   notice    `grep -rn 'requests.post' shop` prints 6 lines: 4 calls, a comment and a help text.
//   toolrun   the real scan with the rule no-timeout.yml: two matches, in payments.py and shipping.py.
//   notice    the preview prints a diff and writes nothing; `-U` applied 2 changes and the second scan
//             found none. The agent waits because the owner asked to see the fix first (a habit the
//             codebase-inspection skill teaches, not an approval gate).
// Captions hidden with `~`: none.
export default {
  voice: {
    tempo: 1.0, maxPause: 0.32, start: 0.15,
    text: `Your agent searches code | the wrong way. |
      This checkout hangs. | Some calls | never time out. | But which ones? |
      Text search matches words, | even in a comment | or a help text. |
      ast-grep reads | the code's structure. | It goes straight | to the two bad calls. |
      You see the fix first. | Say yes, | and it's applied. | Then one more scan. | All clear.`,
  },
  keywords: ['the wrong way', 'hangs', 'which ones', 'words', 'structure', 'two bad calls', 'fix first', 'applied', 'All clear'],
  scenes: [
    { at: 'Your agent searches', scene: 'mascot', orbit: ['code', 'file', 'x'] },
    { at: 'This checkout hangs', lead: 0.2, scene: 'notice', icon: 'clock', label: 'Example from a demo',
      rows: [{ text: 'Payment: waiting', no: true }, { text: 'Courier: waiting', no: true }],
      cues: { r0: 'This checkout hangs', r1: 'Some calls' } },
    { at: 'Text search matches', lead: 0.2, scene: 'notice', icon: 'file', label: 'grep: 6 lines',
      rows: [{ text: '4 real calls' }, { text: '# requests.post ...', no: true }, { text: 'HELP = "Uses ..."', no: true }],
      cues: { r0: 'Text search matches', r1: 'even in a comment', r2: 'or a help text' } },
    { at: 'ast-grep reads', lead: 0.2, scene: 'toolrun', agent: 'Wick', avatar: 'code',
      q: 'Which calls have no timeout?', label: 'Example from a demo',
      rows: [{ tool: 'scan', arg: 'no-timeout.yml' }, { tool: 'match', arg: 'payments.py:8' }, { tool: 'match', arg: 'shipping.py:7' }],
      cues: { q: 'ast-grep reads', r0: "the code's structure", r1: 'It goes straight', r2: 'bad calls' } },
    { at: 'You see the fix first', lead: 0.2, scene: 'notice', icon: 'check', label: 'Example from a demo',
      rows: [{ text: '+ timeout=10' }, { text: '2 files changed' }, { text: 'Second scan: 0' }],
      cues: { r0: 'You see the fix first', r1: "and it's applied", r2: 'Then one more scan' } },
  ],
  end: { line: 'Find it. Preview it. Fix it.', hold: 2.8 },
};
