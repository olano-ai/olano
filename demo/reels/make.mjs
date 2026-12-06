// Builds one explainer reel (1080x1920, 30 fps) from scripts/<id>.mjs.
//
//   node demo/reels/make.mjs <id>                     -> demo/reels/out/olano-reel-<id>.mp4
//   node demo/reels/make.mjs <id> --stills 1.2,5,9.5  -> full-size PNGs of those moments (out/stills/)
//   node demo/reels/make.mjs <id> --sheet             -> also a 2 fps contact sheet (out/olano-reel-<id>-sheet.jpg)
//   node demo/reels/make.mjs <id> --audio            -> remix the sound only, reusing the rendered frames
//   SFX=1 ...                                         -> adds code-generated whooshes on the cuts (off by default)
//
// 1. voice   one gpt-4o-mini-tts take of the whole script (audio/<id>/voice.mp3), transcribed once with
//            whisper-1 for word timestamps (audio/<id>/words.json). Both are reused until the text or
//            the style changes, so a rebuild needs no API key.
// 2. timing  the transcription is aligned onto the script's own words (lib/voice.mjs); captions,
//            scenes and cues are timed from those words.
// 3. frames  reel.html draws the exact state at any time t (window.seek(t), no running animation),
//            and Playwright screenshots every frame into .work/<id>/frames/.
// 4. encode  the voice (tempo, -14 LUFS) and the frames into H.264 yuv420p + AAC, faststart.
//
// A new reel is one file, scripts/<id>.mjs (see scripts/team.mjs). New graphics go in components.js.
import fs from 'node:fs';
import path from 'node:path';
import { execFileSync, spawnSync } from 'node:child_process';
import { createRequire } from 'node:module';
import { STYLE, parseText, ensureVoice, alignWords, findPhrase, silences, snapToSilences, tighten } from './lib/voice.mjs';

const DIR = path.dirname(new URL(import.meta.url).pathname);
const REPO = path.resolve(DIR, '../..');
const args = process.argv.slice(2);
const ID = args.find((a) => !a.startsWith('--'));
if (!ID) { console.error('usage: node demo/reels/make.mjs <id> [--stills t1,t2] [--sheet]'); process.exit(1); }
const opt = (name) => { const i = args.indexOf('--' + name); return i < 0 ? null : (args[i + 1] && !args[i + 1].startsWith('--') ? args[i + 1] : true); };
const FPS = 30, W = 1080, H = 1920;
const WORK = path.join(DIR, '.work', ID), OUT = path.join(DIR, 'out');
fs.mkdirSync(WORK, { recursive: true }); fs.mkdirSync(OUT, { recursive: true });

const script = (await import(path.join(DIR, 'scripts', ID + '.mjs'))).default;
const voiceCfg = { voice: 'marin', tempo: 1.0, maxPause: 0.34, start: 0.25, ...script.voice };
const FF = 'ffmpeg';

// ---- 1. voice ---------------------------------------------------------------------------------
const { spoken, words, phrases } = parseText(voiceCfg.text);
const style = voiceCfg.style ?? STYLE;
const { mp3, whisperWords, calls } = await ensureVoice(path.join(DIR, 'audio', ID), spoken, style, voiceCfg.voice);

// ---- 2. timing --------------------------------------------------------------------------------
const take = silences(FF, mp3, -38, 0.14);
const tight = tighten(take.gaps, take.duration, voiceCfg.maxPause);
const T = (x) => voiceCfg.start + tight.map(x) / voiceCfg.tempo;     // take seconds -> video seconds
const timed = snapToSilences(alignWords(words, whisperWords), take.gaps).map((w) => ({ ...w, start: T(w.start), end: T(w.end) }));
const guessed = timed.filter((w) => w.guessed).map((w) => w.word);
if (guessed.length) console.error(`  timing: no transcript match for ${guessed.join(', ')} (interpolated)`);

const norm = (s) => s.toLowerCase().replace(/[^a-z0-9]/g, '');
const keys = (script.keywords ?? []).map((k) => k.split(/\s+/).map(norm));
const capPhrases = phrases.map((idx, p) => {
  let key = null;
  for (const k of keys) {
    for (let a = 0; a + k.length <= idx.length && !key; a++)
      if (k.every((x, q) => norm(words[idx[a + q]]) === x)) key = [idx[a], idx[a + k.length - 1]];
    if (key) break;
  }
  const next = phrases[p + 1];
  return {
    words: idx, key,
    start: timed[idx[0]].start - 0.05,
    end: Math.min(next ? timed[next[0]].start - 0.05 : Infinity, timed[idx.at(-1)].end + 0.9),
  };
});
const voiceEnd = timed.at(-1).end;
const endCfg = { line: 'Open source. Yours to run.', hold: 2.6, gap: 0.75, ...script.end };
const endStart = voiceEnd + endCfg.gap;
const DURATION = Math.ceil((endStart + endCfg.hold) * FPS) / FPS;
capPhrases.at(-1).end = Math.min(capPhrases.at(-1).end, endStart);

let from = 0;
const scenes = script.scenes.map((s, k) => {
  const i = findPhrase(words, s.at, from); from = i;
  const lead = s.lead ?? 0.12;
  const cues = {};
  for (const [name, ph] of Object.entries(s.cues ?? {})) cues[name] = timed[findPhrase(words, ph, i)].start;
  const { at, scene, cues: _c, lead: _l, ...props } = s;
  return { scene, start: k === 0 ? 0 : timed[i].start - lead, cues, props };
});
scenes.forEach((s, k) => { s.end = k + 1 < scenes.length ? scenes[k + 1].start : endStart; });

const timeline = {
  fps: FPS, duration: DURATION, words: timed.map(({ word, start, end }) => ({ word, start, end })), phrases: capPhrases, scenes,
  end: { start: endStart, line: endCfg.line },
  logo: fs.readFileSync(path.join(REPO, 'olano/dashboard_2.0/public/favicon.svg'), 'utf8'),
};
fs.writeFileSync(path.join(WORK, 'timeline.json'), JSON.stringify(timeline, null, 1));
console.error(`  voice ${(voiceEnd - voiceCfg.start).toFixed(2)} s, reel ${DURATION.toFixed(2)} s, ${scenes.length} scenes, ${capPhrases.length} caption phrases`);
for (const s of scenes) console.error(`    ${s.start.toFixed(2).padStart(6)}  ${s.scene}${Object.keys(s.cues).length ? '  ' + Object.entries(s.cues).map(([k, v]) => `${k}@${v.toFixed(2)}`).join(' ') : ''}`);

// ---- 3. frames --------------------------------------------------------------------------------
function fontDir() {
  for (const d of [path.join(DIR, '.work/node_modules/@fontsource-variable'), path.join(REPO, 'demo/.work/node_modules/@fontsource-variable')])
    if (fs.existsSync(path.join(d, 'inter'))) return d;
  console.error('  fonts: installing Inter and JetBrains Mono into demo/reels/.work');
  fs.writeFileSync(path.join(DIR, '.work/package.json'), '{"private":true}\n');
  execFileSync('npm', ['i', '--silent', '@fontsource-variable/inter@5.1.0', '@fontsource-variable/jetbrains-mono@5.1.1'], { cwd: path.join(DIR, '.work'), stdio: 'inherit' });
  return path.join(DIR, '.work/node_modules/@fontsource-variable');
}
const FONTS = fontDir();
const req = createRequire(import.meta.url);
let pw; try { pw = req('playwright'); } catch { pw = createRequire(path.join(REPO, 'demo/.work/noop.js'))('playwright-core'); }

async function openPage(browser) {
  const ctx = await browser.newContext({ viewport: { width: W, height: H }, deviceScaleFactor: 1 });
  await ctx.route('http://reel.local/**', (r) => {
    const p = new URL(r.request().url()).pathname.slice(1);
    const file = p === 'inter.woff2' ? path.join(FONTS, 'inter/files/inter-latin-opsz-normal.woff2')
      : p === 'mono.woff2' ? path.join(FONTS, 'jetbrains-mono/files/jetbrains-mono-latin-wght-normal.woff2')
      : path.join(DIR, p);
    if (!file.startsWith(DIR) && !file.startsWith(FONTS)) return r.fulfill({ status: 403 });
    if (!fs.existsSync(file)) return r.fulfill({ status: 404 });
    r.fulfill({ path: file });
  });
  const page = await ctx.newPage();
  page.on('pageerror', (e) => console.error('  page error:', e.message));
  await page.goto('http://reel.local/reel.html');
  await page.evaluate((tl) => window.init(tl), timeline);
  return page;
}

const browser = await pw.chromium.launch();
const stills = opt('stills');
if (stills) {
  const page = await openPage(browser);
  fs.mkdirSync(path.join(OUT, 'stills'), { recursive: true });
  for (const t of String(stills).split(',').map(Number)) {
    await page.evaluate((x) => window.seek(x), t);
    const f = path.join(OUT, 'stills', `${ID}-${t.toFixed(2)}.png`);
    await page.screenshot({ path: f });
    console.log(f);
  }
  await browser.close();
  process.exit(0);
}

const FR = path.join(WORK, 'frames');
const N = Math.round(DURATION * FPS), WORKERS = Number(process.env.REEL_WORKERS || 3);
const reuse = opt('audio') && fs.existsSync(path.join(FR, String(N - 1).padStart(5, '0') + '.jpg'));   // --audio: remix only
if (!reuse) fs.rmSync(FR, { recursive: true, force: true }), fs.mkdirSync(FR, { recursive: true });
const t0 = Date.now();
let done = 0;
if (!reuse) await Promise.all(Array.from({ length: WORKERS }, async (_, w) => {
  const page = await openPage(browser);
  for (let f = w; f < N; f += WORKERS) {
    await page.evaluate((x) => window.seek(x), f / FPS);
    await page.screenshot({ path: path.join(FR, String(f).padStart(5, '0') + '.jpg'), type: 'jpeg', quality: 93 });
    if (++done % 150 === 0) console.error(`  frames ${done}/${N}`);
  }
}));
await browser.close();
if (!reuse) console.error(`  ${N} frames in ${((Date.now() - t0) / 1000).toFixed(0)} s`);

// ---- 4. audio + encode ------------------------------------------------------------------------
const pre = `atempo=${voiceCfg.tempo},highpass=f=70,acompressor=threshold=0.1:ratio=2.5:attack=8:release=120:makeup=1.5`;
const cut = tight.segs.map(([a, b], k) => `[0:a]atrim=${a.toFixed(3)}:${b.toFixed(3)},asetpts=PTS-STARTPTS[c${k}]`).join(';')
  + `;${tight.segs.map((_, k) => `[c${k}]`).join('')}concat=n=${tight.segs.length}:v=0:a=1`;
const probe = spawnSync(FF, ['-hide_banner', '-i', mp3, '-filter_complex', `${cut},${pre},loudnorm=I=-14:TP=-1.5:LRA=9:print_format=json`, '-f', 'null', '-'], { encoding: 'utf8' }).stderr;
const ln = JSON.parse(probe.slice(probe.lastIndexOf('{')));
const loud = `loudnorm=I=-14:TP=-1.5:LRA=9:measured_I=${ln.input_i}:measured_TP=${ln.input_tp}:measured_LRA=${ln.input_lra}:measured_thresh=${ln.input_thresh}:offset=${ln.target_offset}:linear=true`;
const inputs = ['-i', mp3];
let fc = `${cut},${pre},${loud},aresample=48000,aformat=channel_layouts=stereo,adelay=${Math.round(voiceCfg.start * 1000)}:all=1,asetpts=N/SR/TB,apad,atrim=0:${DURATION.toFixed(3)}[vo]`;
if (process.env.SFX) {                     // whooshes on the cuts, synthesised here (no sound files)
  const cuts = scenes.slice(1).map((s) => s.start).concat(endStart);
  cuts.forEach((c, k) => {
    inputs.push('-f', 'lavfi', '-i', `anoisesrc=d=0.32:c=pink:a=0.5:seed=${k + 1}`);
    fc += `;[${k + 1}:a]bandpass=f=${1400 + 300 * (k % 3)}:width_type=h:w=1800,afade=t=in:d=0.16,afade=t=out:st=0.14:d=0.18,volume=0.22,`
      + `aresample=48000,aformat=channel_layouts=stereo,adelay=${Math.max(0, Math.round((c - 0.16) * 1000))}:all=1,asetpts=N/SR/TB[s${k}]`;
  });
  fc += `;[vo]${cuts.map((_, k) => `[s${k}]`).join('')}amix=inputs=${cuts.length + 1}:normalize=0,atrim=0:${DURATION.toFixed(3)}[out]`;
} else fc += ';[vo]anull[out]';
const MIX = path.join(WORK, 'mix.wav');
if (process.env.REEL_DEBUG) console.error(fc);
execFileSync(FF, ['-v', 'error', '-y', ...inputs, '-filter_complex', fc, '-map', '[out]', '-ar', '48000', '-c:a', 'pcm_s16le', MIX], { stdio: 'inherit' });
const MP4 = path.join(OUT, `olano-reel-${ID}.mp4`);
execFileSync(FF, ['-v', 'error', '-y', '-framerate', String(FPS), '-i', path.join(FR, '%05d.jpg'), '-i', MIX,
  '-c:v', 'libx264', '-preset', 'slow', '-crf', '17', '-pix_fmt', 'yuv420p', '-profile:v', 'high', '-r', String(FPS),
  '-c:a', 'aac', '-b:a', '192k', '-shortest', '-movflags', '+faststart', MP4], { stdio: 'inherit' });
console.error(`  wrote ${MP4}`);
if (opt('sheet')) {
  const sheet = path.join(OUT, `olano-reel-${ID}-sheet.jpg`);
  const cols = 10, rows = Math.ceil(DURATION * 2 / cols);
  execFileSync(FF, ['-v', 'error', '-y', '-i', MP4, '-vf', `fps=2,scale=216:384,tile=${cols}x${rows}:padding=4:color=0x333333`, '-frames:v', '1', '-q:v', '3', sheet], { stdio: 'inherit' });
  console.error(`  wrote ${sheet}`);
}
console.error(`  API calls this run: ${calls.tts} speech, ${calls.transcribe} transcription`);
