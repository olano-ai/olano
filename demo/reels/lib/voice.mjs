// The voice of a reel: one TTS take of the whole script, word timestamps from a transcription of
// that take, and an alignment of those timestamps back onto the script's own words (so captions show
// the script's spelling, and a word whisper heard differently still gets a time).
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { spawnSync } from 'node:child_process';

export const STYLE = `Voice: a young, upbeat tech creator talking straight to camera in a short vertical video.
Tone: energetic, curious and genuinely impressed, like telling a friend about a cool find; confident, never salesy, never shouting.
Pacing: fast and punchy, a little quicker than normal conversation. Short beats, tiny pauses at full stops, no drawn-out words.
Emphasis: lean on the key word of each phrase.
Pronunciation: "Olano" is said oh-LAH-no. "24/7" is said "twenty-four seven". "GitHub" is said "git hub".
Accent: neutral international English.`;

const KEY = () => {
  if (!process.env.OPENAI_API_KEY) throw new Error('OPENAI_API_KEY is not set (needed to make the voice once)');
  return process.env.OPENAI_API_KEY;
};
const sha = (s) => crypto.createHash('sha256').update(s).digest('hex').slice(0, 16);

/**
 * The script's spoken text (phrase markers removed) and its phrases, each a list of word indexes.
 * A phrase that starts with `~` is spoken but not captioned (`hidden[i]`): the graphic shows those
 * words at that moment, and a word is never on screen twice.
 */
export function parseText(text) {
  const words = [], phrases = [], hidden = [];
  for (const chunk of text.split('|')) {
    const quiet = chunk.trim().startsWith('~');
    const ws = chunk.replace('~', ' ').split(/\s+/).filter(Boolean);
    if (!ws.length) continue;
    phrases.push(ws.map((w) => { words.push(w); return words.length - 1; }));
    hidden.push(quiet);
  }
  return { spoken: words.join(' '), words, phrases, hidden };
}

/** Makes (or reuses) audio/<id>/voice.mp3 and words.json. Returns { mp3, whisperWords, calls }. */
export async function ensureVoice(dir, spoken, style, voice = 'marin') {
  fs.mkdirSync(dir, { recursive: true });
  const mp3 = path.join(dir, 'voice.mp3'), wordsFile = path.join(dir, 'words.json'), metaFile = path.join(dir, 'meta.json');
  const want = { text: sha(spoken), style: sha(style), voice };
  const meta = fs.existsSync(metaFile) ? JSON.parse(fs.readFileSync(metaFile, 'utf8')) : {};
  const calls = { tts: 0, transcribe: 0 };
  const fresh = fs.existsSync(mp3) && meta.text === want.text && meta.style === want.style && meta.voice === want.voice;
  if (!fresh) {
    const r = await fetch('https://api.openai.com/v1/audio/speech', {
      method: 'POST', headers: { authorization: 'Bearer ' + KEY(), 'content-type': 'application/json' },
      body: JSON.stringify({ model: 'gpt-4o-mini-tts', voice, input: spoken, instructions: style, response_format: 'mp3' }),
    });
    if (!r.ok) throw new Error('speech: ' + r.status + ' ' + (await r.text()));
    fs.writeFileSync(mp3, Buffer.from(await r.arrayBuffer()));
    calls.tts++;
    if (fs.existsSync(wordsFile)) fs.rmSync(wordsFile);
    console.error(`  voice: new take (${spoken.length} chars)`);
  }
  if (!fs.existsSync(wordsFile)) {
    const fd = new FormData();
    fd.append('file', new Blob([fs.readFileSync(mp3)], { type: 'audio/mpeg' }), 'voice.mp3');
    fd.append('model', 'whisper-1');
    fd.append('response_format', 'verbose_json');
    fd.append('timestamp_granularities[]', 'word');
    fd.append('language', 'en');
    fd.append('prompt', spoken);      // keeps whisper on the script's spellings (Olano, 24/7, GitHub)
    const r = await fetch('https://api.openai.com/v1/audio/transcriptions', { method: 'POST', headers: { authorization: 'Bearer ' + KEY() }, body: fd });
    if (!r.ok) throw new Error('transcription: ' + r.status + ' ' + (await r.text()));
    const j = await r.json();
    fs.writeFileSync(wordsFile, JSON.stringify({ text: j.text, duration: j.duration, words: j.words }, null, 1));
    calls.transcribe++;
  }
  fs.writeFileSync(metaFile, JSON.stringify(want, null, 1) + '\n');
  return { mp3, whisperWords: JSON.parse(fs.readFileSync(wordsFile, 'utf8')).words, calls };
}

const norm = (s) => s.toLowerCase().replace(/[^a-z0-9]/g, '');

/**
 * Times for each script word, from whisper's words: a character-level alignment of the two texts
 * (letters and digits only), so a split ("open source" for "open-source") or a merge still lines up.
 * Words with no aligned character are spread evenly between their neighbours.
 */
export function alignWords(words, ww) {
  // whisper often gives a word no duration (start = end = where it stops). Sharing a word with the
  // one before it ("a" 0.42 s, "job" 0 s): split the pair by length. After a gap: it began where the
  // word before it ended (snapToSilences then moves it to the end of the pause, if there was one).
  ww = ww.map((w) => ({ ...w }));
  for (let j = 1; j < ww.length; j++) {
    const a = ww[j - 1], b = ww[j];
    if (b.end - b.start >= 0.12) continue;
    if (Math.abs(a.end - b.start) <= 0.02) {
      const la = norm(a.word).length + 1, lb = norm(b.word).length + 1, span = b.end - a.start;
      a.end = b.start = a.start + span * la / (la + lb);
    } else b.start = a.end;
  }
  const S = [], W = [];
  words.forEach((w, i) => { for (const c of norm(w)) S.push({ c, i }); });
  ww.forEach((w, j) => { for (const c of norm(w.word)) W.push({ c, j }); });
  const n = S.length, m = W.length, D = new Array((n + 1) * (m + 1));
  const at = (i, j) => i * (m + 1) + j;
  for (let i = 0; i <= n; i++) D[at(i, 0)] = i;
  for (let j = 0; j <= m; j++) D[at(0, j)] = j;
  for (let i = 1; i <= n; i++) for (let j = 1; j <= m; j++)
    D[at(i, j)] = Math.min(D[at(i - 1, j - 1)] + (S[i - 1].c === W[j - 1].c ? 0 : 1), D[at(i - 1, j)] + 1, D[at(i, j - 1)] + 1);
  const map = new Array(n).fill(-1);
  for (let i = n, j = m; i > 0 && j > 0;) {
    if (D[at(i, j)] === D[at(i - 1, j - 1)] + (S[i - 1].c === W[j - 1].c ? 0 : 1)) { if (S[i - 1].c === W[j - 1].c) map[i - 1] = j - 1; i--; j--; }
    else if (D[at(i, j)] === D[at(i - 1, j)] + 1) i--;
    else j--;
  }
  const out = words.map(() => null);
  S.forEach((s, k) => {
    if (map[k] < 0) return;
    const w = ww[W[map[k]].j], o = out[s.i];
    if (!o) out[s.i] = { start: w.start, end: w.end };
    else o.end = Math.max(o.end, w.end);
  });
  // fill gaps by interpolation
  for (let i = 0; i < out.length; i++) {
    if (out[i]) continue;
    let k = i; while (k < out.length && !out[k]) k++;
    const a = i ? out[i - 1].end : 0, b = k < out.length ? out[k].start : (ww.at(-1)?.end ?? a + 0.3 * (k - i));
    const step = (b - a) / (k - i);
    for (let q = i; q < k; q++) out[q] = { start: a + step * (q - i), end: a + step * (q - i + 1), guessed: true };
  }
  return out.map((o, i) => ({ word: words[i], start: o.start, end: Math.max(o.end, o.start + 0.08), guessed: !!o.guessed }));
}

/** Index of the first word of `phrase` at or after word `from` (phrase compared without punctuation). */
export function findPhrase(words, phrase, from = 0) {
  const p = phrase.split(/\s+/).map(norm).filter(Boolean);
  for (let i = from; i + p.length <= words.length; i++)
    if (p.every((x, k) => norm(words[i + k]) === x)) return i;
  throw new Error(`cue "${phrase}" not found in the script after word ${from} ("${words[from]}")`);
}

/** Silences in the take: [{ s, e }] in seconds, plus its duration. */
export function silences(ff, mp3, db = -38, min = 0.22) {
  const r = spawnSync(ff, ['-hide_banner', '-i', mp3, '-af', `silencedetect=n=${db}dB:d=${min}`, '-f', 'null', '-'], { encoding: 'utf8' }).stderr;
  const [h, m, s] = r.match(/Duration: (\d+):(\d+):([\d.]+)/).slice(1).map(Number);
  const st = [...r.matchAll(/silence_start: ([\d.]+)/g)].map((x) => +x[1]);
  const en = [...r.matchAll(/silence_end: ([\d.]+)/g)].map((x) => +x[1]);
  return { duration: h * 3600 + m * 60 + s, gaps: st.map((a, i) => ({ s: a, e: en[i] ?? h * 3600 + m * 60 + s })) };
}

/**
 * Whisper's word times drift by a tenth of a second or two; the take's own silences do not. A word
 * that starts near the end of a silence starts exactly there (and the word before ends where it began).
 */
export function snapToSilences(timed, gaps, within = 0.7) {
  // Each pause in the take is a boundary between two script words: the one whose transcribed boundary
  // is nearest, preferring a boundary after punctuation, and never going backwards.
  let last = 0;
  for (const g of gaps) {
    if (g.s < 0.05) continue;
    const mid = (g.s + g.e) / 2;
    let best = -1, bs = Infinity;
    for (let i = last + 1; i < timed.length; i++) {
      const bt = (timed[i - 1].end + timed[i].start) / 2, d = Math.abs(bt - mid);
      if (d > within) { if (bt > mid) break; continue; }
      const sc = d - (/[.,:;!?]$/.test(timed[i - 1].word) ? 0.3 : 0);
      if (sc < bs) { bs = sc; best = i; }
    }
    if (best < 0) continue;
    timed[best].start = g.e; timed[best].end = Math.max(timed[best].end, g.e + 0.12);
    timed[best - 1].end = Math.min(timed[best - 1].end, g.s + 0.05);
    last = best;
  }
  for (let i = 1; i < timed.length; i++) if (timed[i].start < timed[i - 1].start + 0.06) timed[i].start = timed[i - 1].start + 0.06;
  return timed;
}

/**
 * Creator pacing: every pause longer than `maxPause` is cut down to it (the cut lands in the middle of
 * the silence). Returns the kept segments of the take and a map from take time to tightened time.
 */
export function tighten(gaps, duration, maxPause = 0.26) {
  const segs = []; let from = 0;
  for (const g of gaps) {
    if (g.s < 0.02) { from = Math.max(0, g.e - 0.04); continue; }       // leading silence
    if (g.e > duration - 0.02) { segs.push([from, Math.min(duration, g.s + 0.12)]); from = null; break; }
    if (g.e - g.s <= maxPause) continue;
    segs.push([from, g.s + maxPause / 2]); from = g.e - maxPause / 2;
  }
  if (from !== null) segs.push([from, duration]);
  const map = (t) => {
    let acc = 0;
    for (const [a, b] of segs) { if (t <= b) return acc + Math.max(0, t - a); acc += b - a; }
    return acc;
  };
  return { segs, map, length: segs.reduce((n, [a, b]) => n + b - a, 0) };
}
