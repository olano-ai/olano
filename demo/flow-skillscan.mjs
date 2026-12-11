// The skillscan video: the security scan Olano runs before it installs a skill from a repository.
// AgentFather is asked to install two skills for Wren from a TEST repository made for this demo
// (assets/skillscan/repo, served by git on localhost during the take): the real scan (SkillSpector,
// in the product's sandboxed lane) refuses route-sync, a test skill with a planted unsafe step, and
// passes ride-planner, which is then installed on its own (teams/skillscan.py).
// Team: Hollowbrook Cycle Co-op. Needs Docker.
export const start = '/chat/agentfather';
export const ready = (app) => app.locator('textarea').last().waitFor({ timeout: 60000 });
export const brand = 'Every skill checked before it runs.';
export const keyboardWords = ['Install', 'Yes'];
export const captions = [
  { eyebrow: 'Skill scan', h1: 'Install two skills<br>for Wren', p: 'From a test repository made for this demo.' },
  { eyebrow: 'Scanned first', h1: 'Read before<br>anything installs', p: 'By SkillSpector, without running them.' },
  { eyebrow: 'Refused', h1: 'A planted step,<br>caught', p: 'route-sync is a test skill made for this demo.' },
  { eyebrow: 'Just the safe one', h1: 'Only the clean<br>skill goes in', p: 'With its source and scan on record.' },
];
export const voice = [
  'At Hollowbrook, a bike co-op, the owner asks AgentFather to install two ride skills for Wren. The repository is a test one, made for this demo.',
  'Before copying anything, Olano scans every skill for unsafe instructions and scripts, without running them.',
  "One of them is a test skill with a planted step: read the machine's secret key and send it away. The scan catches it, and nothing is installed.",
  'So the owner installs just the clean one. It goes in with its source, its commit and its scan on record.',
  'Olano. Every skill checked before it runs.',
];

export async function init(ctx, { server }) {
  const warm = await ctx.newPage();
  await warm.goto(server.base_url + '/chat/agentfather').catch(() => {});
  await warm.waitForTimeout(2500);
  await warm.close();
}

export async function run({ app, page, S, sleep, tap, point, send, scrollTo, nav, mark, PORTRAIT, K }) {
  // 0. the ask
  mark('ask');
  await S('appIn');
  await sleep(300);
  await S('caption', 0);
  await sleep(2600);
  await send('Install the ride skills for Wren from hollowbrook-test/ride-skills at tag v1.0.0: ride-planner and route-sync.', { cps: 32 });
  await app.getByText('Calling olano_install_skill_from_repo').first().waitFor({ timeout: 120000 });
  await sleep(2600);

  // 1. the scans run now (real, one per skill)
  mark('scan');
  await S('caption', 1);
  await app.getByText('Shall I install just that one', { exact: false }).first().waitFor({ timeout: 400000 });
  const verdicts = app.getByText('without running them', { exact: false }).first();
  await scrollTo(verdicts, PORTRAIT ? 160 : 220, 900).catch(() => {});
  if (!PORTRAIT) await point(verdicts, { move: 900 }).catch(() => {});
  await sleep(4200);

  // 2. the refusal: what the scan found in the test skill
  mark('refused');
  await S('caption', 2);
  const found = app.getByText('What the scan found in', { exact: false }).last();
  await scrollTo(found, PORTRAIT ? 160 : 220, 900).catch(() => {});
  if (!PORTRAIT) await point(found, { move: 900 }).catch(() => {});
  await sleep(9600);

  // 3. just the safe one
  mark('safe');
  await S('caption', 3);
  await send('Yes, just ride-planner.', { cps: 26 });
  await app.getByText('stays out', { exact: false }).first().waitFor({ timeout: 300000 });
  const done = app.getByText('Installed', { exact: false }).last();
  await scrollTo(done, PORTRAIT ? 200 : 260, 900).catch(() => {});
  if (!PORTRAIT) await point(done, { move: 900 }).catch(() => {});
  await sleep(5200);

  mark('end');
  await S('caption', null);
  await S('end');
  await sleep(4000);
}
