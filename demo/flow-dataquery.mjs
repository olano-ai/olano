// The dataquery video: Olano's read-only data_query tool answers a question from two files. Tally reads
// a CSV with tens of thousands of orders and an Excel sheet of targets, joins them, and draws the chart.
// Every call is the product's own tool, run during the take, and the reply is built from the rows that
// came back (teams/dataquery.py). Built on DuckDB (MIT, not made by Olano). Team: Larkfield Toys, made up.
export const start = '/chat/tally';
export const ready = (app) => app.locator('textarea').last().waitFor({ timeout: 60000 });
export const brand = 'Ask your files.';
export const keyboardWords = ['Which'];
export const captions = [
  { eyebrow: 'Data files', h1: 'Two files,<br>one question', p: 'A CSV of orders, an Excel sheet of targets.' },
  { eyebrow: 'Query', h1: 'Every row<br>is counted', p: 'SQL on the files, built on DuckDB.' },
  { eyebrow: 'Answer', h1: 'Two regions<br>missed', p: 'The table comes from the query.' },
  { eyebrow: 'Chart', h1: 'Same numbers,<br>as a picture', p: 'Larkfield Toys is made up for this demo.' },
];
export const voice = [
  'A toy wholesaler has a year of orders in one file, and its sales targets in another. Which regions fell short?',
  'Tally, the sales analyst, looks at both files first. Then it joins them with one query. It reads every row, and it can\'t change your files.',
  'Two regions missed their target, and the table shows by how much.',
  'The chart is drawn from the same result, so nobody typed the numbers in by hand.',
  'Olano. Ask your files.',
];

export async function run({ app, S, sleep, point, send, scrollTo, mark, PORTRAIT, K }) {
  const dwell = async (t0, ms) => { const left = ms - (Date.now() - t0) / K; if (left > 0) await sleep(left); };
  mark('ask');
  let t = Date.now();
  await S('appIn');
  await sleep(300);
  await S('caption', 0);
  await sleep(700);
  await send('Which regions missed their sales target this year, and by how much? Use orders.csv and targets.xlsx, and draw me a chart.', { cps: 32 });
  await app.getByText('Calling data_query').first().waitFor({ timeout: 60000 });
  await dwell(t, 7600);

  mark('query');
  t = Date.now();
  await S('caption', 1);
  const join = app.getByText('Calling data_query').nth(1);
  await join.waitFor({ timeout: 60000 });
  if (!PORTRAIT) await point(join, { move: 900 }).catch(() => {});
  const lead = app.getByText('missed the target', { exact: false }).first();
  await lead.waitFor({ timeout: 90000 });
  await dwell(t, 9800);

  mark('answer');
  t = Date.now();
  await S('caption', 2);
  await app.getByText('Saved:', { exact: false }).last().waitFor({ timeout: 60000 });
  await scrollTo(lead, PORTRAIT ? 200 : 170, 900).catch(() => {});
  if (!PORTRAIT) await point(app.getByText('South', { exact: true }).last(), { move: 900 }).catch(() => {});
  await dwell(t, 5600);

  mark('chart');
  t = Date.now();
  await S('caption', 3);
  const pic = app.locator('img[src*="targets-by-region"]').last();
  await pic.waitFor({ timeout: 30000 });
  await scrollTo(pic, PORTRAIT ? 200 : 150, 1000).catch(() => {});
  if (!PORTRAIT) await point(pic, { move: 900 }).catch(() => {});
  await dwell(t, 6800);

  mark('end');
  await S('caption', null);
  await S('end');
  await sleep(4000);
}
