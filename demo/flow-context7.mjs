// The Context7 video: Context7 (upstash/context7, an open source project by Upstash, not made by
// Olano) added from the MCP directory with no account, then a script on a library version whose main
// class was renamed. The lookups are real calls to Context7, and the script really starts and
// answers on that version (teams/context7.py). Team: Fernwick Tools, made up; the same studio and
// task as the example mcp/context7 in olano-ai/examples.
export const start = '/agents/fernwick/mcp';
export const ready = (app) => app.getByText('Add MCP server').first().waitFor({ timeout: 60000 });
export const brand = 'Code for the version you use.';
export const keyboardWords = ['Write'];
export const captions = [
  { eyebrow: 'MCP', h1: 'Context7, from<br>the directory', p: 'Library documentation. No account.' },
  { eyebrow: 'Tools', h1: 'Two tools,<br>loaded', p: 'Saved, then reloaded into the agent.' },
  { eyebrow: 'Ask', h1: 'Name the<br>version', p: 'This one renamed its main class.' },
  { eyebrow: 'Look up', h1: 'Read first,<br>then write', p: 'The library, then its 2.3.0 pages.' },
  { eyebrow: 'Check', h1: 'It starts,<br>and it answers', p: 'Fernwick Tools is made up for this demo.' },
  { eyebrow: 'Files', h1: 'The script,<br>ready to use', p: 'In the agent\'s workspace.' },
];
export const voice = [
  'A model knows a library as it was when the model was trained. Context7 looks up the current documentation, and it\'s in Olano\'s directory.',
  'Connect, and two tools appear. Save the server, then reload it into the agent.',
  'Now ask for a small script, and name the version. This library renamed its main class.',
  'The agent finds the library, reads the pages for that version, and only then writes the code.',
  'It starts the script and calls it once, to be sure it works.',
  'And the file is there, ready to use.',
  'Olano, with Context7. Code for the version you use.',
];

/** The dev server compiles a page's code on its first visit: open the later pages once, off camera. */
export async function init(ctx, { server }) {
  const warm = await ctx.newPage();
  for (const page of ['/files', '/chat/fernwick']) {
    await warm.goto(server.base_url + page).catch(() => {});
    await warm.waitForTimeout(2500);
  }
  await warm.close();
}

export async function run({ app, S, sleep, tap, type, send, keyboardOff, point, scrollTo, nav, mark, PORTRAIT, K }) {
  const dwell = async (t0, ms) => { const left = ms - (Date.now() - t0) / K; if (left > 0) await sleep(left); };
  // 0. the directory: Context7, ready to connect
  mark('mcp');
  let t = Date.now();
  await S('appIn');
  await sleep(300);
  await S('caption', 0);
  await sleep(1400);
  await tap(app.getByText('Add MCP server').first(), { move: 700 });
  const d = app.locator('[role=dialog]').first();
  await d.getByText('Connect a service').first().waitFor({ timeout: 30000 });
  await S('hide');
  await sleep(900);
  await type(d.locator('input[placeholder^="Search"]'), 'context7', { cps: 14 });
  await keyboardOff();
  const preset = d.getByText('Context7', { exact: true }).first();
  await preset.waitFor({ timeout: 60000 });
  await sleep(500);
  await tap(preset, { move: 500 });
  await d.getByText('Ready to connect').first().waitFor({ timeout: 30000 });
  await S('hide');
  await sleep(300);

  await dwell(t, 11200);
  // 1. connect: the tools, saved, then reloaded into the running agent
  mark('tools');
  await S('caption', 1);
  await tap(d.getByRole('button', { name: /^Connect/ }).last(), { move: 700 });
  await d.getByText('Connection ready').first().waitFor({ timeout: 90000 });
  await S('hide');
  await d.getByText('resolve-library-id').first().scrollIntoViewIfNeeded().catch(() => {});
  await sleep(2200);
  await tap(d.getByRole('button', { name: 'Save server' }), { move: 700 });
  await app.locator('main').getByText('Connected', { exact: true }).first().waitFor({ timeout: 60000 });
  await S('hide');
  await sleep(700);
  await tap(app.getByRole('button', { name: 'Reload agent' }), { move: 700 });
  await app.getByText('Reloaded MCP tools').first().waitFor({ timeout: 90000 });
  await S('hide');
  await sleep(1500);

  // 2. the question
  mark('ask');
  t = Date.now();
  await S('caption', 2);
  await nav('/chat/fernwick', { click: false });
  await app.locator('textarea').last().waitFor({ timeout: 30000 });
  await sleep(500);
  await send('Write server.py: a small MCP server on the mcp package, version 2.3.0, that converts lengths. Then check that it runs.', { cps: 30 });
  await app.getByText('Calling resolve-library-id').first().waitFor({ timeout: 60000 });
  await dwell(t, 6200);

  // 3. the lookups
  mark('lookup');
  t = Date.now();
  await S('caption', 3);
  const docs = app.getByText('Calling query-docs').first();
  await docs.waitFor({ timeout: 90000 });
  if (!PORTRAIT) await point(docs, { move: 900 }).catch(() => {});
  await app.getByText('Calling execute').first().waitFor({ timeout: 90000 });
  await dwell(t, 6400);

  // 4. the run and the reply
  mark('check');
  t = Date.now();
  await S('caption', 4);
  const answer = app.getByText('I started it and called the tool once', { exact: false }).first();
  await answer.waitFor({ timeout: 120000 });
  await app.getByText('Documentation used', { exact: false }).first().waitFor({ timeout: 60000 });
  if (!PORTRAIT) await point(answer, { move: 900 }).catch(() => {});
  await sleep(2600);
  await dwell(t, 6200);

  // 5. the file
  mark('files');
  await S('caption', 5);
  await nav('/files?path=server.py&agent=fernwick', { click: false });
  const line = app.getByText('MCPServer', { exact: false }).first();
  await line.waitFor({ timeout: 30000 });
  await sleep(500);
  if (!PORTRAIT) await point(line, { move: 900 }).catch(() => {});
  await sleep(3800);

  mark('end');
  await S('caption', null);
  await S('end');
  await sleep(4000);
}
