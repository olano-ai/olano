// The documents video: office files in the knowledge base. Corwin is given a Word lease, a PowerPoint,
// an Excel sheet, an email and an EPUB manual, then answers a question whose two halves are in two of
// them, and names both. Every kb_add_file and kb_search is the product's own tool, on real files written
// for the take (teams/documents.py). Built with MarkItDown (MIT, by Microsoft). Team: Hollin Court, made up.
export const start = '/chat/corwin';
export const ready = (app) => app.locator('textarea').last().waitFor({ timeout: 60000 });
export const brand = 'Your files, answered.';
export const keyboardWords = ['Add', 'The'];
export const captions = [
  { eyebrow: 'Documents', h1: 'Hand over<br>the files', p: 'Word, PowerPoint, Excel, email and EPUB.' },
  { eyebrow: 'Read', h1: 'Turned into<br>text, indexed', p: 'On the machine that runs Olano.' },
  { eyebrow: 'Ask', h1: 'A new chat,<br>a real problem', p: 'No file names in the question.' },
  { eyebrow: 'Answer', h1: 'One answer,<br>two files', p: 'Hollin Court is made up for this demo.' },
];
export const voice = [
  'A building office keeps its answers in five files: a lease, a slide deck, a spreadsheet, an email, and a manual.',
  'Corwin adds each one to the knowledge base. Olano turns them into text, and indexes them so they can be searched.',
  'Later, in a new chat, a tenant\'s boiler stops working. Who should they call, and who pays?',
  'The phone number was in the email. Who pays was in the lease. Corwin finds both, and says which files they came from.',
  'Olano. Your files, answered.',
];

export async function run({ app, S, sleep, point, tap, send, scrollTo, mark, PORTRAIT, K }) {
  const dwell = async (t0, ms) => { const left = ms - (Date.now() - t0) / K; if (left > 0) await sleep(left); };
  mark('files');
  let t = Date.now();
  await S('appIn');
  await sleep(300);
  await S('caption', 0);
  await sleep(700);
  await send('Add everything in the files folder to your knowledge base.', { cps: 20 });
  await app.getByText('Calling kb_add_file').first().waitFor({ timeout: 60000 });
  await dwell(t, 8400);

  mark('read');
  t = Date.now();
  await S('caption', 1);
  if (!PORTRAIT) await point(app.getByText('Calling kb_add_file').nth(2), { move: 900 }).catch(() => {});
  await app.getByText('Ask me anything about them', { exact: false }).first().waitFor({ timeout: 90000 });
  await dwell(t, 8000);

  mark('question');
  t = Date.now();
  await S('caption', 2);
  await tap(app.getByText('New chat', { exact: true }).first(), { move: 700 });
  await S('hide');
  await app.getByText('Start a conversation', { exact: false }).first().waitFor({ timeout: 30000 });
  await sleep(400);
  await send('The boiler in flat 4 has stopped. Who do I call, and do I have to pay?', { cps: 24 });
  await dwell(t, 6600);

  mark('answer');
  t = Date.now();
  await S('caption', 3);
  const last = app.getByText('boiler-contract.eml', { exact: true }).last();
  await last.waitFor({ timeout: 90000 });
  if (!PORTRAIT) await point(app.getByText('555-0142', { exact: false }).last(), { move: 900 }).catch(() => {});
  await sleep(2600);
  if (!PORTRAIT) await point(last, { move: 900 }).catch(() => {});
  await dwell(t, 8600);

  mark('end');
  await S('caption', null);
  await S('end');
  await sleep(4000);
}
