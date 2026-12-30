// The graphiti video: Graphiti (getzep/graphiti, Apache-2.0, by Zep, not made by Olano) keeps dates on
// a customer's contract terms. An amendment is filed in one chat; in a new chat the agent answers which
// fee and payment deadline applied to two disputed invoices. Every Graphiti call is real, against a
// server on this machine, and the reply is built from what came back (teams/graphiti.py). Team: Rowan
// Street Coffee, made up; the same customer as the example mcp/graphiti in olano-ai/examples.
export const start = '/chat/rowan';
export const ready = (app) => app.locator('textarea').last().waitFor({ timeout: 60000 });
export const brand = 'What was true, and when.';
export const keyboardWords = ['File', 'They'];
export const captions = [
  { eyebrow: 'Graphiti', h1: 'Facts<br>with dates', p: 'An open source knowledge graph you run.' },
  { eyebrow: 'File', h1: 'A new term<br>replaces the old', p: 'The old one is kept, with an end date.' },
  { eyebrow: 'Ask', h1: 'Which terms<br>applied then?', p: 'A new chat, with no history.' },
  { eyebrow: 'Answer', h1: 'The right fee<br>for each month', p: 'Rowan Street Coffee is made up for this demo.' },
];
export const voice = [
  'A coffee supplier agrees a new fee with a customer. Rowan, the account agent, is asked to file it.',
  'Rowan looks up the fee in force, then files the new one in Graphiti, a knowledge graph that keeps dates on every fact. The old fee isn\'t erased. It gets an end date.',
  'Later, in a new chat, the customer disputes two old invoices. Which fee and which deadline applied at the time?',
  'Rowan searches the graph, and gives each invoice the terms of its own month, next to the terms that apply today.',
  'Olano, with Graphiti. What was true, and when.',
];

export async function run({ app, S, sleep, point, tap, send, scrollTo, mark, PORTRAIT, K }) {
  const dwell = async (t0, ms) => { const left = ms - (Date.now() - t0) / K; if (left > 0) await sleep(left); };
  mark('ask');
  let t = Date.now();
  await S('appIn');
  await sleep(300);
  await S('caption', 0);
  await sleep(700);
  await send('File this for Fennimore Studio. Amendment 2: from 1 July 2026 the fee is $1,540 per month, for a 12-month commitment.', { cps: 30 });
  await app.getByText('Calling search_memory_facts').first().waitFor({ timeout: 60000 });
  await dwell(t, 7000);

  mark('file');
  t = Date.now();
  await S('caption', 1);
  const add = app.getByText('Calling add_memory').first();
  await add.waitFor({ timeout: 60000 });
  if (!PORTRAIT) await point(add, { move: 900 }).catch(() => {});
  const filed = app.getByText('It replaces the earlier', { exact: false }).first();
  await filed.waitFor({ timeout: 60000 });
  await sleep(2500);
  if (!PORTRAIT) await point(filed, { move: 900 }).catch(() => {});
  await dwell(t, 10800);

  mark('question');
  t = Date.now();
  await S('caption', 2);
  await tap(app.getByText('New chat', { exact: true }).first(), { move: 700 });
  await S('hide');
  await app.getByText('Start a conversation', { exact: false }).first().waitFor({ timeout: 30000 });
  await sleep(400);
  await send('They are disputing two invoices, August 2025 and January 2026. What fee and payment deadline applied to each?', { cps: 32 });
  await dwell(t, 7800);

  mark('answer');
  t = Date.now();
  await S('caption', 3);
  const last = app.getByText('Each date comes from', { exact: false }).first();
  await last.waitFor({ timeout: 120000 });
  const row = app.getByText('August 2025', { exact: true }).last();
  await scrollTo(row, PORTRAIT ? 260 : 320, 900).catch(() => {});
  if (!PORTRAIT) await point(row, { move: 900 }).catch(() => {});
  await sleep(5000);
  await dwell(t, 9000);

  mark('end');
  await S('caption', null);
  await S('end');
  await sleep(4000);
}
