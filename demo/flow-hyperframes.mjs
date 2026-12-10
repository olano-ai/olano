// The hyperframes video: HyperFrames (HTML rendered to video, an open source project by HeyGen,
// Apache-2.0, not part of Olano) as two Agent Skills in Olano's skills catalog, olano-ai/skills.
// AgentFather installs them with the product's own installer, which scans each skill before
// copying it, and Rory uses them to write, check and render a real vertical promo: the
// HyperFrames CLI runs through the product's own shell path during the take and the MP4 on screen
// is the one it rendered (teams/hyperframes.py). Nobody answers the skill's usage-note question,
// so nothing is sent to HeyGen. Team: Starling Roller Rink, made up for this demo.
// Needs Docker, network access (GitHub, PyPI once, the npm registry, cdn.jsdelivr.net) and Node.js.
// Record at SLOW=8: the scan and the render run at their own speed, so a higher SLOW keeps them short.
export const start = '/chat/agentfather';
export const ready = (app) => app.locator('textarea').last().waitFor({ timeout: 60000 });
export const brand = 'Videos, made by your agents.';
export const keyboardWords = ['Install', 'Make'];
export const captions = [
  { eyebrow: 'HyperFrames', h1: 'Install a skill<br>in one message', p: 'Open source, by HeyGen.' },
  { eyebrow: 'Checked first', h1: 'It reads what<br>it installs', p: 'Skills, license and the exact commit.' },
  { eyebrow: 'Your approval', h1: 'Nothing installs<br>until you say so', p: 'This chat is set to Manual.' },
  { eyebrow: 'Security scan', h1: 'Every file read<br>before it lands', p: 'The findings come back with the install.' },
  { eyebrow: 'The brief', h1: 'Ask for<br>a video', p: "Rory runs the rink's social posts." },
  { eyebrow: 'Following the skill', h1: 'It writes, checks<br>and renders', p: 'Real commands: a headless browser, then FFmpeg.' },
  { eyebrow: 'Delivered', h1: 'A finished<br>video in chat', p: 'Saved in the workspace too.' },
  { eyebrow: 'Watch', h1: 'Rendered by<br>the agent', p: 'Starling Roller Rink is made up for this demo.' },
];
export const voice = [
  "HyperFrames, open source from HeyGen, turns a web page into a video. At Starling, a roller rink, the owner asks AgentFather to install the HyperFrames skills from Olano's catalog.",
  'Before installing anything, AgentFather reads the catalog: the skills inside, their license, and the exact commit.',
  'With this chat set to Manual, nothing installs until you accept.',
  'Then a security scan reads every file in both skills before anything is copied, and lists what it found next to the install.',
  "Now Rory, who runs the rink's socials, gets the brief: a short promo for Friday disco skate.",
  'Rory follows the skill. It asks before sending HyperFrames a usage note, and with no yes, nothing is sent. Then it writes the scenes as a web page, checks them, and renders them in a real browser.',
  "The finished video lands right in the chat, and in Rory's workspace.",
  'Disco skate at Starling, ending big on free skate hire. Every frame rendered by an Olano agent.',
  'Olano, with HyperFrames. Ask for a video, get a video.',
];

/** The dev server compiles a page's code on its first visit: open Rory's chat once, off camera. */
export async function init(ctx, { server }) {
  const warm = await ctx.newPage();
  for (const p of ['/chat/rory', '/chat/agentfather']) {
    await warm.goto(server.base_url + p).catch(() => {});
    await warm.waitForTimeout(2500);
  }
  await warm.close();
}

export async function run({ app, page, S, sleep, tap, point, send, scrollTo, nav, mark, PORTRAIT, K }) {
  // Real work (the scan, the render) runs at its own speed; a step whose work finished early is held
  // until its voice line fits (ms of video time since the step's mark).
  const dwell = async (t0, ms) => { const left = ms - (Date.now() - t0) / K; if (left > 0) await sleep(left); };
  // The chat brings an approval card into view with scrollIntoView, which also scrolls the frames
  // around the app: the stage's own boxes around the app do not scroll.
  await page.evaluate(() => {
    for (let e = document.getElementById('app').parentElement; e && e !== document.body; e = e.parentElement) {
      if (getComputedStyle(e).overflow !== 'visible') e.style.overflow = 'clip';
    }
  });
  // 0. the ask
  mark('ask');
  let t = Date.now();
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
  await send("Install the HyperFrames video skills for the whole team, from Olano's catalog olano-ai/skills at commit db24699.", { cps: 30 });
  await app.getByText('Calling olano_list_repo_skills').first().waitFor({ timeout: 90000 }).catch(() => {});

  // 1. what it found, from the real listing
  await app.getByText("I read Olano's skills catalog", { exact: false }).first().waitFor({ timeout: 180000 });
  await dwell(t, 13700);
  mark('check');
  await S('caption', 1);
  await app.getByText('May I install', { exact: false }).first().waitFor({ timeout: 60000 });
  const found = app.getByText('A video needs two', { exact: false }).first();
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
  await sleep(3000);
  await tap(accept, { move: 800 });

  // 3. the real scan, then the install
  mark('scan');
  t = Date.now();
  await S('caption', 3);
  const done = app.getByText('for every agent', { exact: false }).first();
  await done.waitFor({ timeout: 400000 });
  await scrollTo(done, PORTRAIT ? 200 : 260, 900).catch(() => {});
  if (!PORTRAIT) await point(done, { move: 900 }).catch(() => {});
  await sleep(3400);
  await dwell(t, 9800);

  // 4. the brief, to Rory
  mark('brief');
  await S('caption', 4);
  await nav('/chat/rory', { click: false });
  await app.locator('textarea').last().waitFor({ timeout: 30000 });
  await sleep(500);
  await send('Make a 12-second vertical promo with the HyperFrames skill: Friday disco skate, lights down at 7 pm till 10, all ages, skate hire free. End big on the free skates.', { cps: 36 });
  await app.getByText('Calling read_file').first().waitFor({ timeout: 120000 });

  // 5. the work: the skill's guide, the page, its check (every command runs for real)
  mark('work');
  t = Date.now();
  await S('caption', 5);
  // The skill's usage-note question, asked in the reply; nobody answers it, so nothing is sent.
  const ask = app.getByText('May I send HyperFrames a usage note', { exact: false }).first();
  await ask.waitFor({ timeout: 120000 });
  if (!PORTRAIT) await point(ask, { move: 900 }).catch(() => {});
  const render = app.getByText('render -o disco-skate.mp4', { exact: false }).first();
  await render.waitFor({ timeout: 300000 });
  if (!PORTRAIT) await point(render, { move: 900 }).catch(() => {});
  // The render (HyperFrames CLI, for real) is over in a few seconds at this SLOW; the step holds
  // until its voice line fits.
  await app.getByText('Your promo is ready', { exact: false }).first().waitFor({ timeout: 700000 });
  await dwell(t, 14000);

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
  await sleep(3000);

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
