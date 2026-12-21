// The Stripe connection film: "Stripe connects to Olano", in the style of a product announcement.
// Landscape only, no caption column (layout: 'wide'), a camera that pushes in on what the pointer does.
// The route is the real one: Olano's Stripe toolkit reads STRIPE_API_KEY from the vault. In the take
// the key is saved through the Vault page's own form (Olano's Stripe SANDBOX key, pasted into the
// masked Value field, never shown), the toolkit's eight tools turn Ready and are added to the agent,
// and the agent's balance step is the product's own stripe_get_balance against Stripe's API.
// Each change of page is a cut (the moment a page takes to load is left out). One cut skips more: the way back from the Vault to the Tools tab's Stripe toolkit (a page reload, which the Tools
// tab needs before it notices a key saved elsewhere, and two clicks) is not shown.
// Team: Maple & Thimble, a sewing-pattern shop (teams/stripe.py).
import { logo, opening, closing, cutTo } from './connect-film.mjs';

const KEY = process.env.OLANO_STRIPE_SANDBOX_SECRET_KEY || '';
if (!KEY.startsWith('sk_test_')) throw new Error('flow-stripe needs OLANO_STRIPE_SANDBOX_SECRET_KEY (a test-mode key, sk_test_...)');

export const start = '/agents/odette/tools';
export const layout = 'wide';
export const captions = [];
export const ready = (app) => app.getByText('TOOLKITS').first().waitFor({ timeout: 90000 });
export const voice = [
  'Olano connects to Stripe.',
  'The Stripe toolkit: eight tools, waiting for one key.',
  'Save your Stripe key in the vault, where it is stored encrypted.',
  'Now every tool is ready. Add them to Odette.',
  'Ask a question, and Odette reads the answer from Stripe.',
  'Turn on Ask before write actions, and Odette asks before creating an invoice.',
  'Olano. Your agents, in your tools.',
];
const STRIPE = logo('siStripe');

export async function run(t) {
  const { page, app, S, sleep, P, tap, point, cam, type, send, scrollTo, nav, openApp, mark, skip } = t;
  // The Tools tab's Stripe toolkit: the rail's full list, then its Stripe row
  const toolkit = async () => {
    await app.getByText('TOOLKITS').first().waitFor({ timeout: 90000 });
    await app.getByText(/Show all \(\d+\)/).first().click();
    await app.locator('button', { hasText: /^stripe/ }).first().click();
    await app.getByText('stripe_get_balance').first().waitFor({ timeout: 30000 });
    await scrollTo(app.getByText('8 matches').first(), 205, 30);
  };
  const TOOLS = P(0.70, 0.40);        // the toolkit's cards

  mark('intro');
  const card = opening({ S, sleep }, { service: STRIPE, title: 'Stripe connects to Olano', sub: 'One key in the vault. Eight tools for your agents.', hold: 900 });
  await toolkit();
  await card;

  mark('tools');
  await sleep(500);
  await cam(TOOLS, { scale: 1.34, ms: 1900 });
  await point(app.getByText('STRIPE_API_KEY').first(), { move: 800 });
  await sleep(1700);

  mark('vault');
  const add = app.getByRole('button', { name: 'New secret' });
  await cutTo(t, '/vault', add);
  await sleep(500);
  await S('show', ...P(0.6, 0.3));
  await tap(add, { move: 500 });
  const d = app.locator('[role=dialog]').first();
  const value = d.locator('input[type=password]');
  await value.waitFor({ timeout: 30000 });
  await cam(value, { scale: 1.34, ms: 900, ay: 600 });
  await type(d.locator('input').first(), 'STRIPE_API_KEY', { cps: 34 });
  await tap(value, { move: 380 });
  await value.focus();
  await sleep(150);
  await page.keyboard.insertText(KEY);        // pasted; the field is masked
  await sleep(450);
  const save = d.getByRole('button', { name: 'Add secret' });
  await cam(save, { scale: 1.34, ms: 750, ay: 820, dx: -160 });
  await tap(save, { move: 400 });
  const row = app.locator('main').getByText('STRIPE_API_KEY', { exact: true }).first();
  await row.waitFor({ timeout: 30000 });
  await S('hide');
  await cam(row, { scale: 1.34, ms: 800, dx: 220 });
  await sleep(600);

  // cut: back to the agent's Tools tab and its Stripe toolkit
  skip(true);
  await openApp('/agents/odette/tools', ready);       // a reload: the tab's key status is read once per page load
  await toolkit();
  await cam(null, { ms: 1 });
  await cam(TOOLS, { scale: 1.34, ms: 1 });
  await sleep(150);
  skip(false);

  mark('ready');
  await sleep(1300);
  const all = app.getByRole('button', { name: 'Add all', exact: true });
  await S('show', ...P(0.72, 0.62));
  await tap(all, { move: 700 });
  await app.locator('input[type=checkbox]:checked, [aria-checked=true]').first().waitFor({ timeout: 15000 }).catch(() => {});
  await S('hide');
  await sleep(1500);

  mark('ask');
  await cutTo(t, '/chat/odette', app.locator('textarea').last());
  await sleep(400);
  await S('show', ...P(0.6, 0.6));
  await send('What is our Stripe balance?', { cps: 34 });
  const said = app.getByText('Nothing was changed').first();
  await said.waitFor({ timeout: 90000 });
  await cam(said, { scale: 1.4, ms: 1100, dy: -70, dx: 60 });
  await sleep(1300);

  mark('control');
  const ask = app.getByText('Ask before write actions', { exact: true }).first();
  await cutTo(t, '/agents/odette/overview', ask, 1500);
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
  await closing({ S, sleep }, { service: STRIPE, hold: 2600 });
}
