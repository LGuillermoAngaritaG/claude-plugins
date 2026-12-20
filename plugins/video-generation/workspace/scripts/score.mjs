// Only for complete soundtracks on the measured Remotion / media / compositor / Chrome build.
// Try the PCM proof first. If it holds, libfdk can run while the browser draws the picture.
import {execFile, spawnSync} from 'node:child_process';
import {mkdtempSync, readFileSync, renameSync, rmSync} from 'node:fs';
import {promisify} from 'node:util';
import {pcmSeconds} from './pcm.mjs';
import {basename, dirname, join, resolve} from 'node:path';

const supported = (browser) => {
  if (process.platform !== 'darwin' || process.arch !== 'arm64' ||
      basename(dirname(browser)) !== '158.0.8127.2-remotion-v3') return false;
  if (JSON.parse(readFileSync('node_modules/mediabunny/package.json', 'utf8')).version !== '1.66.0') return false;
  return ['remotion', '@remotion/renderer', '@remotion/media', '@remotion/compositor-darwin-arm64']
    .every((module) => JSON.parse(readFileSync(join('node_modules', module, 'package.json'), 'utf8')).version === '4.0.550');
};

// Make the same priming adjustment as the pinned Remotion stitcher. In
// particular, the last packet's duration depends on the fast-start pass.
const audioArgs = (aac) => ['-itsoffset', '-42667us', '-i', aac, '-c:a', 'copy'];

const base = resolve('node_modules/@remotion/compositor-darwin-arm64');
const run = (args) => promisify(execFile)(join(base, 'ffmpeg'), ['-nostdin', '-hide_banner', '-loglevel', 'error', '-y', ...args],
  {env: {...process.env, DYLD_LIBRARY_PATH: base}, timeout: 600000});

const finishLate = async (dir, picture, aac) => {
  const mid = join(dir, 'mux.mp4');
  const done = join(dir, 'ready.mp4');
  await run(['-i', picture, ...audioArgs(aac), '-map', '0:v:0', '-map', '1:a:0', '-c:v', 'copy',
    '-r', '30', '-video_track_timescale', '90000', '-map_metadata', '-1', mid]);
  await run(['-i', mid, '-c', 'copy', '-movflags', 'faststart', done]);
  renameSync(done, picture);
};

export const soundtrack = async ({candidate, assets, browserExecutable, composition}, picture, render, profile) => {
  if (!candidate) return render();
  let dir, child, worker;
  try {
    const start = performance.now();
    let aac, ready = false;
    try {
      const plan = JSON.parse(candidate);
      if (!supported(browserExecutable) || composition.fps !== 30 || plan.total !== composition.durationInFrames) {
        throw new Error('unsupported tools or clock');
      }
      // MediaBunny reads even RIFX PCM as little-endian. Permit only RIFF
      // PCM with a single data chunk and consistent byte counts.
      const names = new Set(plan.clips.map((cue) => cue.file));
      if (plan.bed) names.add(plan.bed.file);
      for (const name of names) {
        if (name === 'music/pluck.flac') continue;
        if (!/^[\w.-]+(?:\/[\w.-]+)*\.wav$/.test(name) || /(^|\/)\.{1,2}(\/|$)/.test(name) || !pcmSeconds(join(assets, name))) {
          throw new Error('noncanonical wave file');
        }
      }
      dir = mkdtempSync(resolve('out/entry/score-'));
      const wav = join(dir, 'pcm.wav');
      aac = join(dir, 'mix.aac');
      const mix = spawnSync('.venv/bin/python', ['-B', 'scripts/score.py', assets, wav], {
        input: candidate, timeout: 30000, encoding: 'utf8', maxBuffer: 4096,
      });
      profile.mixMs = Math.round(performance.now() - start);
      if (mix.status !== 0) throw new Error(mix.stderr?.trim().slice(-128) || 'no PCM proof');
      const task = run(['-i', wav, '-c:a', 'libfdk_aac', '-f', 'adts', '-b:a', '320k', '-cutoff', '18000', aac]);
      child = task.child;
      worker = task.then(() => { ready = true; }, () => {}).finally(() => {
        profile.aacMs = Math.round(performance.now() - start) - profile.mixMs;
      });
    } catch (error) {
      profile.audio = 'browser: ' + error.message;
      return await render();
    }

    let mux = 'unknown';
    const override = (args) => {
      // Leave the renderer unmuted. Any authored soundtrack or unfamiliar
      // command invalidates the separate mix, even if we expected silence.
      if (mux !== 'unknown' || !args.includes('-an') || args.indexOf('-an') !== args.lastIndexOf('-an') ||
          args.includes('-c:a') || !args.includes('-i') || args.indexOf('-i') !== args.lastIndexOf('-i')) {
        mux = 'embedded audio or unfamiliar stitcher';
        return args;
      }
      // This hook is synchronous. If encoding is still in flight, keep
      // the completed picture and attach the sound without drawing again.
      mux = ready ? 'direct' : 'defer';
      return ready ? args.flatMap((arg) => arg === '-an' ? audioArgs(aac) : [arg]) : args;
    };

    try {
      await render({mixed: candidate, override});
      if (mux === 'defer') {
        const at = performance.now();
        await worker;
        if (!ready) throw new Error('AAC failed');
        await finishLate(dir, picture, aac);
        profile.deferredMs = Math.round(performance.now() - at);
      }
      if (mux === 'direct' || mux === 'defer') {
        profile.audio = 'overlap';
        return;
      }
      profile.audio = 'retry: ' + mux;
    } catch {
      profile.audio = 'retry: soundtrack render failed';
    }
    // The ordinary render is authoritative. Its errors must reach the caller.
    if (!ready) child.kill();
    await worker;
    return await render();
  } finally {
    if (dir) rmSync(dir, {recursive: true, force: true});
  }
};
