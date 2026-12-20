// Renders final videos to out/<series>/<id>.mp4. Drafts can never be picked up by stitch.sh.
// node scripts/render.mjs series/id [--draft [--scene id | --range start:end] [--qc]]
// --scene name#2-4 selects narration lines 2 through 4. A range uses absolute video seconds. A targeted draft keeps the original frame clock and audio mix.
// --sample --range start:end uses final encoding in an isolated preview file for benchmarking.
import {execFileSync} from 'node:child_process';
import {mkdirSync, writeFileSync} from 'node:fs';
import {parseArgs} from 'node:util';
import {expand, close, open, scenesOf, selectSpan} from './lib.mjs';
import {draftScale, encode, openMovieBrowser} from './movie.mjs';

const {values, positionals} = parseArgs({allowPositionals: true, options: {
  draft: {type: 'boolean'}, sample: {type: 'boolean'}, 'patch-frames': {type: 'string'}, 'narration-frames': {type: 'string'},
  scene: {type: 'string'}, range: {type: 'string'}, qc: {type: 'boolean'},
}});
const {draft, sample, scene, range, qc} = values;
// Private inputs for scripts/edits.py, end exclusive. Narration requests need
// a complete, independently verified soundtrack even for a short picture range.
const narration = values['narration-frames'] !== undefined;
const patch = values['narration-frames'] ?? values['patch-frames'];
const videos = expand(positionals);
const partial = scene !== undefined || range !== undefined;
if (!videos.length || (narration && (values['patch-frames'] || !/^\d+:\d+$/.test(patch))) || (patch !== undefined && (draft || sample || partial || videos.length !== 1))
    || (sample && (draft || !partial)) || (qc && !draft) || (partial && (!draft && !sample || videos.length !== 1))
    || (scene !== undefined && range !== undefined)) {
  throw new Error('usage: node scripts/render.mjs series/id [--draft [--scene id | --range start:end] [--qc] | --sample --range start:end]');
}

const interval = (video, patch) => {
  const scenes = scenesOf(video);
  const total = scenes.at(-1).start + scenes.at(-1).n;
  if (patch !== undefined) {
    const [a, end] = patch.split(':').map(Number);
    if (!/^\d+:\d+$/.test(patch) || !(0 <= a && a < end && end <= total)) throw new Error('Invalid frame interval');
    return [a, end - 1];
  }
  if (scene !== undefined) {
    const {scene: item, first, end} = selectSpan(scenes, scene);
    return [item.start + first, item.start + end - 1];
  }
  if (range !== undefined) {
    const [a, b] = range.split(':').map((s) => Math.round(Number(s) * 30));
    if (!/^\d+(?:\.\d+)?:\d+(?:\.\d+)?$/.test(range) || !(0 <= a && a < b && b <= total)) {
      throw new Error('Use start:end within 0 to ' + (total / 30).toFixed(2) + ' seconds.');
    }
    return [a, b - 1];
  }
  return null;
};

let browser;
const start = async (exe) => browser ??= await openMovieBrowser(exe, draft ? draftScale : undefined);
try {
  for (const video of videos) {
    const requests = (patch?.split(',') ?? [undefined]).map((span) => ({span, frameRange: interval(video, span)}));
    let trace;
    if (process.env.VIDEO_CUTOUT && !draft && !sample && !patch) {
      const {monitor} = await import('./edits.mjs');
      trace = monitor(video, process.env.VIDEO_CUTOUT);
    }
    if (process.env.VIDEO_LABELS && !draft && !sample && !patch && !trace) {
      const {labelMonitor} = await import('./edits.mjs');
      trace = labelMonitor(JSON.parse(process.env.VIDEO_LABELS));
    }
    const attempt = (narration || !patch && !draft && !sample && !requests[0].frameRange) && process.env.VIDEO_SCORE === '1';
    const opened = await open(video, start, trace, attempt);
    const notices = new Map();
    const profiles = [];
    try {
      // Keep one bundle, composition and browser across disjoint patches.
      for (const {span, frameRange} of requests) {
        const out = await encode(video, opened, {draft, sample, frameRange, span, trace, narration}, notices, true, profiles);
        console.log(out);
        if (qc) {
          execFileSync('.venv/bin/python', ['scripts/qc.py', '--draft', video, out, String(frameRange?.[0] ?? 0)], {stdio: 'inherit'});
        }
      }
      if (process.env.VIDEO_PROFILE === '1') {
        const dir = 'out/build/logs/' + video;
        mkdirSync(dir, {recursive: true});
        writeFileSync(dir + '/render.json', JSON.stringify({profiles, trace: profiles.some((p) => p.audio?.startsWith('retry:')) ? undefined : trace?.data()}, null, 2) + '\n');
      }
    } finally {
      for (const [line, count] of notices) console.warn(`${video}: ${line} (x${count})`);
      opened.dispose();
    }
  }
} finally {
  await close(browser);
}
