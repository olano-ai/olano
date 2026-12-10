// The Kokoro video: speech made on your own machine. Kokoro-FastAPI (Kokoro-82M, open weights)
// runs in Docker on this machine and Config, Speech points Olano's text-to-speech at it with the
// Custom (self-hosted) provider. The section's voice preview is a real synthesis call; Tern's
// text_to_speech is the product's own tool, run for real, saving a relative path inside its
// workspace, and the chat shows the file it names. Team: Wrackline Sea Kayaks (teams/kokoro.py).
const DATE = new Date(Date.now() + 864e5).toISOString().slice(0, 10);
const CLIP = `voice/${DATE}-launch-briefing.ogg`;

export const start = '/config';
export const ready = (app) => app.getByTestId('voice-preview').waitFor({ state: 'attached', timeout: 60000 });
// The sample plays in the recording browser, which has no sound device to unlock.
export const chromeArgs = ['--autoplay-policy=no-user-gesture-required'];
export const brand = 'A voice made on your machine.';
export const keyboardWords = ['"Please"', 'Please', 'Pl'];
export const captions = [
  { eyebrow: 'Config, Speech', h1: 'Kokoro,<br>on this machine', p: 'Custom (self-hosted), no API key.' },
  { eyebrow: 'Ask', h1: "Tomorrow's<br>briefing", p: 'Wrackline Sea Kayaks is made up for this demo.' },
  { eyebrow: 'Tools', h1: 'Notes in,<br>speech out', p: 'text_to_speech, through the container.' },
  { eyebrow: 'Voice note', h1: 'Ready to<br>send', p: "Saved in the agent's workspace." },
];
export const voice = [
  'Kokoro is a small open-weight voice model. Here it runs in a container on this machine, and Config, Speech points Olano at it, as a custom self-hosted provider. The preview reads a sample.',
  "Tern runs the trip desk at a sea-kayak hire. Ask for tomorrow's launch briefing.",
  "Tern reads tomorrow's trip notes, writes a short script, and turns it into speech through Kokoro.",
  'The chat shows the voice note with a player, and the file is saved in the workspace, ready to send.',
  'Olano. A voice made on your machine.',
];

export async function run({ app, S, sleep, tap, point, send, scrollTo, nav, mark, PORTRAIT }) {
  // 0. Config, Speech: Custom (self-hosted) pointed at the container; the voice preview, for real
  mark('config');
  await S('appIn');
  await sleep(300);
  await S('caption', 0);
  await sleep(600);
  const preview = app.getByTestId('voice-preview');
  await scrollTo(app.getByText('Speech', { exact: true }).first(), PORTRAIT ? 90 : 100, 1300);
  await sleep(1400);
  // the text-to-speech row: Custom (self-hosted), the model, the voice, the format and the URL
  await scrollTo(preview, PORTRAIT ? 560 : 520, 1100);
  await sleep(1600);
  await tap(preview, { move: 800 });
  // Playing only once the container has answered and the browser plays the sample.
  await app.getByRole('button', { name: 'Stop the preview' }).waitFor({ timeout: 90000 });
  await S('hide');
  await sleep(PORTRAIT ? 3600 : 4200);

  // 1. the request
  mark('ask');
  await S('caption', 1);
  await nav('/chat/tern', { click: false });
  await app.locator('textarea').last().waitFor({ timeout: 30000 });
  await sleep(900);
  await send("Please record tomorrow's launch briefing for the paddlers.", { cps: 28 });

  // 2. the tools: the date, the notes, the speech
  mark('tools');
  await S('caption', 2);
  await app.getByText('text_to_speech').first().waitFor({ timeout: 60000 });
  await sleep(2200);

  // 3. the reply: the file it names is shown as a player (no card, no take)
  await app.getByText(`Saved: ${CLIP}`).first().waitFor({ timeout: 180000 });
  const player = app.locator('audio.chat-media-audio').last();
  await player.waitFor({ timeout: 30000 });
  await app.locator('button.icon-btn.danger').first().waitFor({ state: 'hidden', timeout: 60000 }).catch(() => {});
  mark('note');
  await S('caption', 3);
  await scrollTo(player, PORTRAIT ? 420 : 470, 1000).catch(() => {});
  await sleep(1200);
  await point(player, { move: 700, dx: -120 });
  await S('hide');
  await sleep(PORTRAIT ? 5200 : 5600);

  mark('end');
  await S('caption', null);
  await S('end');
  await sleep(3800);
}
