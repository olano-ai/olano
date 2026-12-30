// The sitecrawl video: an agent reads a website into its knowledge base and answers from it. Sable
// crawls Olano's own public docs with kb_add_site, live during the take, then answers a how-to question
// and names the page (teams/sitecrawl.py). Team: Pellworm IT, made up.
export const start = '/chat/sable';
export const ready = (app) => app.locator('textarea').last().waitFor({ timeout: 60000 });
export const brand = 'From website to answers.';
export const keyboardWords = ['Add', 'Can'];
export const captions = [
  { eyebrow: 'Websites', h1: 'One link<br>is enough', p: 'Your docs, your help pages, your handbook.' },
  { eyebrow: 'Read', h1: 'It follows<br>the links', p: 'It stays on that part of the site.' },
  { eyebrow: 'Done', h1: 'Every page<br>is listed', p: 'You set how many it may read.' },
  { eyebrow: 'Ask', h1: 'An answer,<br>with its page', p: 'Pellworm IT is made up for this demo.' },
];
export const voice = [
  'The answers your team needs are often on a website already. So give your agent the link, and a page limit.',
  'Sable, the help desk agent, opens the first page and follows its links. It keeps to the site\'s own rules for robots, and it needs no key.',
  'When it\'s done, it lists every page it read.',
  'Now ask a question. The answer quotes the page, and tells you where to find it.',
  'Olano. From website to answers.',
];

export async function run({ app, S, sleep, point, send, scrollTo, mark, PORTRAIT, K }) {
  const dwell = async (t0, ms) => { const left = ms - (Date.now() - t0) / K; if (left > 0) await sleep(left); };
  mark('link');
  let t = Date.now();
  await S('appIn');
  await sleep(300);
  await S('caption', 0);
  await sleep(700);
  await send('Add https://docs.olano.ai/latest/dashboard/ to your knowledge base, up to 8 pages.', { cps: 26 });
  await app.getByText('Calling kb_add_site').first().waitFor({ timeout: 60000 });
  await dwell(t, 7400);

  mark('crawl');
  t = Date.now();
  await S('caption', 1);
  if (!PORTRAIT) await point(app.getByText('Calling kb_add_site').first(), { move: 900 }).catch(() => {});
  const done = app.getByText('I can answer from them now', { exact: false }).first();
  await done.waitFor({ timeout: 180000 });
  await dwell(t, 9600);

  mark('pages');
  t = Date.now();
  await S('caption', 2);
  await sleep(900);
  if (!PORTRAIT) await point(app.getByText('/dashboard/chat/', { exact: false }).last(), { move: 900 }).catch(() => {});
  await dwell(t, 4600);

  mark('ask');
  t = Date.now();
  await S('caption', 3);
  await send('Can I pin an agent to the top of the list?', { cps: 24 });
  const from = app.getByText('The docs say', { exact: false }).first();
  await from.waitFor({ timeout: 90000 });
  await sleep(1500);
  await scrollTo(from, PORTRAIT ? 260 : 320, 900).catch(() => {});
  if (!PORTRAIT) await point(from, { move: 900 }).catch(() => {});
  await dwell(t, 9000);

  mark('end');
  await S('caption', null);
  await S('end');
  await sleep(4000);
}
