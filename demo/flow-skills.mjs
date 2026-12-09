// The skills video: a community Agent Skill installed from a public GitHub repository, then used.
// AgentFather's two steps are the product's own tools run for real (olano_list_repo_skills,
// olano_install_skill_from_repo): the repository is fetched, its license read, and the skill
// installed in the take's home; the approval card is the one the install tool requires. Pip then
// reads the installed SKILL.md and draws a diagram, which the product's own render_html_image
// turns into a picture (teams/skills.py). The skill is third-party (cathrynlavery/diagram-design,
// MIT) and not part of Olano. Team: Tallowmere Brewing. Needs network.
export const start = '/chat/agentfather';
export const ready = (app) => app.locator('textarea').last().waitFor({ timeout: 60000 });
export const brand = 'New skills, one message away.';
export const keyboardWords = ['"Install"', 'Install', 'Draw'];
export const captions = [
  { eyebrow: 'Ask', h1: 'A skill<br>from GitHub', p: 'Name the repository in the chat.' },
  { eyebrow: 'Check', h1: 'Reads the<br>license first', p: 'Nothing is installed yet.' },
  { eyebrow: 'Approval', h1: 'You say<br>yes or no', p: 'A skill is third-party code.' },
  { eyebrow: 'Installed', h1: 'On the<br>Skills tab', p: 'For every agent on the team.' },
  { eyebrow: 'Use it', h1: 'Ask for<br>a diagram', p: 'Any agent can use the skill.' },
  { eyebrow: 'Answer', h1: 'Drawn, and<br>sent as an image', p: 'Rendered on this machine.' },
];
export const voice = [
  'Agent Skills are shared openly on GitHub. Ask AgentFather to install one: name the repository in the chat.',
  'AgentFather reads the repository first, and reports the skill it found and its license. Nothing is installed yet.',
  'A skill is third-party code, so the install waits for you. Approve it.',
  "The skill is now on every agent's Skills tab.",
  'Now ask Pip, who runs operations, to draw how an order moves through the brewery.',
  'Pip reads the new skill, draws the diagram, and sends it as an image.',
  'Olano. New skills, one message away.',
];

export async function run({ app, page, S, sleep, tap, point, send, scrollTo, nav, mark, PORTRAIT }) {
  // The chat brings an approval card into view with scrollIntoView, which also scrolls the frames
  // around the app (see flow-browser.mjs): the stage's own boxes around the app do not scroll.
  await page.evaluate(() => {
    for (let e = document.getElementById('app').parentElement; e && e !== document.body; e = e.parentElement) {
      if (getComputedStyle(e).overflow !== 'visible') e.style.overflow = 'clip';
    }
  });
  // 0. the request
  mark('ask');
  await S('appIn');
  await sleep(300);
  await S('caption', 0);
  await sleep(1200);
  await send('Install the diagram-design skill from github.com/cathrynlavery/diagram-design', { cps: 28 });
  await app.getByText('Calling olano_list_repo_skills').first().waitFor({ timeout: 90000 }).catch(() => {});

  // 1. what it found
  await app.getByText('It holds one skill', { exact: false }).first().waitFor({ timeout: 180000 });
  mark('check');
  await S('caption', 1);
  await sleep(PORTRAIT ? 6800 : 7000);

  // 2. the approval
  const accept = app.getByRole('button', { name: 'Accept once' });
  await accept.waitFor({ timeout: 120000 });
  mark('approve');
  await S('caption', 2);
  await sleep(600);
  const card = app.locator('.approval-card').first();
  await scrollTo(card, PORTRAIT ? 250 : 300, 800).catch(() => {});
  await sleep(3400);
  await tap(accept, { move: 800 });
  await S('hide');
  await app.getByText('for every agent', { exact: false }).first().waitFor({ timeout: 180000 });
  await sleep(2200);

  // 3. the Skills tab
  mark('tab');
  await S('caption', 3);
  await nav('/agents/pip/skills', { click: false });
  const row = app.locator('main').getByText('diagram-design', { exact: false }).first();
  await row.waitFor({ timeout: 60000 });
  await S('hide');
  await scrollTo(row, PORTRAIT ? 300 : 320, 1000).catch(() => {});
  if (!PORTRAIT) await point(row, { move: 800 }).catch(() => {});
  await sleep(2600);

  // 4. use it
  mark('use');
  await S('caption', 4);
  await nav('/chat/pip', { click: false });
  await app.locator('textarea').last().waitFor({ timeout: 30000 });
  await sleep(500);
  await send('Draw how one order moves through the brewery, from the order desk to delivery.', { cps: 28 });
  await app.getByText('Calling render_html_image').first().waitFor({ timeout: 120000 }).catch(() => {});

  // 5. the diagram
  await app.getByText('Here is how one order moves', { exact: false }).first().waitFor({ timeout: 180000 });
  mark('diagram');
  await S('caption', 5);
  await app.getByText('change a label', { exact: false }).first().waitFor({ timeout: 60000 });
  const img = app.locator('img[src*="order-flow"]').last();
  await img.waitFor({ timeout: 60000 }).catch(() => {});
  await sleep(500);
  await scrollTo(img, PORTRAIT ? 70 : 90, 1200).catch(() => {});
  await sleep(PORTRAIT ? 4200 : 4600);

  mark('end');
  await S('caption', null);
  await S('end');
  await sleep(3200);
}
