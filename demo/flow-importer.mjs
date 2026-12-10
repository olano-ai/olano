// The importer video: moving an assistant from OpenClaw to Olano in one conversation.
// The owner of Pebblewick Pottery (a made-up studio) attaches a zip of a made-up OpenClaw home
// (assets/import/pebblewick) to AgentFather's chat. AgentFather runs the built-in olano-import
// planner, shows the plan, applies it after a yes with its own admin tools, and checks the move
// by asking Slip, the moved agent, something only its notes answer (teams/importer.py).
// Team: Pebblewick Pottery.
import path from 'node:path';
import { WORK } from './common.mjs';

const EXPORT = path.join(WORK, 'import', 'pebblewick-openclaw.zip');

export const start = '/chat/agentfather';
export const ready = (app) => app.locator('textarea').last().waitFor({ timeout: 60000 });
export const brand = 'Bring your assistant. Keep its memory.';
export const keyboardWords = ['Move', 'Yes'];
export const captions = [
  { eyebrow: 'From OpenClaw', h1: 'Bring Slip over<br>in one chat', p: 'Pebblewick Pottery is made up for this demo.' },
  { eyebrow: 'Plan first', h1: 'Nothing is written<br>until you say yes', p: 'Persona, memory, skill, schedules, channel.' },
  { eyebrow: 'Applied', h1: 'Step by step,<br>with real tools', p: "AgentFather's own admin tools." },
  { eyebrow: 'Checked', h1: 'Slip answers<br>from its own notes', p: 'The bot token goes in through a secure form.' },
];
export const voice = [
  'Pebblewick Pottery, a made-up studio, runs its assistant Slip on OpenClaw. The owner zips the OpenClaw folder and hands it to AgentFather.',
  'AgentFather reads the export and shows a plan first: the persona, the memory, a skill, the schedules and the Telegram channel. Nothing is written yet.',
  'After a yes, it applies the plan step by step with its own admin tools, and Slip joins the team.',
  'Then it checks the move. It asks Slip when the kiln fires, and Slip answers from its own notes. The bot token was never copied: it goes in through a secure form.',
  'Olano. Bring your assistant, keep its memory.',
];

export async function init(ctx, { server }) {
  const warm = await ctx.newPage();
  await warm.goto(server.base_url + '/chat/agentfather').catch(() => {});
  await warm.waitForTimeout(2500);
  await warm.close();
}

export async function run({ app, page, S, sleep, tap, point, send, scrollTo, nav, mark, PORTRAIT, K }) {
  // 0. the ask, with the export attached through the composer's own Attach button
  mark('ask');
  await S('appIn');
  await sleep(300);
  await S('caption', 0);
  await sleep(2400);
  const attach = app.locator('button.composer-attach').last();
  await point(attach, { move: 800 });
  await sleep(120);
  await S('press');
  await sleep(140);
  await S('release');
  await app.locator('.composer-box input[type=file]').last().setInputFiles(EXPORT);
  await app.getByText('pebblewick-openclaw.zip').first().waitFor({ timeout: 20000 });
  await sleep(700);
  await send('Move my OpenClaw assistant over to Olano. Here is my .openclaw folder as a zip.', { cps: 32 });
  await app.getByText('Calling execute', { exact: false }).first().waitFor({ timeout: 120000 });
  await sleep(2400);

  // 1. the plan (the planner ran for real; the reply is built from its plan.json)
  mark('plan');
  await S('caption', 1);
  await app.getByText('Shall I apply it?', { exact: false }).first().waitFor({ timeout: 180000 });
  const plan = app.getByText('comes over as a new agent', { exact: false }).last();
  await scrollTo(plan, PORTRAIT ? 140 : 200, 900).catch(() => {});
  if (!PORTRAIT) await point(plan, { move: 900 }).catch(() => {});
  await sleep(7600);

  // 2. the yes, and every plan step through the real admin tools
  mark('apply');
  await S('caption', 2);
  await send('Yes, apply it.', { cps: 26 });
  await app.getByText('Calling olano_create_agent', { exact: false }).first().waitFor({ timeout: 120000 });
  await sleep(6600);

  // 3. the check: Slip's real test turn, and the secure form for the bot token
  mark('check');
  await S('caption', 3);
  await app.getByText('Shall I delete the staging folder', { exact: false }).first().waitFor({ timeout: 300000 });
  // On a phone the quote is what matters: wait for the secure form to draw, then bring the
  // question and Slip's answer into view.
  // The chat follows the stream to the bottom until the turn ends, so scroll only after that.
  await app.locator('button.icon-btn.danger').first().waitFor({ state: 'hidden', timeout: 20000 }).catch(() => {});
  if (PORTRAIT) await sleep(500);
  const answer = PORTRAIT
    ? app.locator('blockquote').filter({ hasText: 'glaze kiln' }).last()
    : app.getByText('It answered from its moved notes', { exact: false }).last();
  await scrollTo(answer, PORTRAIT ? 275 : 200, 900).catch(() => {});
  if (!PORTRAIT) await point(answer, { move: 900 }).catch(() => {});
  if (process.env.DEMO_DEBUG) console.log('answer box', JSON.stringify(await answer.boundingBox().catch(() => null)));
  await sleep(9800);

  mark('end');
  await S('caption', null);
  await S('end');
  await sleep(4000);
}
