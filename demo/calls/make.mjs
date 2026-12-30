// A recorded call as a video: the audio waves of both sides, subtitles and the waiting times.
//
//   node demo/calls/make.mjs <id> landscape|reel [--stills 1,20.5] [--sheet]
//     -> demo/calls/out/olano-<id>-call-landscape.mp4 or olano-reel-<id>-call.mp4
//
// scripts/<id>.mjs holds the words, audio/<id>/call.wav the stereo recording (left: receptionist,
// right: caller), audio/<id>/words.json its word times. The call is played at its real speed and is
// never shortened. The narrator's lines (audio/<id>/<layout>-intro|outro/) are made once with
// gpt-realtime-2.1-mini, by the reels' own lib/voice.mjs. Run one reel first on a new machine: it installs
// the fonts into demo/reels/.work.
import fs from 'node:fs';
import path from 'node:path';
import { execFileSync, spawnSync } from 'node:child_process';
import { createRequire } from 'node:module';
import { alignWords, ensureVoice } from '../reels/lib/voice.mjs';

const DIR = path.dirname(new URL(import.meta.url).pathname), REELS = path.join(DIR, '../reels');
const [ID, LAYOUT] = process.argv.slice(2), opt = (n) => { const i = process.argv.indexOf('--' + n); return i < 0 ? null : process.argv[i + 1] ?? true; };
const script = (await import(path.join(DIR, 'scripts', ID + '.mjs'))).default, L = script.layouts[LAYOUT];
if (!L) throw new Error('usage: node demo/calls/make.mjs <id> landscape|reel');
const tall = LAYOUT === 'reel', [W, H] = tall ? [1080, 1920] : [1920, 1080], FPS = 30, RATE = 100;
const AUDIO = path.join(DIR, 'audio', ID), CALL = path.join(AUDIO, 'call.wav');
const WORK = path.join(DIR, '.work', ID, LAYOUT), OUT = path.join(DIR, 'out');
fs.mkdirSync(WORK, { recursive: true }); fs.mkdirSync(OUT, { recursive: true });

const STYLE = 'Voice: a calm, friendly narrator. Pacing: natural and clear, no drawn-out words. Pronunciation: "Olano" is said oh-LAH-no, "LiveKit" is said "live kit" (live as in live music). Accent: neutral international English.';
const secs = (f) => Number(execFileSync('ffprobe', ['-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', f]));
const vo = {};
for (const k of ['intro', 'outro']) { const v = await ensureVoice(path.join(AUDIO, `${LAYOUT}-${k}`), L[k].voice, STYLE); vo[k] = { mp3: v.mp3, d: secs(v.mp3) }; }

// Loudness per hundredth of a second and channel, for the waves.
const env = {};
['receptionist', 'caller'].forEach((who, ch) => {
  const pcm = execFileSync('ffmpeg', ['-v', 'error', '-i', CALL, '-af', `pan=mono|c0=c${ch}`, '-ar', '8000', '-f', 's16le', '-'], { maxBuffer: 1e9 });
  const s = new Int16Array(pcm.buffer, pcm.byteOffset, pcm.length >> 1), n = 8000 / RATE, e = [];
  for (let i = 0; i + n <= s.length; i += n) { let a = 0; for (let k = i; k < i + n; k++) a += s[k] ** 2; e.push(Math.sqrt(a / n)); }
  const top = e.toSorted((a, b) => a - b)[Math.floor(e.length * .995)];
  env[who] = e.map((x) => Math.min(1, x / top) ** .75);
});

// Subtitles: the script's words, timed from the recording's transcript.
const heard = JSON.parse(fs.readFileSync(path.join(AUDIO, 'words.json'), 'utf8')), phrases = [];
for (const who of ['receptionist', 'caller']) {
  const chunks = script.lines.filter((l) => l.who === who).flatMap((l) => l.text.split('|').map((x) => x.trim().split(/\s+/)));
  const flat = chunks.flat(), limit = heard[who].slice(0, flat.length + 6);
  const timed = alignWords(flat, limit.filter((w) => w.start < L.part[1])); let i = 0;
  for (const c of chunks) { phrases.push({ who, words: c.map((word) => ({ ...timed[i++], word })) }); }
}
phrases.sort((a, b) => a.words[0].start - b.words[0].start);
phrases.forEach((p, i) => { p.hide = Math.min(p.words.at(-1).end + 1, (phrases[i + 1]?.words[0].start ?? 1e9) - .08); });

const callAt = .3 + vo.intro.d + .5, costAt = callAt + L.part[1] - L.part[0] + .3, endAt = costAt + .3 + vo.outro.d + (tall ? .9 : 1.2), total = endAt + 2.8;
const data = { ...script, tall, env, rate: RATE, phrases, part: L.part, intro: L.intro, callAt, costAt, endAt, logo: fs.readFileSync(path.join(REELS, 'assets/logo-mark.svg'), 'utf8') };
console.error(`  intro 0, call ${callAt.toFixed(1)}, cost ${costAt.toFixed(1)}, end ${endAt.toFixed(1)}, total ${total.toFixed(1)} s`);

const req = createRequire(import.meta.url);
let pw; try { pw = req('playwright'); } catch { pw = createRequire(path.join(DIR, '../.work/noop.js'))('playwright-core'); }
const browser = await pw.chromium.launch();
const open = async () => {
  const page = await browser.newPage({ viewport: { width: W, height: H } });
  await page.route('http://call.local/**', (r) => {
    const p = new URL(r.request().url()).pathname.slice(1), f = p.match(/^poppins-(\d+)\.woff2$/);
    if (f) return r.fulfill({ path: path.join(REELS, `.work/node_modules/@fontsource/poppins/files/poppins-latin-${f[1]}-normal.woff2`) });
    return p === 'call.html' ? r.fulfill({ path: path.join(DIR, p) }) : r.fulfill({ status: 404 });
  });
  page.on('pageerror', (e) => { console.error('page error:', e.message); process.exitCode = 1; });
  await page.goto('http://call.local/call.html'); await page.evaluate((d) => window.init(d), data);
  return page;
};
const name = tall ? `olano-reel-${ID}-call` : `olano-${ID}-call-landscape`;
if (opt('stills')) {
  const page = await open();
  for (const t of opt('stills').split(',').map(Number)) { await page.evaluate((x) => window.seek(x), t); await page.screenshot({ path: path.join(OUT, `${name}-${t}.png`) }); }
  await browser.close(); process.exit();
}
const FR = path.join(WORK, 'frames'), N = Math.round(total * FPS), WORKERS = 4;
fs.rmSync(FR, { recursive: true, force: true }); fs.mkdirSync(FR, { recursive: true });
await Promise.all(Array.from({ length: WORKERS }, async (_, w) => {
  const page = await open();
  for (let f = w; f < N; f += WORKERS) { await page.evaluate((x) => window.seek(x), f / FPS); await page.screenshot({ path: path.join(FR, String(f).padStart(5, '0') + '.jpg'), type: 'jpeg', quality: 93 }); }
}));
await browser.close();

const ms = (x) => Math.round(x * 1000), MP4 = path.join(OUT, name + '.mp4');
// The two sides are recorded at different levels: each is levelled, then both sit slightly apart.
const side = (ch, k, l, r) => `[0:a]pan=mono|c0=c${ch},atrim=${L.part[0]}:${L.part[1]},asetpts=PTS-STARTPTS,loudnorm=I=-17:TP=-2:LRA=11,aresample=48000,adelay=${ms(callAt)},pan=stereo|c0=${l}*c0|c1=${r}*c0[${k}]`;
const nar = (i, at, k) => `[${i}:a]loudnorm=I=-15:TP=-1.5,aresample=48000,aformat=channel_layouts=stereo,adelay=${ms(at)}:all=1[${k}]`;
execFileSync('ffmpeg', ['-v', 'error', '-y', '-i', CALL, '-i', vo.intro.mp3, '-i', vo.outro.mp3, '-framerate', String(FPS), '-i', path.join(FR, '%05d.jpg'), '-filter_complex',
  [side(0, 'a', .75, 1), side(1, 'b', 1, .75), nar(1, .3, 'c'), nar(2, costAt + .3, 'd'), `[a][b][c][d]amix=inputs=4:normalize=0:duration=longest,apad,atrim=0:${total},alimiter=limit=0.94[o]`].join(';'),
  '-map', '3:v', '-map', '[o]', '-c:v', 'libx264', '-preset', 'medium', '-crf', '18', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '192k', '-ar', '48000', '-t', String(total), '-movflags', '+faststart', MP4], { stdio: 'inherit' });
if (opt('sheet')) spawnSync('ffmpeg', ['-v', 'error', '-y', '-i', MP4, '-vf', `fps=1/2,scale=${tall ? 270 : 480}:-1,tile=${tall ? 7 : 6}x${Math.ceil(total / 2 / (tall ? 7 : 6))}`, '-frames:v', '1', path.join(OUT, name + '-sheet.jpg')]);
console.error('  wrote ' + MP4);
