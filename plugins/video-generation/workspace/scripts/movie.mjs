// Encode a movie or draft with the same composition and browser as the caller.
import {openBrowser, renderMedia} from '@remotion/renderer';
import {mkdirSync, renameSync, rmSync} from 'node:fs';
import {cpus} from 'node:os';
import {dirname} from 'node:path';
import {keyTimes, scenesOf} from './lib.mjs';
import {audioDurations} from './pcm.mjs';
import {soundtrack} from './score.mjs';

// x264 also chooses additional keyframes where it benefits the picture.
// Patches have their own zero-based timestamps, even though scene clocks stay global.
export const encoder = (cuts, profile) => ({args}) => {
  // Remotion may fall back after it probes the browser. Record the input
  // FFmpeg actually receives, so patches never join two capture modes.
  if (!args.includes('libx264')) return args;
  if (args.includes('remotionshm')) profile.capture = 'shared';
  else if (args.includes('image2pipe')) profile.capture = 'jpeg';
  return cuts.length ? [...args.slice(0, -1), '-force_key_frames', cuts.join(','), '-forced-idr', '1', args.at(-1)] : args;
};

export const chromiumOptions = /** @type {const} */ ({gl: 'angle'});
export const draftScale = 0.5;

// A supplied browser bypasses renderMedia's scale-aware launch. A mismatch
// shifts text rasterization even when the output dimensions are correct.
export const openMovieBrowser = (browserExecutable, forceDeviceScaleFactor = undefined) =>
  openBrowser('chrome', {browserExecutable, chromiumOptions, forceDeviceScaleFactor});

export const encode = async (video, opened,
                             {draft, sample, span, frameRange, trace = undefined, narration = false}, notices, showProgress, profiles = []) => {
  const {serveUrl, composition, browserExecutable, puppeteerInstance} = opened;
  const onBrowserLog = ({type, text}) => {
    trace?.log(text);
    if (!['warning', 'warn', 'error'].includes(type)) return;
    notices.set(text, (notices.get(text) ?? 0) + 1);
  };
  const quality = draft
    ? /** @type {const} */ ({scale: draftScale, jpegQuality: 70, crf: 30, x264Preset: 'veryfast'})
    : {jpegQuality: 95};
  let out = `out/${video}${draft ? '-draft' : ''}.mp4`;
  if (frameRange) out = `out/previews/${video}/${sample ? 'sample-' : ''}${frameRange.join('-')}.mp4`;
  if (span) out = `out/previews/${video}/replace-${span.replace(':', '-')}.mp4`;
  const tmp = out.replace(/\.mp4$/, '.' + process.pid + '.partial.mp4');
  mkdirSync(dirname(out), {recursive: true});
  const cuts = draft || sample || process.env.VIDEO_SCENE_IDR === '0' ? [] : keyTimes(
    scenesOf(video), frameRange, JSON.parse(process.env.VIDEO_LABEL_SCENES || '[]'));
  const concurrency = Math.min(7, cpus().length);
  // Picture-only patches mute the encoder. Scenes still see the same props as a final render.
  const inputProps = {audioSeconds: audioDurations(video)};
  const started = performance.now();
  const profile = {capture: 'unknown', concurrency, frameRange, firstMs: null, renderedMs: null, encodedMs: null};
  let tenth = 0;
  const onProgress = ({progress, renderedFrames, renderedDoneIn, encodedDoneIn}) => {
    if (renderedFrames > 0 && profile.firstMs === null) profile.firstMs = Math.round(performance.now() - started);
    if (renderedDoneIn != null) profile.renderedMs = renderedDoneIn;
    if (encodedDoneIn != null) profile.encodedMs = encodedDoneIn;
    if (showProgress && process.stdout.isTTY && progress * 10 >= tenth + 1) console.log(`${video}: ${++tenth * 10}%`);
  };
  try {
    const frames = async (score = undefined) => {
      rmSync(tmp, {force: true});
      if (profile.audio?.startsWith('retry:')) {
        notices.clear();
        Object.assign(profile, {capture: 'unknown', firstMs: null, renderedMs: null, encodedMs: null});
        tenth = 0;
      }
      const picture = encoder(cuts, profile);
      const selected = score ? {...composition, props: {mixed: score.mixed}} : composition;
      await renderMedia({serveUrl, composition: selected, codec: 'h264', outputLocation: tmp, imageFormat: 'jpeg',
        concurrency, inputProps, ...quality, chromiumOptions, browserExecutable, puppeteerInstance,
        ffmpegOverride: (opt) => score && opt.type === 'stitcher' ? score.override(picture(opt)) : picture(opt),
        frameRange, muted: Boolean(span && !narration), onProgress, onBrowserLog});
    };
    if (opened.candidate && !draft && !sample && (narration || !span && !frameRange)) await soundtrack(opened, tmp, frames, profile);
    else await frames();
    if (profile.capture !== 'shared') notices.set('Shared memory unavailable. Capture mode ' + profile.capture + '.', 1);
    profiles.push({...profile, totalMs: Math.round(performance.now() - started)});
    renameSync(tmp, out);
  } finally {
    rmSync(tmp, {force: true});
  }
  return out;
};
