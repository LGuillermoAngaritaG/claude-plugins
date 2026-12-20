// Films a real app for an ad: runs src/videos/<series>/capture.mjs in a headless browser and saves its screens, sharp enough to zoom into.
// Usage: node scripts/capture.mjs <series>
//   -> public/art/<series>/screens/<name>.png and src/videos/<series>/screens.json: the size of each screen and the boxes named on it, in CSS px.
// The capture file: export default async ({open, snap}) => {...}
//   const page = await open(url, {w, h, scale})      a fresh visitor (a Playwright page); phone width, 430 x 900 at scale 3, by default
//     `locale` is the visitor's language ('es-CO'), `store` fills its localStorage first (demo data), `now` stops its clock at that time
//   await snap(page, 'name', {box: locator}, {full}) one screen; `full` takes the whole page, not just the window,
//     `part: locator` only that piece of the page (a picture over 5000 CSS px is too tall to draw)
import {mkdirSync, writeFileSync} from 'node:fs';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
import {chromium} from 'playwright-core';
import {browser} from './lib.mjs';

const series = process.argv[2];
if (!series) throw new Error('Usage: node scripts/capture.mjs <series>');
const dir = path.resolve('src/videos', series);
const out = path.resolve('public/art', series, 'screens');
mkdirSync(out, {recursive: true});
const b = await chromium.launch({executablePath: await browser(), headless: true});
const screens = {};
const open = async (url, {w = 430, h = 900, scale = 3, locale = 'en-US', store, now} = {}) => {
  const ctx = await b.newContext({viewport: {width: w, height: h}, deviceScaleFactor: scale, locale, reducedMotion: 'reduce'});
  const page = await ctx.newPage();
  if (now) await page.clock.setFixedTime(new Date(now));
  if (store) await page.addInitScript((s) => Object.entries(s).forEach(([k, v]) => localStorage.setItem(k, v)), store);
  await page.goto(url, {waitUntil: 'load', timeout: 60000});
  await page.evaluate(() => document.fonts.ready);
  await page.waitForTimeout(1500);
  return page;
};
const snap = async (page, name, boxes = {}, {full = false, part, wait = 350} = {}) => {
  if (full || part) await page.evaluate(() => window.scrollTo(0, 0)); // a sticky header stays at the top
  await page.waitForTimeout(wait);
  const p = part && (await part.first().boundingBox());
  const found = {};
  for (const [k, loc] of Object.entries(boxes)) {
    const r = await loc.first().boundingBox({timeout: 5000});
    if (!r) throw new Error(`${name}: nothing to see for "${k}"`);
    found[k] = [r.x - (p?.x ?? 0), r.y - (p?.y ?? 0), r.width, r.height].map((n) => Math.round(n * 10) / 10);
  }
  const png = await page.screenshot({path: path.join(out, `${name}.png`), fullPage: full || !!part, clip: p});
  const scale = await page.evaluate(() => window.devicePixelRatio);
  screens[name] = {src: `art/${series}/screens/${name}.png`, w: Math.round(png.readUInt32BE(16) / scale), h: Math.round(png.readUInt32BE(20) / scale), boxes: found};
  console.log(name, `${screens[name].w}x${screens[name].h}`, Object.keys(found).join(' '));
};
try {
  await (await import(pathToFileURL(path.join(dir, 'capture.mjs')))).default({open, snap});
} finally {
  await b.close();
}
writeFileSync(path.join(dir, 'screens.json'), `${JSON.stringify(screens, null, 1)}\n`);
