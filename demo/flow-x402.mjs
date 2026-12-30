// The x402 video: an agent buys one report for two cents of test money, after a person accepts the
// price. x402 is an open standard for paying per HTTP request (not part of Olano); the seller and
// the payment tool are the example demos/x402-paid-data in olano-ai/examples, run for real during
// the take, and the payment settles on Base Sepolia, a public test network (teams/x402.py). The
// chat is set to Manual on camera, because its default Auto mode pays without a card.
// Team: Saltmarsh Kayaks, the example's made-up kayak school.
export const start = '/chat/saltmarsh';
export const ready = (app) => app.locator('textarea').last().waitFor({ timeout: 60000 });
export const brand = 'You approve the price.';
export const keyboardWords = ['Can', 'I'];
export const captions = [
  { eyebrow: 'x402', h1: 'Pay for<br>one request', p: 'An open standard. No account with the seller.' },
  { eyebrow: 'Ask', h1: 'Is Saturday<br>any good?', p: 'This chat is set to Manual.' },
  { eyebrow: 'Price check', h1: 'It looks at<br>the price first', p: 'Checking the price spends nothing.' },
  { eyebrow: 'Your approval', h1: 'The page, the price,<br>who gets paid', p: 'Manual mode shows this card. Auto does not.' },
  { eyebrow: 'Answer', h1: 'Paid, read,<br>answered', p: 'Test money. The school and seller are made up.' },
  { eyebrow: 'Receipt', h1: 'A link to<br>the transaction', p: 'On a public test network.' },
];
export const voice = [
  'Some data costs a few cents. With x402, an open standard, your agent can pay for a single request, without opening an account.',
  'Saltmarsh Kayaks wants a slot for beginners. The chat is set to Manual, so the agent has to ask before it pays.',
  'The free page is too vague. There is a full report for sale, so the agent looks up the price.',
  'Then it stops. You see the page, the price, and who gets the money. Accept once, and it pays for this report only.',
  'The report comes back, and the agent picks the two hours with enough tide and little wind.',
  'You also get the receipt: a link to the transaction. This demo uses test money, on a public test network.',
  'Olano, with x402. You approve the price, and your agent gets the answer.',
];

export async function run({ app, page, S, sleep, tap, point, send, scrollTo, mark, PORTRAIT, K }) {
  // Real calls run at their own speed; a step that finished early is held until its line fits.
  const dwell = async (t0, ms) => { const left = ms - (Date.now() - t0) / K; if (left > 0) await sleep(left); };
  await page.evaluate(() => {
    for (let e = document.getElementById('app').parentElement; e && e !== document.body; e = e.parentElement) {
      if (getComputedStyle(e).overflow !== 'visible') e.style.overflow = 'clip';
    }
  });
  mark('what');
  let t = Date.now();
  await S('appIn');
  await sleep(300);
  await S('caption', 0);
  await sleep(900);
  const chip = app.locator('.chat-header button.chat-chip', { hasText: /^(Auto|Plan|Manual)$/ }).first();
  for (let i = 0; i < 3 && (await chip.innerText()).trim() !== 'Manual'; i++) {
    await tap(chip, { move: i ? 300 : 900 });
    await sleep(500);
  }
  if ((await chip.innerText()).trim() !== 'Manual') throw new Error('the chat did not switch to Manual');
  await send('Can I run a beginner lesson at Harwick Bay on Saturday, and what is the best two-hour slot?', { cps: 24 });
  await dwell(t, 8900);

  mark('ask');
  t = Date.now();
  await S('caption', 1);
  await app.getByText('The free page only says', { exact: false }).first().waitFor({ timeout: 90000 });
  await dwell(t, 7200);

  mark('price');
  t = Date.now();
  await S('caption', 2);
  const accept = app.getByRole('button', { name: 'Accept once' }).last();
  const looked = app.getByText('reports/harwick-bay', { exact: false }).first();
  await looked.waitFor({ timeout: 90000 });
  if (!PORTRAIT) await point(looked, { move: 900 }).catch(() => {});
  await accept.waitFor({ timeout: 90000 });
  await dwell(t, 6400);

  mark('approve');
  t = Date.now();
  await S('caption', 3);
  const card = app.locator('.approval-card').last();
  await scrollTo(card, PORTRAIT ? 200 : 260, 900).catch(() => {});
  if (!PORTRAIT) await point(card.locator('pre, code').last(), { move: 900 }).catch(() => {});
  await dwell(t, 7200);
  await tap(accept, { move: 800 });
  await app.getByText('The best two-hour slot is', { exact: false }).first().waitFor({ timeout: 120000 });

  mark('answer');
  t = Date.now();
  await S('caption', 4);
  const answer = app.getByText('The best two-hour slot is', { exact: false }).first();
  const link = app.locator('a[href*="sepolia.basescan.org/tx/"]').last();
  await link.waitFor({ timeout: 60000 });
  await sleep(600);
  await scrollTo(answer, PORTRAIT ? 260 : 300, 1000).catch(() => {});
  if (!PORTRAIT) await point(answer, { move: 900 }).catch(() => {});
  await dwell(t, 6400);

  mark('receipt');
  await S('caption', 5);
  await point(link, { move: 900 }).catch(() => {});
  await sleep(7600);

  mark('end');
  await S('caption', null);
  await S('end');
  await sleep(4200);
}
