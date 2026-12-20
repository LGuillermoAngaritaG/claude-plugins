import React, {useEffect, useMemo, useState} from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {Audio} from '@remotion/media';
import {AbsoluteFill, Sequence, cancelRender, continueRender, delayRender, getInputProps, staticFile, useCurrentFrame} from 'remotion';
import {C, ramp, rnd} from './kit';

export const FPS = 30;
// Seconds of silence before the first line, between lines, and after the last line of a scene.
// A script.json can set its own with "pace": [lead, gap, tail]. A scene's "hold" adds seconds after its last line; only for the last scene (an end card).
const PACE = [0.4, 0.3, 0.7];

/** One spoken word: `at` and `end` are seconds since the scene started. */
export type Word = {w: string; at: number; end: number};
/** t = seconds since the scene started, b[i] = when narration line i starts, dur = scene length, words[i] = the words of line i. */
export type SceneProps = {t: number; b: number[]; dur: number; words: Word[][]};
type Script = {title: string; type?: string; seed?: string | number; pace?: number[]; scenes: {id: string; lines: string[]; hold?: number}[]};
// `gap` = the pause after a clip when it is not the usual one. `words` = [word, start, end] in seconds into the clip, written by scripts/align.py.
type Timing = Record<string, {file: string; dur: number; gap?: number; words?: (string | number)[][]}[]>;
/**
 * What a type of video looks like: its canvas, its background (any CSS background), the area text must stay in
 * [x0, y0, x1, y1], its smallest text, the fonts to wait for, `cut` = scenes cut instead of fading, and an
 * `overlay` drawn over every scene (captions). A video without a look is the 1920 x 1080 math look of src/kit.tsx.
 */
export type Look = {w: number; h: number; bg: string; safe: number[]; minText: number; fonts?: string[]; cut?: boolean; overlay?: React.FC<SceneProps>; vary?: (seed: string) => Partial<Look>};

/**
 * What makes one video differ from the next inside the same look: `<series>/<id>`, or the "seed" of its script.json.
 * A look file picks from its own short lists with `pick(seed, 'paper', [...])`, so a video always renders the same
 * way, two videos rarely match, and changing "seed" deals a video another hand.
 */
export const Seed = React.createContext('');
export const pick = <T,>(seed: string, what: string, from: T[]): T => from[Math.floor(rnd(0, seed + what) * from.length)];
/**
 * A YouTube channel's look, from src/channels/<name>.json of the workspace (the explainer-video skill,
 * references/channels.md): its grounds, its accent, the colour of text on the ground, the colour of the spoken word.
 */
export type Channel = {name: string; grounds?: string[]; accent?: string; ink?: string; caption_hot?: string};
/** The channel of this video, or null: a kit takes its defaults from it, so a video without one looks as it always did. */
export const Theme = React.createContext<Channel | null>(null);
/** The size of the frame of this video, from its look: a kit that draws for both shapes (landscape and upright) reads it. */
export const Canvas = React.createContext({w: 1920, h: 1080});
/** True inside the player. False where scripts/stills.mjs walks the scenes without drawing them, where a video file cannot play. */
export const Live = React.createContext(false);
const seedOf = (def: VideoDef, series: string) => String(def.script.seed ?? `${series}/${def.id}`);
/** A sound effect: public/sfx/<name>.wav, or a file under public/ named with its extension, starting `at` seconds into its scene. `len` plays only that many seconds of it, from `skip` seconds in. */
export type Cue = {at: number; name: string; vol?: number; len?: number; skip?: number};
/** The music under every video that sets no `bed` of its own (the user's pick, 2026-10-31): about 18 dB under the voice. `bed: null` for silence. */
export const BED = {name: 'music/pluck.flac', vol: 0.13};
export type VideoDef = {
  id: string;
  script: Script;
  timing: Timing;
  scenes: Record<string, React.FC<SceneProps>>;
  look?: Look;
  /** The channel the video is made for: its grounds replace the look's, its colours the kit's defaults. */
  channel?: Channel;
  /** Sound effects per scene id, from the same `b` and `words` the scene gets. */
  sounds?: Record<string, (b: number[], dur: number, words: Word[][]) => Cue[]>;
  /** A quiet loop under the whole video: public/sfx/<name>.wav, or a file under public/ named with its extension (music). */
  bed?: {name: string; vol?: number} | null;
  /** The art.json of the video (scripts/art.py): its images are loaded before the first frame. */
  art?: Record<string, {src: string; ink?: string}>;
};

const layout = (v: VideoDef, expected?: string) => {
  const [lead, gap, tail] = v.script.pace ?? PACE;
  const segments = v.script.scenes.map(({id, hold = 0}) => {
    let t = lead;
    let last = 0;
    const clips = v.timing[id].map((c) => {
      const at = t;
      last = c.gap ?? gap;
      t += c.dur + last;
      return {file: c.file, at, words: (c.words ?? []).map(([w, a, e]) => ({w: String(w), at: at + Number(a), end: at + Number(e)}))};
    });
    return {id, clips, frames: Math.round((t - last + tail + hold) * FPS)};
  });
  // Selection and each render tab must agree with the planner, even if a module
  // mutates its JSON imports. Reordering two scenes can keep the total unchanged.
  if (expected && JSON.stringify(segments.map((s) => [s.id, s.frames, s.clips.map((c) => c.at)])) !== expected) {
    throw new Error(v.id + ': browser scene clock differs from script.json or timing.json. Check order, duration and cue times.');
  }
  return segments;
};

/** The second at which `text` is first said in line `i`, to place a cue on a word: `ramp(t, said(words, 2, 'knife'))`. */
export const said = (words: Word[][], i: number, text: string) => {
  const key = (s: string) => s.toLowerCase().replace(/[^\p{L}\p{N}]/gu, '');
  const hit = (words[i] ?? []).find((x) => key(x.w).startsWith(key(text)));
  if (!hit) throw new Error(`line ${i} never says "${text}" (or scripts/align.py has not run): ${(words[i] ?? []).map((x) => x.w).join(' ')}`);
  return hit.at;
};

export const frames = (v: VideoDef, expected?: string) => layout(v, expected).reduce((n, s) => n + s.frames, 0);

// A scene that reads a line the script does not have would animate on NaN and look fine. Fail instead.
const strict = (b: number[], id: string) =>
  new Proxy(b, {
    get(o, k, r) {
      if (typeof k === 'string' && /^\d+$/.test(k) && Number(k) >= o.length) {
        throw new Error(`scene "${id}" uses line ${k} but the script has ${o.length}`);
      }
      return Reflect.get(o, k, r);
    },
  });

const Scene: React.FC<Omit<SceneProps, 't'> & {Comp: React.FC<SceneProps>; look?: Look}> = ({Comp, look, ...p}) => {
  const t = useCurrentFrame() / FPS;
  return (
    <AbsoluteFill style={{opacity: look?.cut ? 1 : Math.min(ramp(t, 0, 0.3), 1 - ramp(t, p.dur - 0.3, 0.3))}}>
      <Live.Provider value={true}>
        <Comp t={t} {...p} />
      </Live.Provider>
      {look?.overlay && <look.overlay t={t} {...p} />}
    </AbsoluteFill>
  );
};

const effect = (name: string) => name.includes('.') ? name : `sfx/${name}.wav`;
const audioTracks = (def: VideoDef, series: string, scenes: ReturnType<typeof layout>) => {
  let start = 0;
  const parts = scenes.map((s) => {
    const from = start;
    start += s.frames;
    const fx = def.sounds?.[s.id]?.(s.clips.map((c) => c.at), s.frames / FPS, s.clips.map((c) => c.words)) ?? [];
    return {
      from,
      voice: s.clips.map((c) => ({
        file: 'audio/' + series + '/' + def.id + '/' + c.file, at: Math.round(c.at * FPS), stop: start,
      })),
      sounds: fx.map((cue) => ({
        file: effect(cue.name), at: from + Math.round(cue.at * FPS), skip: Math.round((cue.skip ?? 0) * FPS),
        n: cue.len ? Math.round(cue.len * FPS) : undefined, volume: cue.vol ?? 0.3,
      })),
    };
  });
  const bed = def.bed === undefined ? BED : def.bed;
  return {total: start, parts, bed: bed && {file: effect(bed.name), volume: Math.SQRT2 * (bed.vol ?? 0.12)}};
};

// Selection proposes a soundtrack. Each render tab must independently resolve exactly the same tracks.
const snapshot = ({parts, total, bed}: ReturnType<typeof audioTracks>) => JSON.stringify({
  total, clips: parts.flatMap(({from, voice, sounds}) => [
    ...voice.map((c) => ({...c, at: from + c.at})), ...sounds,
  ]), bed,
});

export const scoreFor = (def: VideoDef, series: string, expected?: string) => {
  const tracks = audioTracks(def, series, layout(def, expected));
  // A negative local start trims a nested voice at its parent scene.
  // Converting it to a positive global time would put sound in the previous shot.
  if (tracks.parts.some((s) => s.voice.some((v) => v.at < 0))) return;
  return snapshot(tracks);
};

const Sound: React.FC<{cue: ReturnType<typeof audioTracks>['parts'][number]['sounds'][number]}> = ({cue}) => {
  const n = cue.n ?? Infinity;
  // A slice of a long sound ends with a short fade, not a click.
  return <Audio src={staticFile(cue.file)} trimBefore={cue.skip} volume={(f) => cue.volume * Math.max(0, Math.min(1, (n - f) / 4))} />;
};

const FONTS = ['', 'bold ', 'italic ']
  .map((s) => `${s}40px KaTeX_Main`)
  .concat('italic 40px KaTeX_Math', 'bold 40px KaTeX_Math', '40px KaTeX_Typewriter', '40px KaTeX_AMS', ...[1, 2, 3, 4].map((n) => `40px KaTeX_Size${n}`));

const held: HTMLImageElement[] = [];

// ---- for scripts/stills.mjs only ----

const num = (v: string | null | undefined) => (v ? parseFloat(v) : 1);

// A browser can discard a shape before the viewer sees it. A good-looking
// still and a clean encoded file therefore aren't enough to detect this.
const invalidShapes = (root: ParentNode) => {
  const errors = new Set<string>();
  for (const el of root.querySelectorAll('svg :is(rect,circle,ellipse)')) {
    for (const attr of ['width', 'height', 'r', 'rx', 'ry']) {
      const raw = el.getAttribute(attr);
      if (raw === null) continue;
      const n = Number.parseFloat(raw);
      if (n < 0 || /^(?:[+-]?Infinity|NaN)(?:px|%)?$/.test(raw.trim()))
        errors.add('Invalid SVG ' + el.localName + ' ' + attr + (n < 0 ? ' below zero' : ' is not finite'));
    }
  }
  return [...errors];
};

/**
 * Walks every scene in half-second steps, without drawing it, and returns the stretches where the viewer
 * has nothing to watch: `empty` = only the heading is on screen, `frozen` = nothing changes at all,
 * `fades` = things fade in or out but nothing moves, `still` = a still picture or page (`data-still`) is all there is,
 * however its camera moves, with no 3D and no clip on screen. Elements marked `data-ambient` are left out.
 */
const scan = (def: VideoDef, seed: string, errors: string[]) =>
  layout(def).flatMap((s, i, all) => {
    const dur = s.frames / FPS;
    const b = s.clips.map((c) => c.at);
    const words = s.clips.map((c) => c.words);
    const Comp = def.scenes[s.id];
    const runs: {scene: string; kind: string; from: number; to: number}[] = [];
    const close = (kind: string, from: number | null, to: number, min: number) => {
      if (from !== null && to - from >= min) runs.push({scene: s.id, kind, from, to});
    };
    const last = ['', '', ''];
    const since = [0.5, 0.5, 0.5];
    // The final math recap is a list by design. Keep the motion check
    // for every other ending, including math lessons without a recap.
    const moving = !!def.look || (def.script.type ?? 'math') !== 'math' || i < all.length - 1 || s.id !== 'recap';
    // Runs of equal marks: [0] the scene as drawn (5 s is a long hold), [1] the scene without its opacities (10 s of
    // fades only), [2] the scene with each still picture as one fixed mark (3 s of a picture alone is a slideshow).
    const kinds: [string, number][] = [['frozen', 5], ['fades', 10], ['still', 3]];
    const step = (marks: string[], t: number) =>
      marks.forEach((m, k) => {
        if (m === last[k]) return;
        if (moving) close(kinds[k][0], since[k], t, kinds[k][1]);
        last[k] = m;
        since[k] = t;
      });
    let bare: number | null = 0;
    const seenErrors = new Set<string>();
    for (let t = 0.5; t < dur - 0.3; t += 0.5) {
      const html = renderToStaticMarkup(
        <Seed.Provider value={seed}>
          <Comp t={t} b={b} dur={dur} words={words} />
        </Seed.Provider>,
      );
      const div = document.createElement('div');
      div.innerHTML = html;
      for (const problem of invalidShapes(div)) {
        if (!seenErrors.has(problem)) errors.push(problem + ' in ' + s.id + ' at ' + t + 's');
        seenErrors.add(problem);
      }
      div.querySelectorAll('[data-ambient]').forEach((el) => el.remove()); // decoration that never stops moving
      // What the viewer can see apart from the heading: text and shapes that are not faded out.
      const shown = Array.from(div.querySelectorAll<HTMLElement>('[data-box], div:empty, :is(path, line, circle, rect, ellipse, polygon, polyline, text, image):not(defs *), img')).some((el) => {
        if (el.matches('[data-box]') && num(el.style.top) <= 150) return false;
        let o = 1;
        for (let e: HTMLElement | null = el; e && e !== div; e = e.parentElement) o *= num(e.style.opacity || e.getAttribute('opacity'));
        return o > 0.1;
      });
      if (shown) {
        close('empty', bare, t, 1.5);
        bare = null;
      } else if (bare === null) bare = t;
      const fades = div.innerHTML.replace(/opacity[:=]"?[\d.e-]+/g, '');
      // For "nothing changes", what the viewer cannot see does not count, even if it moves.
      div.querySelectorAll<HTMLElement>('*').forEach((el) => {
        if (num(el.style.opacity || el.getAttribute('opacity')) <= 0.1) el.remove();
      });
      const drawn = div.innerHTML;
      // A picture's slow camera or a page's marker is not motion: only something else that changes is.
      const pics = !!div.querySelector('[data-still]') && !div.querySelector('[data-stage], [data-clip]');
      div.querySelectorAll('[data-still]').forEach((el) => el.replaceWith(document.createElement('i')));
      step([drawn, fades, pics ? div.innerHTML : `none ${t}`], t);
    }
    close('empty', bare, dur, 1.5);
    step(['', '', ''], dur);
    // A hold inside a stretch of fades, or a still picture inside a hold, is the same complaint twice.
    const inside = (r: {from: number; to: number}, kind: string) => runs.some((f) => f.kind === kind && f.from <= r.from && r.to <= f.to);
    return runs.filter((r) => !(r.kind === 'frozen' && inside(r, 'fades')) && !(r.kind === 'still' && inside(r, 'frozen')));
  });

// `label` names the frame in a corner of the still. `boxes` logs where every visible piece of text sits,
// so the script can report text that overlaps, leaves the canvas or is too small. `scan` logs the dead stretches.
const Probe: React.FC<{def: VideoDef; seed: string}> = ({def, seed}) => {
  const props = getInputProps() as {label?: string; labels?: Record<number, string>; boxes?: boolean; scan?: boolean};
  const frame = useCurrentFrame();
  const label = props.labels?.[frame] ?? props.label;
  useEffect(() => {
    if (!props.boxes || (props.labels && !label)) return;
    const handle = delayRender('boxes');
    // On a reused page the fonts may resolve before the new scene has loaded its
    // pictures or received data. Wait for the same handles as the renderer.
    let cancelled = false;
    const measure = async () => {
      try {
        await document.fonts.ready;
        do {
          await new Promise<void>((done) => requestAnimationFrame(() => done()));
          if (cancelled) return;
        } while (window.remotion_delayRenderHandles.some((h) => h !== handle));
        // Opacity of an element as the viewer sees it: its own times that of everything around it.
        const seen = (el: Element | null): number => (el ? Number(getComputedStyle(el).opacity) * seen(el.parentElement) : 1);
        const strokes = Array.from(document.querySelectorAll<SVGGeometryElement>('svg :is(path, line, circle, rect, ellipse, polygon, polyline):not(defs *)'))
          .filter((s) => getComputedStyle(s).stroke !== 'none' && seen(s) * Number(getComputedStyle(s).strokeOpacity) > 0.3)
          .flatMap((s) => {
            const m = s.getScreenCTM();
            return m ? [{s, box: s.getBoundingClientRect(), inv: m.inverse()}] : [];
          });
        const out = Array.from(document.querySelectorAll('[data-box], svg text'))
          .filter((el) => !el.parentElement?.closest('[data-box]'))
          .flatMap((el) => {
            const r = {x0: 1e9, y0: 1e9, x1: -1e9, y1: -1e9, o: 0, small: 1e9};
            const walk = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
            for (let n = walk.nextNode(); n; n = walk.nextNode()) {
              const o = seen(n.parentElement);
              if (!n.textContent?.trim() || o < 0.15) continue;
              const range = document.createRange();
              range.selectNodeContents(n);
              const q = range.getBoundingClientRect();
              if (!q.width) continue;
              r.x0 = Math.min(r.x0, q.left);
              r.y0 = Math.min(r.y0, q.top);
              r.x1 = Math.max(r.x1, q.right);
              r.y1 = Math.max(r.y1, q.bottom);
              r.o = Math.max(r.o, o);
              r.small = Math.min(r.small, parseFloat(getComputedStyle(n.parentElement!).fontSize));
            }
            if (r.x1 <= r.x0) return [];
            const size = parseFloat(getComputedStyle(el).fontSize);
            // A stroke (a curve, an arrow, the edge of a box) that passes through the ink of this text.
            const struck = strokes.some(({s, box, inv}) => {
              if (box.right < r.x0 || box.left > r.x1 || box.bottom < r.y0 || box.top > r.y1) return false;
              for (let i = 1; i < 8; i++) {
                for (let j = 1; j < 4; j++) {
                  const p = new DOMPoint(r.x0 + ((r.x1 - r.x0) * i) / 8, r.y0 + size * 0.25 + ((r.y1 - r.y0 - size * 0.5) * j) / 4).matrixTransform(inv);
                  if (s.isPointInStroke(p)) return true;
                }
              }
              return false;
            });
            const all = (el.textContent ?? '').trim();
            return [{...r, size, struck, text: all.slice(0, 40), words: all.split(/\s+/).length, caption: el.hasAttribute('data-caption'), offstage: el.hasAttribute('data-offstage')}];
          });
        // The lines of the explainer kit's tags, in frame pixels, for lines that cross.
        const lines = Array.from(document.querySelectorAll<SVGLineElement>('line[data-tag-line]'))
          .filter((l) => seen(l) > 0.3)
          .map((l) => ({text: l.dataset.tagLine ?? '', at: ['x1', 'y1', 'x2', 'y2'].map((a) => Number(l.getAttribute(a)))}));
        const {w, h, safe, minText} = def.look ?? {w: 0, h: 0, safe: null, minText: 0};
        const errors: string[] = [];
        const dead = props.scan && frame === 0 ? scan(def, seed, errors) : [];
        console.log(`BOXES ${JSON.stringify({frame, out, lines, shapes: invalidShapes(document), errors, scan: dead, w, h, safe, minText})}`);
      } finally {
        if (!cancelled) continueRender(handle);
      }
    };
    void measure().catch(cancelRender);
    return () => {
      cancelled = true;
      if (window.remotion_delayRenderHandles.includes(handle)) continueRender(handle);
    };
  }, [props.boxes, props.scan, frame, label, def, seed]);
  return label ? <div style={{position: 'absolute', right: 14, bottom: 6, font: '26px KaTeX_Typewriter, monospace', color: C.grey}}>{label}</div> : null;
};

export const Video: React.FC<{def: VideoDef; series: string; expected?: string; mixed?: string}> = ({def: plain, series, expected, mixed}) => {
  const seed = seedOf(plain, series);
  const theme = plain.channel ?? null;
  const def = useMemo(() => {
    const ground = theme?.grounds ? {bg: pick(seed, 'ground', theme.grounds)} : {};
    return plain.look && (plain.look.vary || theme?.grounds) ? {...plain, look: {...plain.look, ...plain.look.vary?.(seed), ...ground}} : plain;
  }, [plain, seed, theme]);
  const {boxes, audioSeconds} = getInputProps() as {boxes?: boolean; audioSeconds?: Record<string, number>};
  const preview = Boolean(boxes);
  // Rendering an expired Audio still asks the media worker for every frame.
  // Use real PCM lengths and allow two frames of tail. Playback in Studio
  // and files with uncertain lengths retain the original unbounded Sequence.
  const endOf = (file: string) => {
    const seconds = audioSeconds?.[file];
    return typeof seconds === 'number' && seconds > 0 && Number.isFinite(seconds) ? Math.ceil(seconds * FPS) + 2 : undefined;
  };
  // Hold the first frame until the fonts and the images are in, or early frames render in a fallback serif or without their picture.
  const [handle] = useState(() => delayRender('fonts and images'));
  useEffect(() => {
    const images = Object.values(def.art ?? {}).flatMap((a) => (a.ink ? [a.src, a.ink] : [a.src])).map((src) => {
      const img = new Image();
      img.src = staticFile(src);
      held.push(img); // kept, so the decoded picture stays in memory
      return img.decode();
    });
    Promise.all([...FONTS.concat(def.look?.fonts ?? []).map((f) => document.fonts.load(f)), ...images])
      .then(() => continueRender(handle)).catch(cancelRender);
  }, [handle, def]);

  const scenes = useMemo(() => layout(def, expected), [def, expected]);
  const total = scenes.reduce((n, s) => n + s.frames, 0);
  const tracks = useMemo(() => {
    if (preview) return null;
    const plan = audioTracks(def, series, scenes);
    if (!mixed) return plan;
    if (mixed !== snapshot(plan)) throw new Error('Sound cues changed between selection and rendering');
    return null;
  }, [preview, def, series, scenes, mixed]);
  const bed = tracks?.bed;
  let from = 0;
  return (
    <Seed.Provider value={seed}>
    <Theme.Provider value={theme}>
    <Canvas.Provider value={{w: def.look?.w ?? 1920, h: def.look?.h ?? 1080}}>
    <AbsoluteFill style={{background: def.look?.bg ?? C.bg}}>
      {scenes.map((s, index) => {
        const start = from;
        from += s.frames;
        const b = s.clips.map((c) => c.at);
        const words = s.clips.map((c) => c.words);
        const dur = s.frames / FPS;
        return (
          <React.Fragment key={s.id}>
            <Sequence from={start} durationInFrames={s.frames}>
              <Scene Comp={def.scenes[s.id]} look={def.look} b={strict(b, s.id)} dur={dur} words={words} />
              {tracks?.parts[index].voice.map(({file, at}) => (
                <Sequence key={file} from={at} durationInFrames={endOf(file)}>
                  <Audio src={staticFile(file)} />
                </Sequence>
              ))}
            </Sequence>
            {/* Outside the scene, so the tail of a sound is not cut where the scene ends. */}
            {tracks?.parts[index].sounds.map((cue, i) => (
              <Sequence key={i} from={cue.at} durationInFrames={cue.n ?? endOf(cue.file)}>
                <Sound cue={cue} />
              </Sequence>
            ))}
          </React.Fragment>
        );
      })}
      {/* The volume counts frames from the start of the file: "extend" keeps counting through the loops, so the bed fades in once and out at the end.
          The voice and most effects are mono, which @remotion/media plays 3 dB louder than the old <Audio> did; the bed is stereo and is not,
          so it gets the same 3 dB (SQRT2) to keep the mix the guides were written for. */}
      {bed && <Audio loop loopVolumeCurveBehavior="extend" src={staticFile(bed.file)} volume={(f) => bed.volume * Math.min(1, f / FPS, (total - f) / FPS)} />}
      <Probe def={def} seed={seed} />
    </AbsoluteFill>
    </Canvas.Provider>
    </Theme.Provider>
    </Seed.Provider>
  );
};
