// The hyperframes video: community Agent Skills from GitHub, used for real. AgentFather installs the
// HyperFrames skills (heygen-com/hyperframes, Apache-2.0, an open source project by HeyGen, not part
// of Olano) with the product's own installer, and Mira uses them to write, check and render a real
// vertical promo: the HyperFrames CLI runs through the product's own shell path during the take
// and the MP4 on screen is the one it rendered (teams/hyperframes.py). Team: Crimpwell Bouldering.
// Needs network access (GitHub, the npm registry, cdn.jsdelivr.net) and Node.js.
export const start = '/chat/agentfather';
export const ready = (app) => app.locator('textarea').last().waitFor({ timeout: 60000 });
export const brand = 'Videos, made by your agents.';
export const keyboardWords = ['Install', 'Make'];
export const captions = [
  { eyebrow: 'HyperFrames', h1: 'Install a skill<br>in one message', p: 'Open source, by HeyGen.' },
  { eyebrow: 'Checked first', h1: 'It reads what<br>it installs', p: 'Skills, license and the exact commit.' },
  { eyebrow: 'Your approval', h1: 'Nothing installs<br>until you say so', p: 'This chat is set to Manual.' },
  { eyebrow: 'The brief', h1: 'Ask for<br>a video', p: "Mira runs the gym's social posts." },
  { eyebrow: 'Following the skill', h1: 'It writes and<br>checks the page', p: "Real commands, in Mira's workspace." },
  { eyebrow: 'Rendering', h1: 'Frame by frame,<br>in a browser', p: 'A headless Chromium, then FFmpeg.' },
  { eyebrow: 'Delivered', h1: 'A finished<br>video in chat', p: 'Saved in the workspace too.' },
  { eyebrow: 'Watch', h1: 'Rendered by<br>the agent', p: 'Every frame from its own page.' },
];
export const voice = [
  'HyperFrames, open source from HeyGen, turns a web page into a video. At Crimpwell, a climbing gym, the owner asks AgentFather to install the HyperFrames skills.',
  'Before installing anything, AgentFather reads the repository: the skills inside, their license, and the exact commit.',
  'With this chat set to Manual, the install waits for your yes. One tap, and both skills are ready for every agent on the team.',
  "Now Mira, who runs the gym's socials, gets the brief: a short promo for late nights.",
  'Mira follows the skill: it reads the guide, writes the scenes as a web page, and checks them.',
  'Then HyperFrames renders that page in a real browser, frame by frame, and encodes the video.',
  "The finished video lands right in the chat, and in Mira's workspace.",
  'Late nights at Crimpwell, ending big on a free first climb. Every frame rendered by an Olano agent.',
  'Olano, with HyperFrames. Ask for a video, get a video.',
];

/** The dev server compiles a page's code on its first visit: open Mira's chat once, off camera. */
export async function init(ctx, { server }) {
  const warm = await ctx.newPage();
  for (const p of ['/chat/mira', '/chat/agentfather']) {
    await warm.goto(server.base_url + p).catch(() => {});
    await warm.waitForTimeout(2500);
  }
  await warm.close();
}

export async function run({ app, page, S, sleep, tap, point, send, scrollTo, nav, mark, PORTRAIT, K }) {
  // The chat brings an approval card into view with scrollIntoView, which also scrolls the frames
  // around the app: the stage's own boxes around the app do not scroll.
  await page.evaluate(() => {
    for (let e = document.getElementById('app').parentElement; e && e !== document.body; e = e.parentElement) {
      if (getComputedStyle(e).overflow !== 'visible') e.style.overflow = 'clip';
    }
  });
  // 0. the ask
  mark('ask');
  await S('appIn');
  await sleep(300);
  await S('caption', 0);
  await sleep(1600);
  // Set this chat to Manual on camera: in the chat's default Auto mode the install is approved
  // without a card, and serve.py refuses to show a card the product would not raise.
  const chip = app.locator('.chat-header button.chat-chip', { hasText: /^(Auto|Plan|Manual)$/ }).first();
  for (let i = 0; i < 3 && (await chip.innerText()).trim() !== 'Manual'; i++) {
    await tap(chip, { move: i ? 300 : 800 });
    await sleep(500);
  }
  if ((await chip.innerText()).trim() !== 'Manual') throw new Error('the chat did not switch to Manual');
  await sleep(300);
  await send('Install the HyperFrames video skills for the whole team, from heygen-com/hyperframes at release v0.10.30.', { cps: 30 });
  await app.getByText('Calling olano_list_repo_skills').first().waitFor({ timeout: 90000 }).catch(() => {});

  // 1. what it found, from the real listing
  await app.getByText('I read the repository', { exact: false }).first().waitFor({ timeout: 180000 });
  mark('check');
  await S('caption', 1);
  await app.getByText('May I install', { exact: false }).first().waitFor({ timeout: 60000 });
  const found = app.getByText('in its skills folder', { exact: false }).first();
  await scrollTo(found, PORTRAIT ? 160 : 200, 900).catch(() => {});
  if (!PORTRAIT) await point(found, { move: 900 }).catch(() => {});
  await sleep(PORTRAIT ? 5600 : 5800);

  // 2. the approval, then the real install
  const accept = app.getByRole('button', { name: 'Accept once' }).last();
  await accept.waitFor({ timeout: 120000 });
  mark('approve');
  await S('caption', 2);
  await sleep(500);
  const card = app.locator('.approval-card').last();
  await scrollTo(card, PORTRAIT ? 230 : 280, 800).catch(() => {});
  if (!PORTRAIT) await point(card.locator('pre, code').first(), { move: 900 }).catch(() => {});
  await sleep(2600);
  await tap(accept, { move: 800 });
  await S('hide');
  await app.getByText('for every agent', { exact: false }).first().waitFor({ timeout: 180000 });
  await sleep(3400);

  // 3. the brief, to Mira
  mark('brief');
  await S('caption', 3);
  await nav('/chat/mira', { click: false });
  await app.locator('textarea').last().waitFor({ timeout: 30000 });
  await sleep(500);
  await send('Make a 12-second vertical promo with the HyperFrames skill: our late nights this winter, open till 11 pm Thursday to Sunday, first climb free. End big on the free climb.', { cps: 36 });
  await app.getByText('Calling read_file').first().waitFor({ timeout: 120000 });

  // 4. the work: the skill's guide, the page, its check (every command runs for real)
  mark('work');
  await S('caption', 4);
  const render = app.getByText('render -o late-nights.mp4', { exact: false }).first();
  await render.waitFor({ timeout: 300000 });

  // 5. the render, by the HyperFrames CLI, for real
  mark('render');
  await S('caption', 5);
  if (!PORTRAIT) await point(render, { move: 900 }).catch(() => {});
  await app.getByText('Your promo is ready', { exact: false }).first().waitFor({ timeout: 700000 });

  // 6. the reply and the video in chat
  mark('video');
  await S('caption', 6);
  const inline = app.locator('video.chat-media-video').last();
  await inline.waitFor({ timeout: 120000 });
  // Wait for the player to hold its first frame, and for the same element over three looks in a
  // row (the chat settles the turn after the reply), before bringing it into view.
  for (let i = 0, same = 0; i < 60 && same < 3; i++) {
    const ok = await inline.evaluate((v) => {
      const seen = (window.__demoSeen ??= new WeakSet());
      const again = seen.has(v);
      seen.add(v);
      return again && v.readyState >= 2;
    }).catch(() => false);
    same = ok ? same + 1 : 0;
    await sleep(150);
  }
  await scrollTo(inline, PORTRAIT ? 110 : 120, 1100).catch(() => {});
  if (!PORTRAIT) await point(inline, { move: 800 }).catch(() => {});
  await sleep(2400);

  // 7. play it in the chat with a real click (a <video> is not slowed by the page clock: 1/K speed)
  mark('watch');
  await S('caption', 7);
  await inline.evaluate((v, k) => { v.playbackRate = 1 / k; }, K);
  await tap(inline, { move: 700, dispatch: false });
  await S('hide');
  if (!PORTRAIT) await page.mouse.move(4, 4);
  await sleep(12600);

  mark('end');
  await S('caption', null);
  await S('end');
  await sleep(3800);
}
