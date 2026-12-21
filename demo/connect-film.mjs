// Shared by the connection films (flow-notion.mjs, flow-stripe.mjs): the opening and closing cards with
// two logo tiles. Olano's mark is the repository's own (reels/assets/logo-mark.svg). A service's mark is
// taken unmodified from the `simple-icons` package in the work folder and drawn in the brand's own
// colour, as that package gives it, on a white tile.
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';
import { DIR, WORK } from './common.mjs';

const icons = createRequire(path.join(WORK, 'noop.js'))('simple-icons');
export const OLANO = fs.readFileSync(path.join(DIR, 'reels/assets/logo-mark.svg'), 'utf8');
/** A service's official mark, e.g. logo('siNotion'). */
export function logo(key) {
  const i = icons[key];
  if (!i) throw new Error(`simple-icons has no ${key}`);
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" role="img" aria-label="${i.title}"><path fill="#${i.hex}" d="${i.path}"/></svg>`;
}
export const URL_LINE = '<span>olano.ai</span><em>·</em>github.com/olano-ai/olano';

/** The opening card: Olano's tile, then the pair, the headline and the line under it. Ends with the window on stage. */
export async function opening({ S, sleep }, { service, title, sub, hold = 1500 }) {
  await S('hide');
  await S('pair', { a: OLANO, b: service, title, sub });
  await sleep(hold);
  await S('appIn');
  await sleep(250);
  await S('pairOut');
  await sleep(700);
}
/** A cut to another page of the dashboard: the full view of it, once `shown` is on screen. The moment
    the page takes to load is left out of the video (record.mjs `skip`). */
export async function cutTo({ S, sleep, cam, nav, skip }, path, shown, settle = 200) {
  skip(true);
  await S('hide');
  await cam(null, { ms: 1 });
  await nav(path, { click: false });
  await shown.waitFor({ timeout: 60000 });
  await sleep(settle);       // a page that is still laying itself out
  skip(false);
}
/** The closing card: both tiles, the wordmark and the address. */
export async function closing({ S, sleep }, { service, hold = 3000 }) {
  await S('hide');
  await S('pair', { a: OLANO, b: service, title: 'olano<i>.ai</i>', sub: URL_LINE, word: true, fast: true });
  await sleep(hold);
}
