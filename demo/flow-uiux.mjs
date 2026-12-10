// The uiux video: UI UX Pro Max (a searchable design-intelligence library for interfaces, an open
// source project by nextlevelbuilder, MIT, not part of Olano) as an Agent Skill in Olano's skills
// catalog, olano-ai/skills. AgentFather installs it with the product's own installer, which scans
// the skill before copying it, and Bryony uses it to build a real design system: the skill's
// search script runs through the product's own shell path during the take, and the picture on
// screen is the one the product's render_html_image tool made of the preview page it wrote
// (teams/uiux.py). Team: Bramblewood Florist, made up for this demo.
// Needs Docker, network access (GitHub, PyPI once) and Python 3.
// Record at SLOW=8. The scan takes minutes, so the video skips that wait and its caption says so.
export const start = '/chat/agentfather';
export const ready = (app) => app.locator('textarea').last().waitFor({ timeout: 60000 });
export const brand = 'A design system, made by your agent.';
export const keyboardWords = ['Install', 'Use'];
export const captions = [
  { eyebrow: 'UI UX Pro Max', h1: 'Install a skill<br>in one message', p: 'Open source, by nextlevelbuilder.' },
  { eyebrow: 'Checked first', h1: 'It reads what<br>it installs', p: 'The skill, its license and the exact commit.' },
  { eyebrow: 'Your approval', h1: 'Nothing installs<br>until you say so', p: 'This chat is set to Manual.' },
  { eyebrow: 'Security scan', h1: 'Every file read<br>before it lands', p: 'A full scan takes minutes. The video skips the wait.' },
  { eyebrow: 'The brief', h1: 'Ask for<br>a look', p: "Bryony runs the shop's website." },
  { eyebrow: 'Following the skill', h1: 'It searches real<br>design data', p: 'Styles, palettes and fonts, on this machine.' },
  { eyebrow: 'Delivered', h1: 'A design system<br>in chat', p: 'Colours, type and contrast checks.' },
  { eyebrow: 'Open it', h1: 'Full size<br>in Files', p: 'Bramblewood Florist is made up for this demo.' },
];
export const voice = [
  "UI UX Pro Max, open source from nextlevelbuilder, is a library of design knowledge for agents. At Bramblewood, a flower shop, the owner asks AgentFather to install it from Olano's catalog.",
  'AgentFather reads the catalog first: the skill, its license, and the exact commit.',
  'With this chat set to Manual, nothing installs until you accept.',
  'Then a security scan reads every file before anything is copied, and reports its verdict with the install.',
  "Now Bryony, who runs the shop's website, asks for a look for the new site.",
  "Bryony follows the skill. It searches the skill's own data for styles, colours and fonts that suit a flower shop, writes a design system, and renders a preview.",
  "The design system lands in the chat: the colours with their contrast checks, the type, and Bryony's own notes.",
  'One click opens it full size, ready to build from.',
  'Olano, with UI UX Pro Max. Ask for a look, get a design system.',
];

/** The dev server compiles a page's code on its first visit: open the pages once, off camera. */
export async function init(ctx, { server }) {
  const warm = await ctx.newPage();
  for (const p of ['/chat/bryony', '/files', '/chat/agentfather']) {
    await warm.goto(server.base_url + p).catch(() => {});
    await warm.waitForTimeout(2500);
  }
  await warm.close();
}

export async function run({ app, page, S, sleep, tap, point, send, scrollTo, nav, mark, skip, PORTRAIT, K }) {
  // Real work runs at its own speed; a step whose work finished early is held until its voice line
  // fits (ms of video time since the step's mark).
  const dwell = async (t0, ms) => { const left = ms - (Date.now() - t0) / K; if (left > 0) await sleep(left); };
  // The chat brings an approval card into view with scrollIntoView, which also scrolls the frames
  // around the app: the stage's own boxes around the app do not scroll.
  await page.evaluate(() => {
    for (let e = document.getElementById('app').parentElement; e && e !== document.body; e = e.parentElement) {
      if (getComputedStyle(e).overflow !== 'visible') e.style.overflow = 'clip';
    }
  });
  // 0. the ask
  mark('ask');
  let t = Date.now();
  await S('appIn');
  await sleep(300);
  await S('caption', 0);
  await sleep(1600);
  // Set this chat to Manual on camera: in the chat's default Auto mode the install is approved
  // without a card, and serve.py refuses to show a card the product would not raise.
  const chip = app.locator('.chat-header button.chat-chip', { hasText: /^(Auto|Plan|Manual)$/ }).first();
  for (let i = 0; i < 3 && (await chip.innerText()).trim() !== 'Manual'; i++) {
    await tap(chip, { move: i ? 300 : 800 });
    await sleep(500);
  }
  if ((await chip.innerText()).trim() !== 'Manual') throw new Error('the chat did not switch to Manual');
  await sleep(300);
  await send("Install the UI UX Pro Max skill for the whole team, from Olano's catalog olano-ai/skills at commit db24699.", { cps: 30 });
  await app.getByText('Calling olano_list_repo_skills').first().waitFor({ timeout: 90000 }).catch(() => {});

  // 1. what it found, from the real listing
  await app.getByText("I read Olano's skills catalog", { exact: false }).first().waitFor({ timeout: 180000 });
  await dwell(t, 14700);
  mark('check');
  await S('caption', 1);
  await app.getByText('May I install', { exact: false }).first().waitFor({ timeout: 60000 });
  const found = app.getByText('among them', { exact: false }).first();
  await scrollTo(found, PORTRAIT ? 160 : 200, 900).catch(() => {});
  if (!PORTRAIT) await point(found, { move: 900 }).catch(() => {});
  await sleep(PORTRAIT ? 5000 : 5200);

  // 2. the approval, then the real install
  const accept = app.getByRole('button', { name: 'Accept once' }).last();
  await accept.waitFor({ timeout: 120000 });
  mark('approve');
  await S('caption', 2);
  await sleep(500);
  const card = app.locator('.approval-card').last();
  await scrollTo(card, PORTRAIT ? 230 : 280, 800).catch(() => {});
  if (!PORTRAIT) await point(card.locator('pre, code').first(), { move: 900 }).catch(() => {});
  await sleep(3000);
  await tap(accept, { move: 800 });

  // 3. the real scan, then the install. It takes minutes on this machine, so the video skips the
  // wait (the caption says so): frames stop while it runs and resume when the reply lands.
  mark('scan');
  await S('caption', 3);
  await sleep(4200);
  const done = app.getByText('for every agent', { exact: false }).first();
  skip(true);
  try { await done.waitFor({ timeout: 900000 }); } finally { skip(false); }
  await sleep(600);
  await scrollTo(done, PORTRAIT ? 200 : 260, 900).catch(() => {});
  if (!PORTRAIT) await point(done, { move: 900 }).catch(() => {});
  await sleep(4000);

  // 4. the brief, to Bryony
  mark('brief');
  await S('caption', 4);
  await nav('/chat/bryony', { click: false });
  await app.locator('textarea').last().waitFor({ timeout: 30000 });
  await sleep(500);
  await send("Use the UI UX Pro Max skill to pick a look for our new website before we build it. We're Bramblewood Florist, a local flower shop. Show me.", { cps: 36 });
  await app.getByText('Calling read_file').first().waitFor({ timeout: 120000 });

  // 5. the work: the skill's guide, its search (for real), the preview rendered (for real)
  mark('work');
  t = Date.now();
  await S('caption', 5);
  const search = app.getByText('--design-system', { exact: false }).first();
  await search.waitFor({ timeout: 300000 });
  if (!PORTRAIT) await point(search, { move: 900 }).catch(() => {});
  await app.getByText('Here is a look for the new site', { exact: false }).first().waitFor({ timeout: 300000 });
  await dwell(t, 11600);

  // 6. the reply and the picture in chat
  mark('video');
  await S('caption', 6);
  const img = app.locator('img.chat-media-img').last();
  await img.waitFor({ timeout: 120000 });
  await img.evaluate((el) => (el.complete ? null : new Promise((r) => { el.onload = r; el.onerror = r; })));
  await scrollTo(img, PORTRAIT ? 120 : 140, 1100).catch(() => {});
  if (!PORTRAIT) await point(img, { move: 800 }).catch(() => {});
  await sleep(6400);

  // 7. open it in Files with a real click
  mark('watch');
  await S('caption', 7);
  await tap(img, { move: 700 });
  await page.waitForTimeout(300);
  await app.locator('img').filter({ hasNot: app.locator('.chat-media-img') }).last().waitFor({ timeout: 30000 }).catch(() => {});
  if (!PORTRAIT) await page.mouse.move(4, 4);
  await sleep(4200);

  mark('end');
  await S('caption', null);
  await S('end');
  await sleep(3800);
}
