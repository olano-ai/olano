// Builds one explainer reel (1080x1920, or 1920x1080 for format: 'landscape'; 30 fps) from scripts/<id>.mjs.
//
//   node demo/reels/make.mjs <id>                     -> demo/reels/out/olano-reel-<id>.mp4
//   node demo/reels/make.mjs <id> --stills 1.2,5,9.5  -> full-size PNGs of those moments (out/stills/)
//   node demo/reels/make.mjs <id> --sheet             -> also a 2 fps contact sheet (out/olano-reel-<id>-sheet.jpg)
//   node demo/reels/make.mjs <id> --audio            -> remix the sound only, reusing the rendered frames
//   node demo/reels/make.mjs <id> --no-sfx           -> no sound effects (also SFX=0). By default a soft whoosh
//                                                       on every cut and a small pop on every cue are mixed in,
//                                                       both synthesised here and kept well under the voice
//
// Two script options change the format (scripts/google.mjs uses both):
//   format: 'landscape'   1920x1080 instead of 1080x1920.
//   silent: true          a film with no voice and no captions. There are no spoken words to anchor to, so
//                         every scene has `t` (its start, in seconds) and its cues are seconds from that start;
//                         `duration` is the length. Scenes come from components-film.js and move their own
//                         camera. The sound is silence plus a quiet pop on every cue named click* (--no-sfx: none).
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
const FPS = 30;
const WORK = path.join(DIR, '.work', ID), OUT = path.join(DIR, 'out');
fs.mkdirSync(WORK, { recursive: true }); fs.mkdirSync(OUT, { recursive: true });

const script = (await import(path.join(DIR, 'scripts', ID + '.mjs'))).default;
const voiceCfg = { voice: 'marin', tempo: 1.0, maxPause: 0.34, start: 0.25, ...script.voice };
const FF = 'ffmpeg';
const LAND = script.format === 'landscape', SILENT = !!script.silent;
const W = LAND ? 1920 : 1080, H = LAND ? 1080 : 1920;
const logoSvg = fs.readFileSync(path.join(DIR, 'assets/logo-mark.svg'), 'utf8');
let timeline, DURATION, scenes, endStart, mp3, tight, calls = { tts: 0, transcribe: 0 };

if (SILENT) {
  // ---- a silent film: the script is the timeline ------------------------------------------------
  DURATION = Math.ceil(script.duration * FPS) / FPS;
  endStart = DURATION + 1;                                             // no end card: the last scene is the outro
  scenes = script.scenes.map((s) => {
    const { t, scene, cues: c = {}, ...props } = s;
    return { scene, start: t, cues: Object.fromEntries(Object.entries(c).map(([k, v]) => [k, t + v])), props };
  });
  scenes.forEach((s, k) => { s.end = k + 1 < scenes.length ? scenes[k + 1].start : DURATION + 1; });
  timeline = { fps: FPS, duration: DURATION, film: true, format: script.format ?? 'portrait', words: [], phrases: [], scenes,
    end: { start: endStart, line: '' }, logo: logoSvg };
  fs.writeFileSync(path.join(WORK, 'timeline.json'), JSON.stringify(timeline, null, 1));
  console.error(`  silent film ${W}x${H}, ${DURATION.toFixed(2)} s, ${scenes.length} scenes`);
} else {

// ---- 1. voice ---------------------------------------------------------------------------------
const { spoken, words, phrases, hidden } = parseText(voiceCfg.text);
const style = voiceCfg.style ?? STYLE;
// The speech model now and then stops before the last sentence. A take whose final words are not in
// its own transcript is thrown away and made again (three times at most).
let whisperWords; ({ mp3, whisperWords, calls } = await ensureVoice(path.join(DIR, 'audio', ID), spoken, style, voiceCfg.voice));
const nrm = (x) => x.toLowerCase().replace(/[^a-z0-9]/g, '');
const endsEarly = (ww) => !ww.slice(-3).some((w) => nrm(w.word) === nrm(words.at(-1)));
for (let tries = 0; tries < 3 && endsEarly(whisperWords); tries++) {
  console.error('  voice: the take ends early, making a new one');
  fs.rmSync(path.join(DIR, 'audio', ID, 'meta.json'), { force: true });
  const again = await ensureVoice(path.join(DIR, 'audio', ID), spoken, style, voiceCfg.voice);
  again.calls.tts += calls.tts; again.calls.transcribe += calls.transcribe;
  ({ mp3, whisperWords, calls } = again);
}

// ---- 2. timing --------------------------------------------------------------------------------
const take = silences(FF, mp3, -38, 0.14);
tight = tighten(take.gaps, take.duration, voiceCfg.maxPause);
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
    words: idx, key, hidden: hidden[p],
    start: p === 0 ? 0 : timed[idx[0]].start - 0.05,          // the first phrase is on the cover frame
    end: Math.min(next ? timed[next[0]].start - 0.05 : Infinity, timed[idx.at(-1)].end + 0.9),
  };
});
const voiceEnd = timed.at(-1).end;
const endCfg = { line: 'Open source. Yours to run.', hold: 2.6, gap: 0.75, ...script.end };
endStart = voiceEnd + endCfg.gap;
DURATION = Math.ceil((endStart + endCfg.hold) * FPS) / FPS;
capPhrases.at(-1).end = Math.min(capPhrases.at(-1).end, endStart);

let from = 0;
scenes = script.scenes.map((s, k) => {
  const i = findPhrase(words, s.at, from); from = i;
  const lead = s.lead ?? 0.12;
  const cues = {};
  for (const [name, ph] of Object.entries(s.cues ?? {})) cues[name] = timed[findPhrase(words, ph, i)].start;
  const { at, scene, cues: _c, lead: _l, ...props } = s;
  return { scene, start: k === 0 ? -1.5 : timed[i].start - lead, cues, props };   // the first scene is already settled at t = 0
});
scenes.forEach((s, k) => { s.end = k + 1 < scenes.length ? scenes[k + 1].start : endStart; });

timeline = {
  fps: FPS, duration: DURATION, format: script.format ?? 'portrait', words: timed.map(({ word, start, end }) => ({ word, start, end })), phrases: capPhrases, scenes,
  end: { start: endStart, line: endCfg.line },
  logo: logoSvg,
};
fs.writeFileSync(path.join(WORK, 'timeline.json'), JSON.stringify(timeline, null, 1));
console.error(`  voice ${(voiceEnd - voiceCfg.start).toFixed(2)} s, reel ${DURATION.toFixed(2)} s, ${scenes.length} scenes, ${capPhrases.length} caption phrases`);
for (const s of scenes) console.error(`    ${s.start.toFixed(2).padStart(6)}  ${s.scene}${Object.keys(s.cues).length ? '  ' + Object.entries(s.cues).map(([k, v]) => `${k}@${v.toFixed(2)}`).join(' ') : ''}`);
}

// ---- 3. frames --------------------------------------------------------------------------------
function fontDir() {       // Poppins (the brand's family) for everything, JetBrains Mono where code is shown
  const nm = path.join(DIR, '.work/node_modules');
  if (!fs.existsSync(path.join(nm, '@fontsource/poppins/files/poppins-latin-800-normal.woff2')) || !fs.existsSync(path.join(nm, '@fontsource-variable/jetbrains-mono'))) {
    console.error('  fonts: installing Poppins and JetBrains Mono into demo/reels/.work');
    if (!fs.existsSync(path.join(DIR, '.work/package.json'))) fs.writeFileSync(path.join(DIR, '.work/package.json'), '{"private":true}\n');
    execFileSync('npm', ['i', '--silent', '@fontsource/poppins@5.1.0', '@fontsource-variable/jetbrains-mono@5.1.1'], { cwd: path.join(DIR, '.work'), stdio: 'inherit' });
  }
  return nm;
}
const FONTS = fontDir();
const req = createRequire(import.meta.url);
let pw; try { pw = req('playwright'); } catch { pw = createRequire(path.join(REPO, 'demo/.work/noop.js'))('playwright-core'); }

async function openPage(browser) {
  const ctx = await browser.newContext({ viewport: { width: W, height: H }, deviceScaleFactor: 1 });
  await ctx.route('http://reel.local/**', (r) => {
    const p = new URL(r.request().url()).pathname.slice(1);
    const pop = p.match(/^poppins-(500|600|700|800|900)\.woff2$/);
    const file = pop ? path.join(FONTS, `@fontsource/poppins/files/poppins-latin-${pop[1]}-normal.woff2`)
      : p === 'mono.woff2' ? path.join(FONTS, '@fontsource-variable/jetbrains-mono/files/jetbrains-mono-latin-wght-normal.woff2')
      : path.join(DIR, p);
    if (!file.startsWith(DIR) && !file.startsWith(FONTS)) return r.fulfill({ status: 403 });
    if (!fs.existsSync(file)) return r.fulfill({ status: 404 });
    r.fulfill({ path: file });
  });
  const page = await ctx.newPage();
  page.on('pageerror', (e) => console.error('  page error:', e.message));
  await page.goto('http://reel.local/reel.html');
  await page.evaluate((tl) => window.init(tl), timeline);
  const missing = await page.evaluate(() => [500, 600, 700, 800, 900].filter((w) => !document.fonts.check(`${w} 40px Poppins`)).map((w) => 'Poppins ' + w)
    .concat(document.fonts.check('700 40px Mono') ? [] : ['Mono']));
  if (missing.length) throw new Error('fonts did not load: ' + missing.join(', '));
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
const sfxOn = !opt('no-sfx') && !['0', 'off', 'false'].includes(String(process.env.SFX ?? '1').toLowerCase());
const MIX = path.join(WORK, 'mix.wav');
if (SILENT) {                              // silence, plus a quiet pop on each click cue
  const popAt = sfxOn ? scenes.flatMap((s) => Object.entries(s.cues).filter(([k]) => k.startsWith('click')).map(([, v]) => v)).sort((a, b) => a - b) : [];
  const inputs = ['-f', 'lavfi', '-t', DURATION.toFixed(3), '-i', 'anullsrc=r=48000:cl=stereo'];
  let fc = '[0:a]anull[out]';
  if (popAt.length) {
    inputs.push('-f', 'lavfi', '-i', "aevalsrc='sin(2*PI*(760-1900*t)*t)*exp(-30*t)':d=0.13:s=48000");
    fc = `[1:a]volume=${script.popLevel ?? 0.12},aformat=channel_layouts=stereo,asplit=${popAt.length}${popAt.map((_, k) => `[i${k}]`).join('')};`
      + popAt.map((c, k) => `[i${k}]adelay=${Math.round(c * 1000)}:all=1[p${k}]`).join(';')
      + `;[0:a]${popAt.map((_, k) => `[p${k}]`).join('')}amix=inputs=${popAt.length + 1}:normalize=0:duration=first[out]`;
  }
  execFileSync(FF, ['-v', 'error', '-y', ...inputs, '-filter_complex', fc, '-map', '[out]', '-ar', '48000', '-c:a', 'pcm_s16le', MIX], { stdio: 'inherit' });
  console.error(`  sound: silent${popAt.length ? `, ${popAt.length} quiet click pops (--no-sfx for none)` : ''}`);
} else {
const pre = `atempo=${voiceCfg.tempo},highpass=f=70,acompressor=threshold=0.1:ratio=2.5:attack=8:release=120:makeup=1.5`;
const cut = tight.segs.map(([a, b], k) => `[0:a]atrim=${a.toFixed(3)}:${b.toFixed(3)},asetpts=PTS-STARTPTS[c${k}]`).join(';')
  + `;${tight.segs.map((_, k) => `[c${k}]`).join('')}concat=n=${tight.segs.length}:v=0:a=1`;
const probe = spawnSync(FF, ['-hide_banner', '-i', mp3, '-filter_complex', `${cut},${pre},loudnorm=I=-14:TP=-1.5:LRA=9:print_format=json`, '-f', 'null', '-'], { encoding: 'utf8' }).stderr;
const ln = JSON.parse(probe.slice(probe.lastIndexOf('{')));
const loud = `loudnorm=I=-14:TP=-1.5:LRA=9:measured_I=${ln.input_i}:measured_TP=${ln.input_tp}:measured_LRA=${ln.input_lra}:measured_thresh=${ln.input_thresh}:offset=${ln.target_offset}:linear=true`;
const inputs = ['-i', mp3];
let fc = `${cut},${pre},${loud},aresample=48000,aformat=channel_layouts=stereo,adelay=${Math.round(voiceCfg.start * 1000)}:all=1,asetpts=N/SR/TB,apad,atrim=0:${DURATION.toFixed(3)}[vo]`;
if (sfxOn) {                               // synthesised here (no sound files): a whoosh on each cut, a pop on each cue
  const whooshAt = scenes.slice(1).map((s) => s.start).concat(endStart);
  const popAt = [];
  for (const c of scenes.flatMap((s) => Object.values(s.cues)).sort((a, b) => a - b))
    if (c > 0.3 && whooshAt.every((w) => Math.abs(w - c) > 0.2) && (!popAt.length || c - popAt.at(-1) > 0.22)) popAt.push(c);
  const WH = path.join(WORK, 'whoosh.wav'), PO = path.join(WORK, 'pop.wav');
  execFileSync(FF, ['-v', 'error', '-y', '-f', 'lavfi', '-i', 'anoisesrc=d=0.36:c=pink:a=0.6:seed=3', '-af',
    'bandpass=f=1700:width_type=h:w=2200,afade=t=in:d=0.2:curve=qsin,afade=t=out:st=0.2:d=0.16,volume=1.1', '-ar', '48000', '-ac', '2', WH]);
  execFileSync(FF, ['-v', 'error', '-y', '-f', 'lavfi', '-i', "aevalsrc='sin(2*PI*(760-1900*t)*t)*exp(-30*t)':d=0.13:s=48000", '-af', 'volume=0.2', '-ar', '48000', '-ac', '2', PO]);
  inputs.push('-i', WH, '-i', PO);
  const lay = (src, times, tag, lead) => {
    if (!times.length) return [];
    fc += `;[${src}:a]asplit=${times.length}${times.map((_, k) => `[${tag}i${k}]`).join('')}`;
    return times.map((c, k) => { fc += `;[${tag}i${k}]adelay=${Math.max(0, Math.round((c - lead) * 1000))}:all=1[${tag}${k}]`; return `[${tag}${k}]`; });
  };
  const all = [...lay(1, whooshAt, 'w', 0.2), ...lay(2, popAt, 'p', 0.01)];
  fc += `;[vo]${all.join('')}amix=inputs=${all.length + 1}:normalize=0:duration=first,alimiter=limit=0.94,atrim=0:${DURATION.toFixed(3)}[out]`;
  console.error(`  sfx: ${whooshAt.length} whooshes, ${popAt.length} pops (--no-sfx to leave them out)`);
} else fc += ';[vo]anull[out]';
if (process.env.REEL_DEBUG) console.error(fc);
execFileSync(FF, ['-v', 'error', '-y', ...inputs, '-filter_complex', fc, '-map', '[out]', '-ar', '48000', '-c:a', 'pcm_s16le', MIX], { stdio: 'inherit' });
}
const MP4 = path.join(OUT, `olano-reel-${ID}.mp4`);
execFileSync(FF, ['-v', 'error', '-y', '-framerate', String(FPS), '-i', path.join(FR, '%05d.jpg'), '-i', MIX,
  '-c:v', 'libx264', '-preset', 'slow', '-crf', '17', '-pix_fmt', 'yuv420p', '-profile:v', 'high', '-r', String(FPS),
  '-c:a', 'aac', '-b:a', '192k', '-shortest', '-movflags', '+faststart', MP4], { stdio: 'inherit' });
console.error(`  wrote ${MP4}`);
if (opt('sheet')) {
  const sheet = path.join(OUT, `olano-reel-${ID}-sheet.jpg`);
  const cols = LAND ? 6 : 10, rows = Math.ceil(DURATION * 2 / cols);
  execFileSync(FF, ['-v', 'error', '-y', '-i', MP4, '-vf', `fps=2,scale=${LAND ? '384:216' : '216:384'},tile=${cols}x${rows}:padding=4:color=0x333333`, '-frames:v', '1', '-q:v', '3', sheet], { stdio: 'inherit' });
  console.error(`  wrote ${sheet}`);
}
console.error(`  API calls this run: ${calls.tts} speech, ${calls.transcribe} transcription`);
