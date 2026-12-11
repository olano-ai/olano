// The last30days video: one community Agent Skill (mvanhorn/last30days-skill, MIT, third-party,
// not part of Olano) used by an Olano agent. The subject is the skill: what you ask, what comes
// back, why that beats an answer from memory or a list of links, and three ways to use it.
// The skill is installed in the take's home by the product's own installer; the two research
// results are the unedited output of the skill's engine, run on 2026-12-09 and replayed because
// one run takes about 85 seconds; the Monday task is saved by the product's own scheduler_create
// (teams/last30days.py). That day's runs read YouTube and the web; nothing here says the skill
// read any other place. Team: Larkspur Roasters. Needs network (GitHub, for the install).
export const start = '/chat/wren';
export const ready = (app) => app.locator('textarea').last().waitFor({ timeout: 60000 });
export const brand = 'Know what was said this month.';
export const keyboardWords = ['What', 'And', 'Send'];
export const captions = [
  { eyebrow: 'last30days', h1: 'What was said<br>this month', p: 'An open skill, used by your agent.' },
  { eyebrow: 'Ask', h1: 'One question,<br>plain words', p: 'The agent runs the skill for you.' },
  { eyebrow: 'Answer', h1: 'A date and a link<br>on every point', p: 'Videos and the web, read today.' },
  { eyebrow: 'Why it helps', h1: 'It says when<br>evidence is thin', p: 'Ranked and dated, not a list of links.' },
  { eyebrow: 'Another use', h1: 'Before a<br>pricing decision', p: 'Same skill, a market question.' },
  { eyebrow: 'With Olano', h1: 'Every Monday,<br>in your chat', p: 'Ask once. It keeps running.' },
  { eyebrow: 'Scheduler', h1: 'There when<br>you look', p: 'Change it or pause it here.' },
];
export const voice = [
  'A language model answers from what it learned months ago. The last thirty days skill reads what was published this month.',
  'Ask your agent a question in plain words. Here: what are people saying about coffee subscriptions?',
  'Wren runs the skill. It searches YouTube and the web, reads the video transcripts, and ranks what it finds. Every point comes back with its date and its source.',
  'A plain search gives you links. This tells you how much to trust the answer: here, the evidence is thin, and it says so.',
  'Use it before a decision. Ask what is happening with coffee bean prices, and get this month, not last year.',
  'Then make it a habit. Ask for the brief every Monday, and Olano saves it as a scheduled task.',
  'The task is in the Scheduler, with its next run.',
  'Olano, with the last thirty days skill. Know what was said this month.',
];

export async function run({ app, page, S, sleep, tap, point, send, scrollTo, nav, mark, PORTRAIT }) {
  await page.evaluate(() => {
    for (let e = document.getElementById('app').parentElement; e && e !== document.body; e = e.parentElement) {
      if (getComputedStyle(e).overflow !== 'visible') e.style.overflow = 'clip';
    }
  });
  // 0. what the skill is
  mark('what');
  await S('appIn');
  await sleep(300);
  await S('caption', 0);
  await sleep(7200);

  // 1. the question
  mark('ask');
  await S('caption', 1);
  await sleep(800);
  await send('What are people saying about coffee subscriptions in the last 30 days?', { cps: 26 });
  await app.getByText('Calling execute').first().waitFor({ timeout: 240000 }).catch(() => {});
  await sleep(2200);

  // 2. the answer
  await app.getByText('The run took 84 seconds', { exact: false }).first().waitFor({ timeout: 240000 });
  mark('answer');
  await S('caption', 2);
  const table = app.locator('table').last();
  await table.waitFor({ timeout: 60000 });
  await sleep(1200);
  await scrollTo(table, PORTRAIT ? 260 : 220, 1200).catch(() => {});
  await sleep(PORTRAIT ? 9000 : 9400);

  // 3. why it helps: it says how thin the evidence is
  const trust = app.getByText('How much to trust this', { exact: false }).first();
  await app.getByText('before the holidays', { exact: false }).first().waitFor({ timeout: 120000 });
  mark('why');
  await S('caption', 3);
  await scrollTo(trust, PORTRAIT ? 300 : 260, 1200).catch(() => {});
  if (!PORTRAIT) await point(trust, { move: 800 }).catch(() => {});
  await sleep(PORTRAIT ? 8200 : 8600);

  // 4. a second use
  mark('prices');
  await S('caption', 4);
  await sleep(600);
  await send('And what is happening with coffee bean prices?', { cps: 26 });
  await app.getByText('The run took 87 seconds', { exact: false }).first().waitFor({ timeout: 240000 });
  await app.getByText('your next contract', { exact: false }).first().waitFor({ timeout: 120000 });
  const fell = app.getByText('Prices fell over the month', { exact: false }).first();
  await scrollTo(fell, PORTRAIT ? 300 : 240, 1200).catch(() => {});
  await sleep(PORTRAIT ? 5200 : 5600);

  // 5. every Monday
  mark('monday');
  await S('caption', 5);
  await sleep(500);
  await send('Send me both as a short brief every Monday at 8.', { cps: 26 });
  await app.getByText('Calling scheduler_create').first().waitFor({ timeout: 60000 }).catch(() => {});
  await app.getByText('where you can change or pause it', { exact: false }).first().waitFor({ timeout: 60000 });
  await sleep(3400);

  // 6. the task in the Scheduler
  mark('scheduler');
  await S('caption', 6);
  await nav('/scheduler');
  const row = app.locator('.card', { hasText: 'Monday coffee brief' }).last();
  await row.waitFor({ timeout: 30000 });
  await sleep(900);
  await scrollTo(row, PORTRAIT ? 250 : 300, 900).catch(() => {});
  if (!PORTRAIT) await point(row.getByText('Monday coffee brief').first(), { move: 800 }).catch(() => {});
  await sleep(3200);

  mark('end');
  await S('caption', null);
  await S('end');
  await sleep(3600);
}
