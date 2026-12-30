// The evals video, for developers: Olano's own agent evals, run by promptfoo (MIT, not made by Olano). A
// tool's description was shortened; the evals run against a real model, cases fail because the agent
// never searches its documents, the longer description goes back, and the same checks pass. Both runs are
// real and happen during the take (teams/evals.py says what it needs). Assay is a made-up agent.
export const start = '/chat/assay';
export const ready = (app) => app.locator('textarea').last().waitFor({ timeout: 60000 });
export const brand = 'Test the agent, not just the code.';
export const keyboardWords = ['Did'];
export const captions = [
  { eyebrow: 'Agent evals', h1: 'One small edit,<br>one question', p: 'For people who build on Olano.' },
  { eyebrow: 'Run', h1: 'Real agent,<br>real model', p: 'Run by promptfoo, an open source tool. The wait is cut.' },
  { eyebrow: 'Fail', h1: 'It stopped<br>searching', p: 'The code still worked. The answer didn\'t.' },
  { eyebrow: 'Fix', h1: 'Restore it,<br>run it again', p: 'The same three checks.' },
  { eyebrow: 'Pass', h1: 'Now it finds<br>the document', p: 'Both runs were recorded live.' },
];
export const voice = [
  'You shorten one tool description. Every unit test still passes. But does your agent still give good answers?',
  'Olano\'s evals ask a real agent real questions, and grade what it says and does. An open source tool called promptfoo runs them.',
  'Here they fail. The agent never searched its documents, because the new text didn\'t mention them.',
  'So the longer description goes back, and the same checks run once more.',
  'Everything passes. That\'s worth knowing before a release, and not after.',
  'Olano. Test the agent, not just the code.',
];

export async function run({ app, S, sleep, point, send, scrollTo, mark, skip, PORTRAIT, K }) {
  const dwell = async (t0, ms) => { const left = ms - (Date.now() - t0) / K; if (left > 0) await sleep(left); };
  mark('ask');
  let t = Date.now();
  await S('appIn');
  await sleep(300);
  await S('caption', 0);
  await sleep(700);
  await send('Did the shorter rag_search description break anything? Run the document checks, and fix it if so.', { cps: 28 });
  await app.getByText('Calling execute').first().waitFor({ timeout: 60000 });
  await dwell(t, 7600);

  mark('run');
  t = Date.now();
  await S('caption', 1);
  if (!PORTRAIT) await point(app.getByText('Calling execute').first(), { move: 900 }).catch(() => {});
  const broke = app.getByText('it broke something', { exact: false }).first();
  // Each run takes up to half a minute; the video cuts the rest of the wait and the caption says so.
  const cut = async (el) => { skip(true); try { await el.waitFor({ timeout: 280000 }); } finally { skip(false); } };
  await dwell(t, 8600);
  await cut(broke);

  mark('fail');
  t = Date.now();
  await S('caption', 2);
  const failed = app.getByText('failed', { exact: true }).first();
  await failed.waitFor({ timeout: 60000 });
  if (!PORTRAIT) await point(failed, { move: 900 }).catch(() => {});
  await dwell(t, 7600);

  mark('fix');
  t = Date.now();
  await S('caption', 3);
  const edit = app.getByText('Calling edit_file').first();
  await edit.waitFor({ timeout: 60000 });
  if (!PORTRAIT) await point(edit, { move: 900 }).catch(() => {});
  const fixed = app.getByText('Fixed. The same checks', { exact: false }).first();
  await dwell(t, 5200);
  await cut(fixed);

  mark('pass');
  t = Date.now();
  await S('caption', 4);
  await sleep(1300);
  await scrollTo(fixed, PORTRAIT ? 260 : 340, 900).catch(() => {});
  if (!PORTRAIT) await point(app.getByText('passed', { exact: true }).last(), { move: 900 }).catch(() => {});
  await dwell(t, 6200);

  mark('end');
  await S('caption', null);
  await S('end');
  await sleep(4000);
}
