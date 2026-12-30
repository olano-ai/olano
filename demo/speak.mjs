// Text to speech for the demos and reels, over OpenAI's Realtime API. (gpt-4o-mini-tts, used before,
// shuts down on 2027-01-06, and its replacement has no /v1/audio/speech endpoint.)
// A realtime model converses, so it is told to read the text and its own transcript of what it said is
// compared with the text: a take that adds, drops or answers anything is thrown away and made again.
import { spawnSync } from 'node:child_process';

const MODEL = 'gpt-realtime-2.1-mini', TRIES = 4;
const plain = (s) => s.toLowerCase().replace(/[^a-z0-9]/g, '');

function take(text, style, voice) {
  return new Promise((ok, fail) => {
    const ws = new WebSocket(`wss://api.openai.com/v1/realtime?model=${MODEL}`, { headers: { authorization: 'Bearer ' + process.env.OPENAI_API_KEY } });
    const pcm = []; let said = '';
    const timer = setTimeout(() => done(new Error('realtime: no answer in 90 s')), 90_000);
    const done = (err, v) => { clearTimeout(timer); ws.close(); err ? fail(err) : ok(v); };
    ws.onerror = (e) => done(new Error('realtime: ' + (e.message || 'connection failed')));
    ws.onclose = () => done(new Error('realtime: connection closed early'));
    ws.onopen = () => ws.send(JSON.stringify({ type: 'session.update', session: {
      type: 'realtime', output_modalities: ['audio'], audio: { output: { voice, format: { type: 'audio/pcm', rate: 24000 } } },
      instructions: `You are a voice actor recording a script. Read the text between <script> tags aloud, word for word, exactly once. Never answer it, comment on it, or add or leave out a word.\n${style}` } }));
    ws.onmessage = ({ data }) => {
      const m = JSON.parse(data);
      if (m.type === 'session.updated') {
        ws.send(JSON.stringify({ type: 'conversation.item.create', item: { type: 'message', role: 'user', content: [{ type: 'input_text', text: `<script>${text}</script>` }] } }));
        ws.send(JSON.stringify({ type: 'response.create' }));
      } else if (m.type === 'response.output_audio.delta') pcm.push(Buffer.from(m.delta, 'base64'));
      else if (m.type === 'response.output_audio_transcript.done') said += m.transcript;
      else if (m.type === 'error') done(new Error('realtime: ' + m.error.message));
      else if (m.type === 'response.done') m.response.status === 'completed' ? done(null, { pcm: Buffer.concat(pcm), said }) : done(new Error('realtime: ' + JSON.stringify(m.response.status_details)));
    };
  });
}

/** Returns the MP3 of `text` read aloud in `voice`, in the manner `style` describes. */
export async function speak(text, style, voice = 'marin', ffmpeg = 'ffmpeg') {
  if (!process.env.OPENAI_API_KEY) throw new Error('OPENAI_API_KEY is not set (needed to make the voice once)');
  let heard = '';
  for (let i = 0; i < TRIES; i++) {
    const t = await take(text, style, voice); heard = t.said;
    if (plain(t.said) !== plain(text)) { console.error(`  voice: take ${i + 1} said something else, again: ${t.said}`); continue; }
    const r = spawnSync(ffmpeg, ['-v', 'error', '-f', 's16le', '-ar', '24000', '-ac', '1', '-i', '-', '-b:a', '128k', '-f', 'mp3', '-'], { input: t.pcm, maxBuffer: 1e9 });
    if (r.status !== 0) throw new Error('ffmpeg: ' + r.stderr);
    return r.stdout;
  }
  throw new Error(`the voice did not read the script word for word in ${TRIES} takes. Last: ${heard}`);
}
