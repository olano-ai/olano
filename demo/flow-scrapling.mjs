// The Scrapling video: Scrapling's own MCP server (an open-source scraping library, not part of
// Olano), added to Wren as a local (stdio) server from the MCP tab's JSON editor and started with
// uvx. Connect lists its 17 tools; all are switched off and two back on. In chat, Wren's tool steps
// are real calls to that server and the reply is built from what it returned (teams/scrapling.py).
// The three competitor pages are made up and served on this machine. Team: Ravelstone Yarns.
export const start = '/agents/wren/mcp';
export const ready = (app) => app.getByText('Add MCP server').first().waitFor({ timeout: 60000 });
export const brand = 'Read the web, not just the HTML.';
export const keyboardWords = ['"Do"', 'Do', 'D'];
export const captions = [
  { eyebrow: 'Local MCP', h1: 'Scrapling,<br>via uvx', p: 'An open-source scraper, run on this machine.' },
  { eyebrow: 'Tools', h1: 'Two of<br>seventeen', p: 'Only the tools the job needs.' },
  { eyebrow: 'Ask', h1: 'This week\'s<br>price check', p: 'Ravelstone Yarns is made up for this demo.' },
  { eyebrow: 'Answer', h1: 'Read off<br>the pages', p: 'A script-built page, read in a browser.' },
];
export const voice = [
  'Scrapling is an open-source scraping library with its own MCP server. Paste its entry on the MCP tab, and Olano starts it on this machine.',
  'Connect lists all of its tools. Keep the two this job needs: a plain fetch, and a fetch in a real browser.',
  'Wren checks yarn prices for a small online shop. Ask for this week\'s comparison with three competitors.',
  'One page builds its prices with a script, so Wren reads it again in the browser. And a hidden line meant for AI assistants never reached Wren: Scrapling removed it.',
  'Olano. Read the web, not just the HTML.',
];

const ENTRY = JSON.stringify({
  mcpServers: {
    scrapling: {
      command: 'uvx',
      args: ['--from', 'scrapling[ai]==0.5.3', 'scrapling', 'mcp'],
      env: { SCRAPLING_EXECUTABLE_PATH: '/opt/pw-browsers/chromium-1243/chrome-linux64/chrome' },
    },
  },
}, null, 2);
const KEEP = ['make_request', 'browser_fetch_once'];

export async function run({ page, app, S, sleep, tap, send, scroll, scrollTo, nav, mark, PORTRAIT, PHONE }) {
  // 0. the entry, pasted into the JSON editor
  mark('mcp');
  await S('appIn');
  await sleep(300);
  await S('caption', 0);
  await sleep(1300);
  await tap(app.getByText('Add MCP server').first(), { move: 700 });
  const d = app.locator('[role=dialog]').first();
  await d.getByText('Connect a service').first().waitFor({ timeout: 30000 });
  await S('hide');
  await sleep(700);
  await tap(d.getByRole('button', { name: 'JSON', exact: true }).first(), { move: 600 });
  const box = d.locator('textarea').first();
  await box.waitFor({ timeout: 30000 });
  await sleep(500);
  await tap(box, { move: 500 });
  await box.fill(ENTRY);
  await S('hide');
  await sleep(5400);

  // 1. connect: uvx starts the server, which lists its tools; two kept, saved, reloaded into Wren
  mark('tools');
  await S('caption', 1);
  await tap(d.getByRole('button', { name: /^Connect/ }).last(), { move: 700 });
  await d.getByText('Connection ready').first().waitFor({ timeout: 240000 });
  await S('hide');
  await sleep(500);
  const disableAll = d.getByRole('button', { name: 'Disable all', exact: true }).first();
  await disableAll.scrollIntoViewIfNeeded().catch(() => {});
  await sleep(400);
  await tap(disableAll, { move: 600 });
  for (const name of KEEP) {
    const code = d.locator('code', { hasText: new RegExp(`^${name}$`) }).first();
    await code.scrollIntoViewIfNeeded().catch(() => {});
    await sleep(300);
    await tap(code.locator('xpath=ancestor::div[contains(@class,"row")][1]').getByRole('switch'), { move: 500 });
    await sleep(300);
  }
  await d.getByText('2/17 tools enabled', { exact: false }).first().waitFor({ timeout: 10000 });
  await d.getByText('2/17 tools enabled', { exact: false }).first().scrollIntoViewIfNeeded().catch(() => {});
  await sleep(1500);
  await tap(d.getByRole('button', { name: 'Save server' }), { move: 700 });
  await app.locator('main').getByText('Connected', { exact: true }).first().waitFor({ timeout: 120000 });
  await S('hide');
  await sleep(500);
  await tap(app.getByRole('button', { name: 'Reload agent' }), { move: 700 });
  await app.getByText('Reloaded MCP tools').first().waitFor({ timeout: 180000 });
  await S('hide');
  await sleep(1200);

  // 2. the task
  mark('ask');
  await S('caption', 2);
  await nav('/chat/wren', { click: false });
  await app.locator('textarea').last().waitFor({ timeout: 30000 });
  await sleep(700);
  await send("Do this week's price check against Fernmoss, Skeinhaven and Dappleknit. Where are we the most expensive?", { cps: 30 });
  await app.getByText('Calling make_request').first().waitFor({ timeout: 90000 });
  await app.getByText('Calling browser_fetch_once').first().waitFor({ timeout: 180000 });
  await sleep(800);

  // 3. the answer, built from what the server returned
  await app.getByText('read off the three pages', { exact: false }).first().waitFor({ timeout: 180000 });
  mark('answer');
  await S('caption', 3);
  await app.getByText('it is not in what I read', { exact: false }).first().waitFor({ timeout: 120000 });
  await app.locator('button.icon-btn.danger').first().waitFor({ state: 'hidden', timeout: 20000 }).catch(() => {});
  await sleep(500);
  const table = app.getByText('read off the three pages', { exact: false }).last();
  await scrollTo(table, PORTRAIT ? 275 : 170, 1000).catch(() => {});
  await sleep(PORTRAIT ? 2600 : 5200);
  if (PORTRAIT) {
    // On a phone the table is wider than the chat: slide it across to the other two shops.
    const slid = await table.locator('xpath=following::table[1]').evaluate((el) => {
      let box = el;
      while (box && box.scrollWidth <= box.clientWidth + 2) box = box.parentElement;
      if (!box || box === document.body) return false;
      box.scrollTo({ left: box.scrollWidth, behavior: 'smooth' });
      return true;
    }).catch(() => false);
    if (!slid) throw new Error('the table did not scroll sideways on the phone');
    await sleep(3400);
    await scroll(330, 1500);
    await sleep(3600);
  } else {
    await sleep(3400);
  }

  mark('end');
  await S('caption', null);
  await S('end');
  await sleep(3800);
}
