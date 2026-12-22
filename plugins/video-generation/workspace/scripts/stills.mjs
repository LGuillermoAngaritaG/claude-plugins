// Contact sheets of stills, to check a video without rendering it.
// Usage: node scripts/stills.mjs <series/id> [what ...]
//   (nothing)        the first frame, then one frame per narration line, taken just before the next line starts
//                    -> <id>-N.png (the first tile is what a silent preview shows first: it must already catch the eye)
//   <scene>          eight frames spread over that scene, to see how it moves             -> <id>-<what>-N.png
//   <scene>#2-4      eight frames across narration lines 2 through 4, starting at zero
//   <scene>:<sec>    one moment, in seconds since the scene started (alone, it comes at full size)
//   @<sec>           one moment, in seconds since the video started
//   --check-only     check the same frames without writing images; never replaces visual review
//   --native         one unlabelled, full-resolution PNG per timestamp in a single pass
//   --compact        also make a half-resolution overview of each sheet for a first pass
//   --strict         exit nonzero on layout or dead-stretch findings
// Each tile has its scene and the second in a corner. After each sheet come the layout problems
// of its frames (text on text, a line through text, text cut by the canvas or outside the safe area,
// tiny or dimmed text, tag lines that cross; in an explainer, a number on screen that neither the scene's narration
// nor facts.json has, more than 12 words to read or more than 3 tags at once) and, in a full run, the stretches where
// the viewer has nothing to watch, a still picture alone among them.
import {renderFrames} from '@remotion/renderer';
import {execFileSync} from 'node:child_process';
import {existsSync, mkdirSync, readFileSync, renameSync, rmSync, writeFileSync} from 'node:fs';
import {dirname} from 'node:path';
import {createHash} from 'node:crypto';
import {close, open, scenesOf, selectSpan} from './lib.mjs';

import {createInterface} from 'node:readline';
import {problems, crossings, numbersIn} from './layout.mjs';
import {chromiumOptions, draftScale, encode, openMovieBrowser} from './movie.mjs';

const PAGES = 5; // stills taken at once, all in one browser: more pages are hardly faster and take more memory

// A foreground session keeps one browser and at most one bundle. Only requests
// with the very same code, assets and timeline can use an existing bundle.
// The scale is a Chrome startup flag, so a full-size request gets a fresh browser.
class Session {
  async reset() {
    this.active?.dispose();
    this.active = null;
    const browser = this.browser;
    this.browser = null;
    await close(browser);
  }

  async launch(exe, scale) {
    this.browser ??= await openMovieBrowser(exe, scale);
    return this.browser;
  }

  async load(video, scale, key) {
    if (this.scale !== scale) await this.reset();
    if (this.active && this.key === key) return this.active;
    this.active?.dispose();
    this.active = null;
    this.scale = scale;
    this.key = key;
    this.active = await open(video, (exe) => this.launch(exe, scale));
    return this.active;
  }
}

// Keep each full sheet and its optional overview on the same decode path.
// Adjacent complete grids can share one FFmpeg process. A shorter last row
// needs its own grid dimensions. Leave untouched sheets alone.
const grids = ({touched, shots, cols, compact, name, stage}) => {
  const sheets = [...touched];
  for (let i = 0; i < sheets.length;) {
    const first = sheets[i++];
    const count = Math.min(shots.length - first * 8, 8);
    let last = first;
    while (sheets[i] === last + 1 && (last + 2) * 8 <= shots.length) last = sheets[i++];
    const n = last - first + 1;
    const grid = `tile=${Math.min(cols, count)}x${Math.ceil(count / cols)}:nb_frames=${count}`;
    const input = ['-y', '-loglevel', 'error', '-threads', '2', '-start_number', String(first * 8), '-i', `${name}-tmp-${process.pid}-%d.png`];
    const output = (suffix) => ['-frames:v', String(n), '-threads', '2', '-start_number', String(first), `${stage}-%d${suffix}.png`];
    const filters = compact
      ? ['-filter_complex', `[0:v]${grid},split=2[full][tmp];[tmp]scale=iw/2:ih/2:flags=area[small]`,
         '-map', '[full]', ...output(''), '-map', '[small]', ...output('-small')]
      : ['-vf', grid, ...output('')];
    execFileSync('ffmpeg', [...input, ...filters]);
    for (let sheet = first; sheet <= last; sheet++) {
      for (const suffix of compact ? ['', '-small'] : ['']) {
        renameSync(`${stage}-${sheet}${suffix}.png`, `${name}-${sheet}${suffix}.png`);
      }
    }
  }
};

const preview = async (session, video, options, reuse, key) => {
  const checkOnly = options.includes('--check-only');
  const compact = options.includes('--compact');
  const native = options.includes('--native');
  const args = options.filter((a) => !['--check-only', '--compact', '--strict', '--native'].includes(a));
  if (native && (compact || checkOnly || !args.length || args.some((x) => !/^(?:@|[\w-]+:)(?:\d*\.)?\d+$/.test(x)))) {
    throw new Error('Use --native only with one or more scene:seconds or @seconds selectors.');
  }
  if (!video?.includes('/')) throw new Error('usage: node scripts/stills.mjs <series/id> [scene | scene:seconds | @seconds ...]');
  const scenes = scenesOf(video);
  if (args[0] === '--motion') {
    if (!reuse || args.length > 2) throw new Error('Use scenes.sh with one selector for a motion draft.');
    const span = args.length === 2 ? selectSpan(scenes, args[1]) : null;
    const frameRange = span ? [span.scene.start + span.first, span.scene.start + span.end - 1] : null;
    const opened = await session.load(video, draftScale, key);
    if (scenes.at(-1).start + scenes.at(-1).n !== opened.composition.durationInFrames) {
      throw new Error('The draft timeline and the composition disagree.');
    }
    const notices = new Map();
    const path = await encode(video, opened, {draft: true, sample: false, span: null, frameRange}, notices, false);
    const warnings = [...notices].map(([line, count]) => line + ' (x' + count + ')');
    return {stdout: JSON.stringify({path, first: frameRange?.[0] ?? 0, warnings}) + '\n', returncode: 0};
  }
  const at = (s, sec) => {
    const f = Math.min(s.n - 1, Math.max(0, Math.round(sec * 30)));
    return {frame: s.start + f, label: `${s.id} ${(f / 30).toFixed(1)}s`};
  };
  const picks = args.flatMap((a) => {
    if (a.includes('#')) {
      const {scene, first, end} = selectSpan(scenes, a);
      const count = Math.min(end - first, 8);
      return Array.from({length: count}, (_, i) =>
        at(scene, (first + Math.floor((i + 0.5) * (end - first) / count)) / 30));
    }
    if (!/^(?:@(?:\d*\.)?\d+|[\w-]+(?::(?:\d*\.)?\d+)?)$/.test(a)) {
      throw new Error('Choose a scene, scene:seconds or @seconds. Invalid selection: ' + a);
    }
    const [id, sec] = a.split(':');
    const f = a[0] === '@' ? Math.round(Number(a.slice(1)) * 30) : null; // a moment of the whole video, as a frame
    const s = f === null ? scenes.find((x) => x.id === id) : scenes.find((x) => f < x.start + x.n);
    if (!s || (sec !== undefined && Math.round(Number(sec) * 30) >= s.n)) {
      throw new Error('Outside the video or scene: ' + a + '. Choose ' + scenes.map((x) => x.id).join(', '));
    }
    if (f !== null) return [at(s, (f - s.start) / 30)];
    return sec === undefined ? Array.from({length: 8}, (_, i) => at(s, ((i + 0.5) * s.n) / 240)) : [at(s, Number(sec))];
  });
  const shots = picks.length ? picks : [at(scenes[0], 0), ...scenes.flatMap((s) => {
    if (s.b.length) return [...s.b.slice(1).map((t) => at(s, t - 0.15)), at(s, s.n / 30 - 0.5)];
    // Unnarrated footage still needs coverage between the opener and last frame.
    const count = Math.max(1, Math.ceil(s.n / 60));
    return Array.from({length: count}, (_, i) => at(s, Math.max(0, (i + 1) * s.n / count - 1) / 30));
  })];
  // Preserve short existing selectors, distinguish a line (#) from a time (:)
  // and avoid collisions when a long set of picks shares the first 40 characters.
  const slug = args.join('+').replaceAll('#', '~').replace(/[^\w+~.-]/g, '-');
  const suffix = slug.length <= 40 ? slug : slug.slice(0, 27) + '~' + createHash('sha256').update(JSON.stringify(args)).digest('hex').slice(0, 12);
  const name = 'out/stills/' + video + (native ? '/native/' + suffix : picks.length ? '-' + suffix : '');
  const scale = native || shots.length === 1 ? 1 : draftScale;
  const group = native ? 1 : 8;
  // An explainer shows rather than writes, and tags only what the viewer cannot already see: the captions of a Short
  // do not count.
  const busy = (boxes, lines) => {
    if (script.type !== 'explainer') return [];
    const words = boxes.filter((b) => !b.caption).reduce((n, b) => n + b.words, 0);
    return [
      ...(words > 12 ? [`${words} words to read at once: show it instead of writing it`] : []),
      ...(lines.length > 3 ? [`${lines.length} tags at once: tag only what the viewer cannot already see`] : []),
    ];
  };

  // An explainer's numbers on screen must be said in their scene or be in facts.json: a counter caught halfway, a
  // rounded number the voice says differently ("3.9 kW" against "about four kilowatts"), a typo. One digit is always fine.
  const read = (f) => (existsSync(`src/videos/${video}/${f}`) ? readFileSync(`src/videos/${video}/${f}`, 'utf8') : '');
  const script = JSON.parse(read('script.json') || '{}');
  const sourced = numbersIn(JSON.parse(read('facts.json') || '{"claims": []}').claims.map((c) => `${c.says} ${c.date ?? ''}`).join(' '));
  const sayIn = Object.fromEntries((script.scenes ?? []).map((s) => [s.id, numbersIn(s.lines.join(' '))]));
  const unsaid = (boxes, label) => {
    if (!['explainer', 'free'].includes(script.type)) return [];
    const said = sayIn[label.split(' ')[0]] ?? new Set();
    return boxes.flatMap((b) =>
      (b.text.match(/\d[\d,]*(?:\.\d+)?/g) ?? [])
        .map((n) => Number(n.replace(/,/g, '')))
        .filter((n) => n >= 10 && !said.has(n) && !sourced.has(n))
        .map((n) => `number on screen that the scene does not say and facts.json does not have: ${n} in "${b.text}"`),
    );
  };

  mkdirSync(dirname(name), {recursive: true});

  const {serveUrl, composition, browserExecutable} = await session.load(video, scale, key);
  const linesOut = [];
  const log = (line) => linesOut.push(line);
  const cols = composition.width > composition.height ? 2 : 4;
  const tile = (n) => `${name}-tmp-${process.pid}-${n}.png`;

  // One public renderFrames call keeps a small pool of pages alive for the entire sheet run.
  // Selected frames must be sorted and unique. The caller's order (and repeated picks) still matters.
  const labels = native ? undefined : Object.fromEntries(shots.map(({frame, label}) => [frame, label]));
  const rows = reuse?.rows;
  const valid = rows?.length === shots.length && shots.every(({frame, label}, i) =>
    rows[i].frame === frame && rows[i].label === label && Array.isArray(rows[i].findings));
  const touched = new Set();
  for (const [i, shot] of shots.entries()) {
    if (!valid || reuse.dirty.includes(shot.label.split(' ')[0])) touched.add(Math.floor(i / group));
  }
  const needed = (i) => touched.has(Math.floor(i / group));
  // Always rescan motion across the whole timeline, including when only the last sheet changed.
  const frames = [...new Set(shots.filter((shot, i) => needed(i) || shot.frame === 0).map((s) => s.frame))].sort((a, b) => a - b);
  const byFrame = new Map();
  const written = new Map();
  const stage = `${name}-grid-${process.pid}`;
  const cleanup = () => {
    if (checkOnly) return;
    shots.forEach((_, i) => { if (needed(i)) rmSync(tile(i), {force: true}); });
    for (const index of touched) {
      rmSync(`${stage}-${index}.png`, {force: true});
      if (compact) rmSync(`${stage}-${index}-small.png`, {force: true});
    }
  };
  process.on('exit', cleanup);
  try {
    const render = (pages) => renderFrames({
      composition, serveUrl, browserExecutable, puppeteerInstance: session.browser, chromiumOptions, scale, frames,
      // Remotion disables Img and video for 'none', changing layout. Keep the
      // same DOM as a sheet and immediately discard the check-only buffer.
      imageFormat: checkOnly ? 'jpeg' : 'png', ...(checkOnly ? {jpegQuality: 1} : {}),
      outputDir: null, concurrency: Math.min(pages, frames.length),
      muted: true, inputProps: {labels, boxes: true, scan: !picks.length},
      onStart: () => {}, onFrameUpdate: () => {},
      onBrowserLog: ({text}) => {
        if (!text.startsWith('BOXES ')) return;
        const log = JSON.parse(text.slice(6));
        byFrame.set(log.frame, log);
      },
      onFrameBuffer: (buffer, frame) => {
        if (checkOnly) return;
        if (native && (buffer.readUInt32BE(16) !== composition.width || buffer.readUInt32BE(20) !== composition.height)) {
          throw new Error('A review frame does not match the composition size.');
        }
        shots.forEach((shot, i) => {
          if (needed(i) && shot.frame === frame) writeFileSync(tile(i), buffer);
        });
        written.set(frame, createHash('sha256').update(buffer).digest('hex'));
      },
    });
    const last = scenes.at(-1);
    if (last.start + last.n !== composition.durationInFrames) throw new Error(`${video}: the preview timeline and the composition disagree`);
    try {
      await render(PAGES);
    } catch (err) {
      if (!/browser (?:has )?(?:disconnected|crashed)|unexpected null buffer|Target closed|session closed|Page crashed/i.test(String(err))) throw err;
      console.warn('Browser lost. Retrying this sheet once in a fresh browser with fewer pages.');
      await close(session.browser).catch(() => {});
      session.browser = null;
      byFrame.clear();
      written.clear();
      cleanup();
      await session.launch(browserExecutable, scale);
      await render(2);
    }
    const checks = shots.map(({frame, label}, i) => {
      if (!needed(i)) return rows[i];
      if (!byFrame.has(frame)) throw new Error(`${label}: the page measured nothing, so its layout is not checked`);
      if (!checkOnly && !written.has(frame)) throw new Error(`${label}: no frame received`);
      const log = byFrame.get(frame);
      const lines = log.lines ?? [];
      const measurements = [];
      const layout = problems(log.out, log, !picks.length, measurements);
      return {frame, label, image: written.get(frame), cols, ...(measurements.length ? {measurements} : {}),
        findings: [...(log.shapes ?? []), ...layout, ...crossings(lines), ...unsaid(log.out, label), ...busy(log.out, lines)]};
    });

    const all = new Set(); // every distinct problem of the run
    const dead = picks.length ? [] : byFrame.get(0)?.scan;
    if (!Array.isArray(dead)) throw new Error('Missing motion scan. Repeat the full check.');
    if (!checkOnly && !native) grids({touched, shots, cols, compact, name, stage});
    for (let sheet = 0; sheet * group < shots.length; sheet++) {
      const firstIndex = sheet * group;
      const part = shots.slice(firstIndex, firstIndex + group);
      const seen = new Map(); // problem -> the tiles that show it
      for (const [i, {label}] of part.entries()) {
        for (const p of checks[firstIndex + i].findings) seen.set(p, [...(seen.get(p) ?? []), label]);
      }
      if (native) {
        const out = `${name}-f${part[0].frame}.png`;
        if (needed(firstIndex)) renameSync(tile(firstIndex), out);
        log(`${out}: ${args[firstIndex]} | ${part[0].label}`);
      } else if (!checkOnly) {
        const out = `${name}-${sheet}.png`;
        const overview = `${name}-${sheet}-small.png`;
        log(compact && !reuse ? overview : `${out}: ${part.map((s) => s.label).join(' | ')}`);
      }
      for (const [p, labels] of seen) {
        const first = labels.filter((l, k) => labels.findIndex((m) => m.split(' ')[0] === l.split(' ')[0]) === k); // one tile per scene
        log(`  ${p}  (${first.join(', ')}${labels.length > first.length ? `, and ${labels.length - first.length} more` : ''})`);
      }
      seen.forEach((_, p) => all.add(p));
    }
    // The complete scan runs on frame zero, including when the first sheet
    // was reused. Its findings must come from this pass.
    for (const issue of byFrame.get(0)?.errors ?? []) {
      all.add(issue);
      log('  ' + issue);
    }
    for (const {scene, kind, from, to} of dead) {
      const what = {empty: 'only the heading is on screen', frozen: 'nothing changes', fades: 'things fade in and out but nothing moves', still: 'only a still picture (a camera move is not motion)'}[kind];
      log(`${what}: ${scene} ${from.toFixed(1)}s to ${to.toFixed(1)}s`);
    }
    log(`${all.size} layout problem(s), ${picks.length ? 'dead stretches are only checked in a full run' : `${dead.length} dead stretch(es)`}`);

    if (reuse) log('SHEET_CHECKS ' + JSON.stringify(checks));
    return {stdout: linesOut.join('\n') + '\n', returncode: options.includes('--strict') && (all.size || dead.length) ? 1 : 0};
  } finally {
    process.off('exit', cleanup);
    cleanup();
  }
};

// Read the controls once. Scene and timing data are reloaded on each request.
const [video, ...options] = process.argv.slice(2);
const session = new Session();
try {
  if (options.length === 1 && options[0] === '--pipe') {
    // Private newline-delimited JSON protocol with scenes.py. No listener or daemon.
    for await (const line of createInterface({input: process.stdin, crlfDelay: Infinity})) {
      try {
        const request = JSON.parse(line);
        process.env.VIDEO_ART_ROOTS = request.roots;
        if (request.fresh) await session.reset();
        const result = await preview(session, video, request.options, request.reuse, request.key);
        process.stdout.write('RESULT ' + JSON.stringify(result) + '\n');
      } catch (error) {
        await session.reset().catch(() => {});
        process.stdout.write('RESULT ' + JSON.stringify({returncode: 1, stdout: (error.stack ?? String(error)) + '\n'}) + '\n');
      }
    }
  } else {
    const reuse = process.env.VIDEO_SHEET_CHECKS === '1' ? JSON.parse(readFileSync(0, 'utf8')) : null;
    const result = await preview(session, video, options, reuse);
    process.stdout.write(result.stdout);
    process.exitCode = result.returncode;
  }
} finally {
  await session.reset();
}
