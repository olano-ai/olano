// The claudeseo video: community SEO skills from GitHub, scanned before they install, then used for
// real. AgentFather installs three claude-seo skills (AgriciDaniel/claude-seo, MIT, a community
// project, not part of Olano) for Linden with the product's own installer, which has SkillSpector
// scan each one first; Linden then audits the shop's site (served on localhost during the take) with
// real curl commands through the product's own shell path, and books the audit weekly with the real
// scheduler tool (teams/claudeseo.py). Team: Mossgrove Frame Shop.
// Needs network access (GitHub, and PyPI the first time the scanner installs) and Docker.
export const start = '/chat/agentfather';
export const ready = (app) => app.locator('textarea').last().waitFor({ timeout: 60000 });
export const brand = 'An SEO team, installed in one message.';
export const keyboardWords = ['Install', 'Audit', 'Run'];
export const captions = [
  { eyebrow: 'claude-seo', h1: 'Install SEO skills<br>in one message', p: 'A community project on GitHub.' },
  { eyebrow: 'Scanned first', h1: 'Checked before<br>they install', p: 'Every skill, by SkillSpector.' },
  { eyebrow: 'The brief', h1: 'Audit<br>our site', p: "Linden looks after the shop's website." },
  { eyebrow: 'Real checks', h1: 'It fetches<br>every page', p: "Real commands, in Linden's workspace." },
  { eyebrow: 'The fixes', h1: 'What to fix,<br>in order', p: 'Each one from what came back.' },
  { eyebrow: 'Every week', h1: 'Booked as<br>a weekly audit', p: 'Saved in the scheduler.' },
];
export const voice = [
  'claude-seo is a free, open source set of SEO skills. At Mossgrove, a picture-framing shop, the owner asks AgentFather to install three of them for Linden.',
  'Before copying anything, Olano scans each skill for unsafe instructions and scripts, and records the source, the license and the exact commit.',
  "Now Linden, who looks after the shop's website, gets the brief: audit the site.",
  'Linden reads the audit skill, then fetches every page, image and link on the site for real.',
  'The fixes come straight from what came back: a broken link, a heavy hero image, a page with no description.',
  'And one more message makes it a habit: the same audit, every Monday morning.',
  'Olano, with claude-seo. Skills you can check, doing real work.',
];

/** The dev server compiles a page's code on its first visit: open both chats once, off camera. */
export async function init(ctx, { server }) {
  const warm = await ctx.newPage();
  for (const p of ['/chat/linden', '/chat/agentfather']) {
    await warm.goto(server.base_url + p).catch(() => {});
    await warm.waitForTimeout(2500);
  }
  await warm.close();
}

export async function run({ app, page, S, sleep, tap, point, send, scrollTo, nav, mark, PORTRAIT, K }) {
  // 0. the ask
  mark('ask');
  await S('appIn');
  await sleep(300);
  await S('caption', 0);
  await sleep(2600);
  await send('Install the claude-seo skills for Linden from AgriciDaniel/claude-seo at tag v2.7.1: seo, seo-audit and seo-technical.', { cps: 32 });
  await app.getByText('Calling olano_install_skill_from_repo').first().waitFor({ timeout: 120000 });
  await sleep(3800);

  // 1. the scans run now (real, one per skill), then the result with each verdict
  mark('scan');
  await S('caption', 1);
  await app.getByText('Each skill\'s folder records', { exact: false }).first().waitFor({ timeout: 400000 });
  const verdicts = app.getByText('without running anything', { exact: false }).first();
  await scrollTo(verdicts, PORTRAIT ? 160 : 220, 900).catch(() => {});
  if (!PORTRAIT) await point(verdicts, { move: 900 }).catch(() => {});
  await sleep(4600);

  // 2. the brief, to Linden
  mark('brief');
  await S('caption', 2);
  await nav('/chat/linden', { click: false });
  await app.locator('textarea').last().waitFor({ timeout: 30000 });
  await sleep(2600);
  await send('Audit our site at http://localhost:8473 with the seo-audit skill and send me the top fixes.', { cps: 34 });
  await app.getByText('Calling read_file').first().waitFor({ timeout: 120000 });

  // 3. the checks: the skill, then curl over every page and link (real commands)
  mark('work');
  await S('caption', 3);
  await app.getByText('Calling execute').first().waitFor({ timeout: 120000 });
  if (!PORTRAIT) await point(app.getByText('Calling execute').first(), { move: 900 }).catch(() => {});
  await sleep(6400);

  // 4. the fixes, built from the commands' output
  await app.getByText('Top fixes:', { exact: true }).first().waitFor({ timeout: 180000 });
  mark('fixes');
  await S('caption', 4);
  const fixes = app.getByText('Top fixes:', { exact: true }).first();
  await scrollTo(fixes, PORTRAIT ? 140 : 200, 900).catch(() => {});
  if (!PORTRAIT) await point(fixes, { move: 900 }).catch(() => {});
  await sleep(7600);

  // 5. the weekly schedule, by the real scheduler tool
  mark('schedule');
  await S('caption', 5);
  await send('Run this audit every Monday at 8am.', { cps: 30 });
  await app.getByText('Booked.', { exact: false }).first().waitFor({ timeout: 120000 });
  const booked = app.getByText('Runs on', { exact: false }).last();
  await scrollTo(booked, PORTRAIT ? 200 : 260, 900).catch(() => {});
  if (!PORTRAIT) await point(booked, { move: 900 }).catch(() => {});
  await sleep(4400);

  mark('end');
  await S('caption', null);
  await S('end');
  await sleep(4200);
}
