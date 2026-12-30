// The astgrep video: an agent searches a shop's code by structure with ast-grep (an open source
// tool, MIT, not made by Olano). The checkout sometimes hangs: a text search lists every mention of
// the call, ast-grep finds the two calls with no timeout, shows the fix, and applies it after a yes.
// Every command is run for real through the product's own shell path during the take, and the
// replies are built from what came back (teams/astgrep.py). Team: Tansy Lane Candles, made up.
export const start = '/chat/wick';
export const ready = (app) => app.locator('textarea').last().waitFor({ timeout: 60000 });
export const brand = 'Find it. Preview it. Fix it.';
export const keyboardWords = ['Checkout', 'Yes'];
export const captions = [
  { eyebrow: 'ast-grep', h1: 'Search code<br>by structure', p: 'An open source tool in your agent\'s shell.' },
  { eyebrow: 'Text search', h1: 'It matches<br>the words', p: 'A comment and a help text count too.' },
  { eyebrow: 'Structure', h1: 'Only the calls<br>with no timeout', p: 'Even one spread over several lines.' },
  { eyebrow: 'Preview', h1: 'See the fix<br>before it lands', p: 'No file has changed yet.' },
  { eyebrow: 'Apply', h1: 'Fixed, then<br>scanned again', p: 'Tansy Lane Candles is made up for this demo.' },
  { eyebrow: 'Files', h1: 'The change,<br>in your code', p: 'Open the file and check it.' },
];
export const voice = [
  'This shop\'s checkout sometimes hangs. Wick, the agent that looks after the code, is asked to find out why, and to show the fix first.',
  'A text search lists every mention of the call, even a comment and a line of help text. It can\'t tell which ones are the problem.',
  'So Wick uses ast-grep, an open source tool that reads the code\'s structure. It finds only the calls with no timeout.',
  'And it shows the fix for each one. So far, no file has changed.',
  'Say yes, and Wick applies the fix, tidies the code, and scans again. Nothing is left.',
  'Open the file, and there is the timeout.',
  'Olano, with ast-grep. Find it, preview it, fix it.',
];

/** The dev server compiles a page's code on its first visit: open Files once, off camera. */
export async function init(ctx, { server }) {
  const warm = await ctx.newPage();
  await warm.goto(server.base_url + '/files').catch(() => {});
  await warm.waitForTimeout(2500);
  await warm.close();
}

export async function run({ app, S, sleep, point, send, scrollTo, nav, mark, PORTRAIT, K }) {
  const dwell = async (t0, ms) => { const left = ms - (Date.now() - t0) / K; if (left > 0) await sleep(left); };
  mark('ask');
  let t = Date.now();
  await S('appIn');
  await sleep(300);
  await S('caption', 0);
  await sleep(700);
  await send("Checkout sometimes hangs. Find every payment or courier call with no timeout and show me the fix. Don't change anything yet.", { cps: 30 });
  await app.getByText('Text search gives', { exact: false }).first().waitFor({ timeout: 60000 });
  await dwell(t, 8300);

  mark('text');
  t = Date.now();
  await S('caption', 1);
  if (!PORTRAIT) await point(app.getByText('Text search gives', { exact: false }).first(), { move: 900 }).catch(() => {});
  await app.getByText('calls have no timeout', { exact: false }).first().waitFor({ timeout: 60000 });
  await dwell(t, 8200);

  mark('structure');
  t = Date.now();
  await S('caption', 2);
  const found = app.getByText('calls have no timeout', { exact: false }).first();
  await app.getByText('Shall I apply it?', { exact: false }).first().waitFor({ timeout: 60000 });
  await scrollTo(found, PORTRAIT ? 220 : 240, 1000).catch(() => {});
  if (!PORTRAIT) await point(found, { move: 900 }).catch(() => {});
  await dwell(t, 7800);

  mark('preview');
  t = Date.now();
  await S('caption', 3);
  if (!PORTRAIT) await point(app.getByText('timeout=10', { exact: false }).last(), { move: 900 }).catch(() => {});
  await dwell(t, 5000);

  mark('apply');
  t = Date.now();
  await S('caption', 4);
  await send('Yes, apply it.', { cps: 20 });
  const done = app.getByText('A second scan finds', { exact: false }).first();
  await done.waitFor({ timeout: 90000 });
  if (!PORTRAIT) await point(done, { move: 900 }).catch(() => {});
  await dwell(t, 7800);

  mark('files');
  await S('caption', 5);
  await nav('/files?path=shop/payments.py&agent=wick', { click: false });
  const line = app.getByText('timeout=10,', { exact: false }).first();
  await line.waitFor({ timeout: 30000 });
  await sleep(500);
  if (!PORTRAIT) await point(line, { move: 900 }).catch(() => {});
  await sleep(4200);

  mark('end');
  await S('caption', null);
  await S('end');
  await sleep(4000);
}
