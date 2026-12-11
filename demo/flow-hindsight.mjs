// The Hindsight video: Hindsight (an open-source memory server, not part of Olano) runs in Docker
// on this machine, and one of its memory banks is Kestrel's remote (HTTP) MCP server, with three of
// its tools on. An earlier conversation retained a new member's details there; Kestrel's own
// memory file does not hold them; a new chat recalls them from Hindsight (teams/hindsight.py: every
// recall and retain is a real call to the bank, and the reply lists what Hindsight returned).
// Team: Larkspur Bouldering.
const FIRST_THREAD = '5d0c8e1a-7b42-4f19-a6e3-91c2d4f7b830';
export const start = '/agents/kestrel/mcp';
export const ready = (app) => app.getByText('larkspur-front-desk').first().waitFor({ timeout: 60000 });
export const brand = 'Memory in a server you run.';
export const keyboardWords = ['"Hi,"', 'Hi,', 'H'];
export const captions = [
  { eyebrow: 'Memory server', h1: 'Hindsight,<br>on this machine', p: 'One memory bank, as an MCP server.' },
  { eyebrow: 'Earlier', h1: 'Told<br>once', p: 'Larkspur Bouldering is made up for this demo.' },
  { eyebrow: 'Its own files', h1: 'Not in<br>MEMORY.md', p: 'The tools that write there are off.' },
  { eyebrow: 'New chat', h1: 'No history,<br>still known', p: 'Recalled from Hindsight.' },
];
export const voice = [
  'Hindsight is an open-source memory server you run yourself. Kestrel, the front desk at a climbing gym, uses one memory bank as an MCP server.',
  'Earlier, a new member told Kestrel about himself, and Kestrel saved it to Hindsight with retain.',
  "None of it is in Kestrel's own memory file. The tools that write there are switched off.",
  'Now a new chat, with no history. Kestrel recalls the member from Hindsight, and answers with what he said last time.',
  'Olano. Memory in a server you run.',
];

export async function run({ app, S, sleep, tap, send, scroll, scrollTo, nav, mark, PORTRAIT }) {
  // 0. the bank, connected as a remote MCP server
  mark('server');
  await S('appIn');
  await sleep(300);
  await S('caption', 0);
  await sleep(2400);
  const row = app.getByText('larkspur-front-desk').first();
  await scrollTo(row, PORTRAIT ? 300 : 260, 900).catch(() => {});
  await sleep(PORTRAIT ? 2600 : 3000);
  // the three tools left on: recall, reflect, retain (the list is alphabetical)
  const kept = app.locator('code', { hasText: /^recall$/ }).first();
  await scrollTo(kept, PORTRAIT ? 330 : 360, 1100);
  await sleep(PORTRAIT ? 2600 : 2800);

  // 1. the earlier conversation: recall found nothing, retain saved the details
  mark('earlier');
  await S('caption', 1);
  await nav('/chat/kestrel?thread=' + FIRST_THREAD, { click: false });
  await app.getByText('passed Thursday evening to the desk').first().waitFor({ timeout: 30000 });
  await S('hide');
  if (PORTRAIT) {
    // the phone's header covers the top of the thread: bring the member's message under it
    await sleep(1200);
    // the chat opens at its end: scroll the thread back to its start
    await scroll(-2000, 900);
    await sleep(4100);
  } else {
    await sleep(6600);
  }

  // 2. Kestrel's own memory file holds nothing about the member
  mark('files');
  await S('caption', 2);
  await nav('/memory');
  await app.locator('main').first().waitFor({ timeout: 30000 });
  await sleep(6600);

  // 3. a new chat: recall from Hindsight
  mark('recall');
  await S('caption', 3);
  await nav('/chat/kestrel');
  await app.locator('textarea').last().waitFor({ timeout: 30000 });
  await sleep(600);
  await tap(app.locator('button[aria-label="New chat"]').first(), { move: 600 });
  await sleep(600);
  await send("Hi, Jonah Ashby here. Can you get me into Saturday's technique clinic?", { cps: 30 });
  await app.getByText("Here's what I have from your last visit").first().waitFor({ timeout: 90000 });
  await app.locator('button.icon-btn.danger').first().waitFor({ state: 'hidden', timeout: 60000 }).catch(() => {});
  await S('hide');
  await scrollTo(app.getByText("Here's what I have from your last visit").last(), PORTRAIT ? 275 : 200, 1000).catch(() => {});
  await sleep(PORTRAIT ? 6400 : 6400);

  mark('end');
  await S('caption', null);
  await S('end');
  await sleep(3800);
}
