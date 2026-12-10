// The opencode video: the coding_agents toolkit. An Olano agent hands a programming job to
// OpenCode (anomalyco/opencode, MIT, third-party, not part of Olano) over the Agent Client
// Protocol, inside the agent's own sandbox, after the owner approves the run (Folio is Supervised,
// where a coding run asks first, as a shell command does, and the chat is set to Manual on camera:
// in the chat's default Auto mode the runner approves the run without a card). Both runs are the
// product's own coding_agent_run, executed for real during the take in a real Olano Docker
// sandbox with the real OpenCode release and a real model; Folio's replies are built from what
// came back (teams/opencode.py). Team: Quillfeather Books. Needs Docker, network and a key.
export const start = '/chat/folio';
export const ready = (app) => app.locator('textarea').last().waitFor({ timeout: 60000 });
export const brand = 'OpenCode, inside your sandbox.';
export const keyboardWords = ['Members', 'Now'];
export const captions = [
  { eyebrow: 'OpenCode', h1: 'A coding agent<br>for your agent', p: 'Open source, in your Olano sandbox.' },
  { eyebrow: 'Ask', h1: 'Say what is<br>broken', p: 'This chat set to Manual first.' },
  { eyebrow: 'Supervised', h1: 'Nothing runs<br>until you say so', p: 'Supervised agent, Manual chat.' },
  { eyebrow: 'Result', h1: 'What it read,<br>changed and ran', p: 'Every step, and the tests.' },
  { eyebrow: 'Follow up', h1: 'Same session,<br>next job', p: 'It still knows the fix.' },
  { eyebrow: 'Files', h1: 'Real files in<br>your workspace', p: 'Open them, review them.' },
];
export const voice = [
  'Your Olano agent can now hand a programming job to OpenCode, the open source coding agent. It runs inside the agent\'s own sandbox.',
  'Tell your agent what is wrong, in plain words. Members lose their discount at exactly thirty.',
  'Folio is Supervised, and this chat is set to Manual, so the run waits for you. You see the task, the folder and the model first.',
  'OpenCode finds the cause, fixes it and runs the tests. Your agent reports every step and every file it changed.',
  'Ask for more in the same session. It adds a test, so the bug cannot come back.',
  'The changes are real files in the workspace, ready for you to review.',
  'Olano, with OpenCode. A coding agent that answers to you.',
];

export async function run({ app, page, S, sleep, tap, point, send, scrollTo, nav, mark, PORTRAIT }) {
  await page.evaluate(() => {
    for (let e = document.getElementById('app').parentElement; e && e !== document.body; e = e.parentElement) {
      if (getComputedStyle(e).overflow !== 'visible') e.style.overflow = 'clip';
    }
  });
  // 0. what it is
  mark('what');
  await S('appIn');
  await sleep(300);
  await S('caption', 0);
  await sleep(10700);

  // 1. the ask, in a Manual chat: the chat's default Auto mode approves a coding run without a card
  mark('ask');
  await S('caption', 1);
  await sleep(500);
  const chip = app.locator('.chat-header button.chat-chip', { hasText: /^(Auto|Plan|Manual)$/ }).first();
  for (let i = 0; i < 3 && (await chip.innerText()).trim() !== 'Manual'; i++) {
    await tap(chip, { move: i ? 300 : 800 });
    await sleep(500);
  }
  if ((await chip.innerText()).trim() !== 'Manual') throw new Error('the chat did not switch to Manual');
  await sleep(400);
  await send('Members are not getting their discount on a basket of exactly 30.00. Have OpenCode fix it and run the tests.', { cps: 30 });
  const accept = app.getByRole('button', { name: 'Accept once' }).last();
  await accept.waitFor({ timeout: 180000 });
  await sleep(1200);

  // 2. the approval
  mark('approve');
  await S('caption', 2);
  const card = app.locator('.approval-card').last();
  await scrollTo(card, PORTRAIT ? 120 : 150, 900).catch(() => {});
  if (!PORTRAIT) await point(card.locator('pre, code').first(), { move: 900 }).catch(() => {});
  await sleep(6400);
  await tap(accept, { move: 800 });

  // 3. the result, built from the real run
  await app.getByText('OpenCode fixed it in', { exact: false }).first().waitFor({ timeout: 400000 });
  mark('result');
  await S('caption', 3);
  const did = app.getByText('What it did:', { exact: false }).last();
  await did.waitFor({ timeout: 60000 });
  await app.getByText('The full transcript is saved', { exact: false }).last().waitFor({ timeout: 60000 }).catch(() => {});
  await sleep(800);
  await scrollTo(did, PORTRAIT ? 200 : 180, 1200).catch(() => {});
  if (!PORTRAIT) await point(did, { move: 800 }).catch(() => {});
  await sleep(PORTRAIT ? 7600 : 7800);

  // 4. a follow-up in the same session
  mark('followup');
  await S('caption', 4);
  await sleep(500);
  await send('Now add a test for a member basket of exactly 40.00, so the discount and free shipping stay together.', { cps: 30 });
  const again = app.getByRole('button', { name: 'Accept once' }).last();
  await again.waitFor({ timeout: 180000 });
  await sleep(1400);
  await tap(again, { move: 700 });
  await app.getByText('same OpenCode session', { exact: false }).last().waitFor({ timeout: 400000 });
  await sleep(3600);

  // 5. the file
  mark('files');
  await S('caption', 5);
  await nav('/files?path=projects/quillfeather-shop/test_pricing.py&agent=folio', { click: false });
  const first = app.getByText('test_small_basket_pays_shipping', { exact: false }).first();
  await first.waitFor({ timeout: 30000 });
  await sleep(700);
  let added = app.getByText(/36\.0/).last();
  if (!(await added.count())) added = app.getByText('40.00', { exact: false }).last();
  await scrollTo(added, PORTRAIT ? 330 : 300, 1000).catch(() => {});
  if (!PORTRAIT) await point(added, { move: 900 }).catch(() => {});
  await sleep(3400);

  mark('end');
  await S('caption', null);
  await S('end');
  await sleep(3600);
}
