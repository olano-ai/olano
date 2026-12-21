// The Notion connection film: "Notion connects to Olano", in the style of a product announcement.
// Landscape only, no caption column (layout: 'wide'), a camera that pushes in on what the pointer does.
// The route is the Connections page's own Notion card (a public Notion integration's OAuth). Nothing
// is connected in this film: this machine has no Notion account and cannot reach Notion, so the take
// goes as far as the product itself goes before Notion's page: the card, Connect, Start authorization
// and the panel's "Waiting for you to approve in the browser". The card reads Not connected to the end.
// The client ID and secret typed here are placeholders, not a real integration's; the product builds
// the authorization link from them without calling Notion.
// The change of page before the last step is a cut (the moment the page takes to load is left out).
// Team: Osprey Lane Press, a small book publisher (teams/notion.py).
import { logo, opening, closing, cutTo } from './connect-film.mjs';

export const start = '/connections';
export const layout = 'wide';
export const captions = [];
export const ready = (app) => app.getByText('Microsoft 365').first().waitFor({ timeout: 90000 });
export const voice = [
  'Olano connects to Notion.',
  'On the Connections page, Notion has its own card, with the tools it brings.',
  "Press Connect, and add your Notion integration's ID and secret.",
  "Then approve on Notion's own page, where you choose the pages your agents can see.",
  'Turn on Ask before write actions, and an agent asks before it creates a page.',
  'Olano. Your agents, in your tools.',
];
const NOTION = logo('siNotion');
const CLIENT_ID = '2f6d1c84-93ab-4e07-b5d2-7c1e8a40f9b3';       // placeholder
const CLIENT_SECRET = 'placeholder-not-a-real-secret';         // placeholder; the field is masked

export async function run(t) {
  const { app, S, sleep, P, tap, point, cam, type, scrollTo, mark } = t;
  const notion = app.locator('main .card', { hasText: 'notion_search' }).last();

  mark('intro');
  await opening({ S, sleep }, { service: NOTION, title: 'Notion connects to Olano', sub: "Sign in on Notion's own page. Your agents get the tools.", hold: 900 });

  mark('card');
  await sleep(500);
  await scrollTo(notion, 190, 1200);
  await cam(notion, { scale: 1.34, ms: 1600, dy: 30 });
  await point(notion.getByText('notion_search').first(), { move: 800, dx: 70, dy: 24 });
  await sleep(1400);

  mark('connect');
  await tap(notion.getByRole('button', { name: 'Connect', exact: true }), { move: 700 });
  const start = notion.getByRole('button', { name: 'Start authorization' });
  await start.waitFor({ timeout: 30000 });
  await S('hide');
  await scrollTo(notion, 60, 800);
  const fields = notion.locator('input');
  await cam(fields.first(), { scale: 1.34, ms: 900, ay: 620 });
  await type(fields.nth(0), CLIENT_ID, { cps: 44 });
  await type(fields.nth(1), CLIENT_SECRET, { cps: 44 });
  await sleep(200);

  mark('signin');
  await tap(start, { move: 550 });
  const waiting = notion.getByText('Waiting for you to approve').first();
  await waiting.waitFor({ timeout: 30000 });
  await S('hide');
  await scrollTo(notion, -120, 800);
  const open = notion.getByText('Open authorization page').first();
  await cam(open, { scale: 1.34, ms: 1100, dx: 190, dy: 150 });
  await point(open, { move: 800 });
  await sleep(2700);

  mark('control');
  const ask = app.getByText('Ask before write actions', { exact: true }).first();
  await cutTo(t, '/agents/tamsin/overview', ask, 1500);
  await sleep(300);
  await scrollTo(ask, 330, 800);
  const sw = ask.locator('xpath=ancestor::*[.//*[@role="switch"]][1]//*[@role="switch"]').first();
  await cam(ask, { scale: 1.4, ms: 1100, dx: 300, dy: 60 });
  await S('show', ...P(0.7, 0.75));
  await tap(sw, { move: 700 });
  await sleep(1900);
  await S('hide');
  await cam(null, { ms: 1000 });

  mark('end');
  await closing({ S, sleep }, { service: NOTION, hold: 2600 });
}
