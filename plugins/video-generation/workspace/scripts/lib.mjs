import {execFileSync} from 'node:child_process';
import {constants, copyFileSync, existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, renameSync, rmSync, statSync, symlinkSync, writeFileSync} from 'node:fs';
import {homedir} from 'node:os';
import {basename, dirname, join, resolve} from 'node:path';
import {setTimeout as delay} from 'node:timers/promises';

// A video is named `<series>/<id>`: the folder src/videos/<series>/<id>/.

/** `series/id` stays as it is; a bare `series` becomes all its videos, in order. */
const validate = (name) => {
  if (!/^[\w-]+(?:\/[\w-]+)?$/.test(name) || !existsSync('src/videos/' + name)) throw new Error('Unknown video or series: ' + name);
  return name;
};
export const expand = (args) => [...new Set(args.flatMap((a) => {
  validate(a);
  const ids = a.includes('/') ? [a] : readdirSync('src/videos/' + a).sort().map((d) => a + '/' + d);
  const videos = ids.filter((id) => existsSync('src/videos/' + id + '/script.json'));
  if (!videos.length) throw new Error('No scripts found for ' + a);
  return videos.map(validate);
}))];

// renderFrames resolves before its finally block finishes closing the tabs. Don't close
// the entire browser during that cleanup (Target.closeTarget errors spoil the report).
export const close = async (instance) => {
  if (!instance) return;
  const deadline = Date.now() + 1000;
  while (instance.targets().some((t) => t.type() === 'page' && t.url().startsWith('http')) && Date.now() < deadline) {
    await delay(10);
  }
  await instance.close({silent: true});
};

/**
 * The browser, run from a copy in ~/Library/Caches. When a script started directly from inside ~/Documents
 * (scripts/build.sh) runs it from node_modules/.remotion, macOS does not let its GPU helper read the browser's
 * own files: the helper dies six times and the browser quits ("browser has disconnected"). The copy is an
 * APFS clone, so it takes no disk space; it is made once per browser version.
 */
export const browser = async () => {
  const {ensureBrowser} = await import('@remotion/renderer');
  const status = await ensureBrowser();
  if (!('path' in status)) throw new Error('Remotion browser unavailable: ' + status.type);
  const {path} = status;
  if (process.platform !== 'darwin') return path;
  const dir = join(homedir(), 'Library/Caches/remotion-browser', readFileSync(join(path, '../../../VERSION'), 'utf8').trim());
  if (!existsSync(dir)) {
    const tmp = `${dir}.${process.pid}`;
    mkdirSync(dirname(dir), {recursive: true});
    execFileSync('cp', ['-cR', dirname(path), tmp]); // -c: a clone
    try {
      renameSync(tmp, dir);
    } catch {
      rmSync(tmp, {recursive: true, force: true}); // another run made the copy first
    }
  }
  return join(dir, basename(path));
};

/**
 * Bundles one video on its own, so a half-written video elsewhere cannot break this one. `start` gets the path of the
 * browser and returns one that is already running (stills.mjs takes all its pictures in it); without it every step starts its own.
 */
export const open = async (video, start, trace = undefined, score = false) => {
  const [{bundle}, {selectComposition}] = await Promise.all([import('@remotion/bundler'), import('@remotion/renderer')]);
  const [series, id] = validate(video).split('/');
  mkdirSync('out/entry', {recursive: true});
  const entry = 'out/entry/' + series + '-' + id + '-' + process.pid + '.tsx';
  const clock = {id, score, expected: JSON.stringify(scenesOf(video).map(({id, n, b}) => [id, n, b]))};
  writeFileSync(
    entry,
    `import {registerRoot} from 'remotion';\nimport {defsIn, rootOf} from '../../src/Root';\nimport * as mod from '../../src/videos/${video}';\n\nregisterRoot(rootOf(defsIn(mod, '${series}'), ${JSON.stringify(clock)}));\n`,
  );
  // A full public/ inventory is ~2 MB of JSON per tab and hits Remotion's 10,000-file limit.
  // Include assets shared by every video plus just this voice. For custom
  // compositions that enumerate other voices, VIDEO_ALL_AUDIO=1 restores the entire tree.
  const assets = mkdtempSync(resolve('out/entry/assets-'));
  let serveUrl;
  let puppeteerInstance;
  const dispose = () => {
    process.off('exit', dispose);
    rmSync(entry, {force: true});
    rmSync(assets, {recursive: true, force: true});
    if (serveUrl) rmSync(serveUrl, {recursive: true, force: true});
  };
  process.once('exit', dispose);
  try {
    const roots = JSON.parse(process.env.VIDEO_ART_ROOTS ?? 'null');
    for (const dir of readdirSync('public')) {
      if (dir === 'art' && roots) {
        mkdirSync(join(assets, 'art'));
        for (const root of roots) {
          if (!/^[\w-]+$/.test(root)) throw new Error('Invalid art folder');
          const src = resolve('public/art', root);
          if (existsSync(src)) symlinkSync(src, join(assets, 'art', root));
        }
      } else if (dir !== 'audio' || process.env.VIDEO_ALL_AUDIO === '1') {
        // Remotion serves a linked directory, but a top-level file link can
        // get a 404. Clone standalone files where the filesystem supports it.
        const src = resolve('public', dir);
        if (statSync(src).isFile()) copyFileSync(src, join(assets, dir), constants.COPYFILE_FICLONE);
        else symlinkSync(src, join(assets, dir));
      } else if (existsSync(join('public/audio', video))) {
        mkdirSync(join(assets, 'audio', series), {recursive: true});
        symlinkSync(resolve('public/audio', video), join(assets, 'audio', video));
      }
    }
    // Rspack is shipped with the pinned Remotion. A one-off build needs no per-entry webpack cache.
    const rspack = process.env.VIDEO_BUNDLER !== 'webpack';
    // A browser can launch while the bundle compiles. Wait for both even if
    // one fails so the successful half is never orphaned.
    const [built, launched] = await Promise.allSettled([
      bundle({entryPoint: entry, publicDir: assets, symlinkPublicDir: true, rspack, enableCaching: false,
        ...(trace ? {rspackOverride: trace.config, webpackOverride: trace.config} : {})}),
      browser().then(async (exe) => ({exe, instance: await start?.(exe)})),
    ]);
    if (built.status === 'fulfilled') serveUrl = built.value;
    if (launched.status === 'rejected') throw launched.reason;
    const browserExecutable = launched.value.exe;
    puppeteerInstance = launched.value.instance;
    if (built.status === 'rejected') throw built.reason;
    const composition = await selectComposition({serveUrl, id: series + '-' + id, browserExecutable, puppeteerInstance});
    // Resolved props are separate from the scene-facing getInputProps().
    const candidate = score ? composition.props?.mixed : undefined;
    if (candidate) composition.props = {};
    return {serveUrl, browserExecutable, puppeteerInstance, composition, dispose, candidate, assets};
  } catch (e) {
    dispose();
    await puppeteerInstance?.close({silent: true});
    throw e;
  }
};

/**
 * The scenes of a video: `start` and `n` in frames, `b` = the second at which each narration line starts.
 * Same timing rules as src/engine.tsx (pauses of 0.4, 0.3 and 0.7 s unless the script sets "pace", 30 fps).
 */
export const scenesOf = (video) => {
  validate(video);
  const read = (f) => JSON.parse(readFileSync(`src/videos/${video}/${f}.json`, 'utf8'));
  const [script, timing] = [read('script'), read('timing')];
  const [lead, gap, tail] = script.pace ?? [0.4, 0.3, 0.7];
  let start = 0;
  return script.scenes.map(({id, hold = 0}) => {
    let t = lead;
    let last = 0;
    const b = timing[id].map((c) => {
      const at = t;
      last = c.gap ?? gap;
      t += c.dur + last;
      return at;
    });
    const n = Math.round((t - last + tail + hold) * 30);
    if (n <= 0) throw new Error(`${video}/${id}: empty scene, give it a positive hold or a voice`);
    start += n;
    return {id, start: start - n, n, b, ...(script.type === 'cutout' ? {continuous: true} : {})};
  });
};

/** Select a scene, or zero-based narration lines such as body#3-4. End is exclusive.
 * Use the same frame rounding as the engine's voice Sequences, including clip gaps.
 */
export const selectSpan = (scenes, selector) => {
  const match = /^([\w-]+)(?:#(\d+)(?:-(\d+))?)?$/.exec(selector);
  if (!match) throw new Error('Choose a scene, scene#2 or scene#2-4.');
  const scene = scenes.find((item) => item.id === match[1]);
  if (!scene) throw new Error('Unknown scene. Choose ' + scenes.map((s) => s.id).join(', '));
  if (match[2] === undefined) return {scene, first: 0, end: scene.n};
  const lo = Number(match[2]), hi = Number(match[3] ?? match[2]);
  if (lo > hi || hi >= scene.b.length) {
    if (!scene.b.length) throw new Error('This scene has no lines. Use @seconds or a draft --range.');
    throw new Error('Choose lines in order between 0 and ' + (scene.b.length - 1) + '.');
  }
  const first = Math.round(scene.b[lo] * 30);
  const end = hi + 1 < scene.b.length ? Math.round(scene.b[hi + 1] * 30) : scene.n;
  if (!(first >= 0 && end > first && end <= scene.n)) throw new Error('Invalid narration timing. Check the voice step.');
  return {scene, first, end};
};

/** x264 chooses additional keyframes. The patch's local timestamp starts at zero. */
export const keyTimes = (scenes, range, labels = []) => {
  const origin = range?.[0] ?? 0;
  const starts = scenes.map(({start}) => start);
  // One continuous cutout has no scene cuts. Split each spoken line into
  // evenly spaced groups of at most three seconds. Only verified IDRs are used.
  if (scenes.length === 1 && scenes[0].continuous && scenes[0].b.length > 1) {
    const {b, n} = scenes[0];
    let from = 0;
    for (const to of [...b.slice(1).map((t) => Math.round(t * 30)), n]) {
      if (to - from < 4 || (to !== n && to > n - 4)) continue;
      const groups = Math.ceil((to - from) / 90);
      for (let i = 1; i < groups; i++) starts.push(from + Math.round((to - from) * i / groups));
      if (to < n) starts.push(to);
      from = to;
    }
  }
  // Insert extra closed groups only in scenes with observed overlays.
  for (const {id, start, n} of scenes) {
    if (scenes.length === 1 || n <= 180 || !labels.includes(id)) continue;
    const count = Math.ceil(n / 120);
    for (let k = 1; k < count; k++) starts.push(start + Math.round(n * k / count));
  }
  return starts.sort((a, b) => a - b)
    .filter((start) => start > origin && (!range || start <= range[1]))
    // FFmpeg selects the first frame at or after a timestamp. A rounded
    // microsecond can push 182/30 onto frame 183. Stay inside the preceding
    // quarter-frame so the exact target wins with either ceiling or nearest.
    .map((start) => ((start - origin - 0.25) / 30).toFixed(6));
};
