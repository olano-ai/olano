// The devtools video: Chrome DevTools MCP (ChromeDevTools/chrome-devtools-mcp, by Google's Chrome
// DevTools team, not made by Olano) finds out why a made-up kayak shop's page is slow and why trips
// are missing. The browser, both traces, the edits and the picture are real (teams/devtools.py).
// Self-hosted only: the browser runs on the same machine as Olano. Team: Wrenfield Kayaks, made up;
// the same site as the example mcp/chrome-devtools in olano-ai/examples.
export const start = '/chat/wrenfield';
export const ready = (app) => app.locator('textarea').last().waitFor({ timeout: 60000 });
export const brand = 'Measure. Fix. Measure again.';
export const keyboardWords = ['Customers'];
export const captions = [
  { eyebrow: 'Chrome DevTools', h1: 'A slow page,<br>a missing trip', p: 'Wrenfield Kayaks is made up for this demo.' },
  { eyebrow: 'Measure', h1: 'A real Chrome,<br>a real trace', p: 'With Olano on your own machine.' },
  { eyebrow: 'Cause', h1: 'What is slow,<br>what is broken', p: 'From the trace and the console.' },
  { eyebrow: 'Fix', h1: 'Two files,<br>then a new trace', p: 'Same page, same browser.' },
  { eyebrow: 'Result', h1: 'Before<br>and after', p: 'Both columns were measured.' },
];
export const voice = [
  'Customers of this kayak shop say its page is slow, and that a trip is missing. The web agent is asked to find out why.',
  'With Chrome DevTools, it opens the page in a real browser, records a performance trace, and reads the console.',
  'The trace shows what holds up the main image. The console names the error that hides the trips.',
  'The agent edits two files, loads the page again, and measures again.',
  'The main image now appears much sooner, every trip is listed, and the console is clean.',
  'Olano, with Chrome DevTools. Measure, fix, measure again.',
];

export async function run({ app, S, sleep, point, send, scrollTo, mark, PORTRAIT, K }) {
  const dwell = async (t0, ms) => { const left = ms - (Date.now() - t0) / K; if (left > 0) await sleep(left); };
  mark('ask');
  let t = Date.now();
  await S('appIn');
  await sleep(300);
  await S('caption', 0);
  await sleep(700);
  await send('Customers say our home page takes ages to show anything, and the overnight camp trip is missing. Can you find out why and fix it?', { cps: 30 });
  await app.getByText('Calling navigate_page').first().waitFor({ timeout: 60000 });
  await dwell(t, 7800);

  mark('measure');
  t = Date.now();
  await S('caption', 1);
  const trace = app.getByText('Calling performance_start_trace').first();
  await trace.waitFor({ timeout: 60000 });
  if (!PORTRAIT) await point(trace, { move: 900 }).catch(() => {});
  const cause = app.getByText('The main image takes', { exact: false }).first();
  await cause.waitFor({ timeout: 60000 });
  await dwell(t, 7600);

  mark('cause');
  t = Date.now();
  await S('caption', 2);
  if (!PORTRAIT) await point(cause, { move: 900 }).catch(() => {});
  await dwell(t, 6600);

  mark('fix');
  t = Date.now();
  await S('caption', 3);
  const edit = app.getByText('Calling edit_file').last();
  await edit.waitFor({ timeout: 60000 });
  if (!PORTRAIT) await point(edit, { move: 900 }).catch(() => {});
  await app.getByText('Both are fixed', { exact: false }).first().waitFor({ timeout: 90000 });
  await dwell(t, 5400);

  mark('result');
  t = Date.now();
  await S('caption', 4);
  await app.locator('main img[src*="home-page"]').last().waitFor({ timeout: 60000 });
  const table = app.getByText('Main image shown', { exact: false }).first();
  await scrollTo(table, PORTRAIT ? 200 : 180, 1000).catch(() => {});
  if (!PORTRAIT) await point(table, { move: 900 }).catch(() => {});
  await dwell(t, 8000);

  mark('end');
  await S('caption', null);
  await S('end');
  await sleep(4000);
}
