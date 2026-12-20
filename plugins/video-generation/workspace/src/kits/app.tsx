// The app look: an upright ad where the real app is the picture. Screens filmed by scripts/capture.mjs fill a rounded
// window and a camera moves over them: it glides to the part the voice names, a finger taps, a marker lights the words.
// For organic Shorts, Reels and TikTok posts, 1080 x 1920. A paid ad needs the stricter box of src/kits/ad.tsx.
import React, {useContext} from 'react';
import {Video} from '@remotion/media';
import {Easing, staticFile} from 'remotion';
import {Canvas, Live, Look, SceneProps, VideoDef} from '../engine';
import {lerp, lin, ramp} from '../kit';
import {captions, font} from './shared';

export const W = 1080;
export const H = 1920;
font('Geist', 'Geist.woff2', '100 900');
font('Instrument Serif', 'InstrumentSerif-Italic.woff2');
const SANS = 'Geist, sans-serif';

/** What an app's own page looks like: its ground, its text colour, the colour of the marks, the soft lights behind. */
export type Brand = {ground: string; ink: string; hot: string; lights: string[]; dark?: boolean; serif?: boolean};
/** A filmed screen. Give the video `art: {...S, logo: {src}}`, so every picture is loaded before the first frame. */
export type Shot = {src: string; w: number; h: number; boxes: Record<string, number[]>};

const BrandContext = React.createContext<Brand>({ground: '#fff', ink: '#111', hot: '#2563eb', lights: []});

const captionOf = (b: Brand) => captions({y: 1440, size: 68, max: 20, family: SANS, weight: 800, color: b.ink, hot: () => b.hot});
/** Every scene of the ad sits on the app's ground, with slow lights in its colours and captions at y 1440. */
const on = (brand: Brand, Comp: React.FC<SceneProps>, caption = true): React.FC<SceneProps> => (p) => {
  const {w, h} = useContext(Canvas);
  return (
  <BrandContext.Provider value={brand}>
    <div data-ambient="" style={{position: 'absolute', inset: 0, overflow: 'hidden', background: brand.ground}}>
      {brand.lights.map((c, i) => {
        const a = p.t * 0.25 + i * 1.7;
        return <div key={i} style={{position: 'absolute', left: w * (0.5 + 0.42 * Math.cos(a)) - 420, top: h * (0.5 + 0.4 * Math.sin(a * 0.8 + i)) - 420, width: 840, height: 840, background: `radial-gradient(closest-side, ${c}, transparent)`}} />;
      })}
    </div>
    <Comp {...p} />
    {caption && React.createElement(captionOf(brand), p)}
  </BrandContext.Provider>
  );
};

/** Puts every scene of an ad on the app's ground. `titled`: the scenes whose `Title` already says the line, so they get no captions. */
export const app = (brand: Brand, def: VideoDef, titled = ['hook']): VideoDef => ({
  ...def,
  scenes: Object.fromEntries(Object.entries(def.scenes).map(([id, Comp]) => [id, on(brand, Comp, !titled.includes(id))])),
});

/** Text and screens end above y 1350, over the captions. */
export const appLook = (b: Brand): Look => ({
  w: W,
  h: H,
  bg: b.ground,
  safe: [70, 200, 1010, 1520],
  minText: 40,
  fonts: ['800 60px Geist', 'italic 60px "Instrument Serif"'],
  cut: true,
});

/** A headline that rises word by word. `em` is its second line: in the hot colour, or the brand's italic serif. */
export const Title: React.FC<{t: number; at?: number; out?: number; y?: number; size?: number; children: string; em?: string}> = ({t, at = 0, out, y = 330, size = 104, children, em}) => {
  const b = useContext(BrandContext);
  const gone = out === undefined ? 0 : ramp(t, out, 0.3);
  if (t < at || gone >= 1) return null;
  const words = (s: string, from: number) =>
    s.split(' ').map((w, i) => {
      const p = at === 0 ? 1 : ramp(t, at + (from + i) * 0.07, 0.4); // the first frame of a feed post already says it all
      return <span key={i} style={{display: 'inline-block', opacity: p, transform: `translateY(${((1 - p) * 40).toFixed(1)}px)`, marginRight: '0.24em'}}>{w}</span>;
    });
  return (
    <div data-box="" style={{position: 'absolute', left: 70, top: y, width: 940, transform: `translateY(calc(-50% - ${(gone * 60).toFixed(1)}px)) scale(${(at === 0 ? lerp(0.95, 1, ramp(t, 0, 0.8)) : 1).toFixed(3)})`, opacity: 1 - gone, textAlign: 'center', font: `800 ${size}px/1.06 ${SANS}`, letterSpacing: -size * 0.035, color: b.ink}}>
      <div>{words(children, 0)}</div>
      {em && <div style={{color: b.hot, ...(b.serif ? {font: `italic ${Math.round(size * 1.1)}px/1.06 "Instrument Serif", serif`, letterSpacing: -1} : {})}}>{words(em, children.split(' ').length)}</div>}
    </div>
  );
};

/** One stop of the camera: from second `at`, the window shows `w` CSS px of the screen, centred on (`x`, `y`). `cut` leaves out the fade from the stop before it: for screens filmed in a row, which would show doubled words. */
export type View = {at: number; shot: Shot; y: number; x?: number; w?: number; cut?: boolean};
/** The stop that brings a named box of the screen to the middle of the window; the sides of the page stay in, so no line of text is cut. `dy` moves the centre down by CSS px. */
export const see = (at: number, shot: Shot, box: string, dy = 0): View => {
  const [, by, , bh] = shot.boxes[box];
  return {at, shot, y: by + bh / 2 + dy, w: shot.w * 0.96};
};
/** A light on part of a screen while the voice talks about it: `pen` runs a marker over it, `ring` draws a frame round it, in the hot colour or `color`. */
export type Mark = {at: number; off?: number; shot: Shot; box: string; kind?: 'pen' | 'ring'; pad?: number; color?: string};
/** A finger that comes in and taps the middle of a box at `at`. */
export type Tap = {at: number; shot: Shot; box: string};

const glide = Easing.bezier(0.6, 0, 0.15, 1);

/**
 * The app's window. `views` are the stops of its camera: between two stops on the same screen it glides, a stop on
 * another screen, or far down the same one, cuts to it with a short fade, so a tap can change the state in place. The camera never rests: it keeps
 * closing in slowly. `rise` slides the window up at its start. `left` and `ww` place it in a landscape video.
 */
export const Screen: React.FC<{t: number; views: View[]; marks?: Mark[]; taps?: Tap[]; left?: number; ww?: number; top?: number; h?: number; rise?: boolean; at?: number}> = ({t, views, marks = [], taps = [], left = 70, ww = 940, top = 220, h = 1120, rise, at = 0}) => {
  const b = useContext(BrandContext);
  const up = rise ? ramp(t, at, 0.7) : 1;
  if (up <= 0) return null;
  const k = Math.max(0, views.filter((v) => t >= v.at).length - 1);
  const cam = (v: View) => ({x: v.x ?? v.shot.w / 2, y: v.y, w: v.w ?? v.shot.w});
  const near = (i: number) => i > 0 && views[i - 1].shot.src === views[i].shot.src && (Math.abs(views[i - 1].y - views[i].y) * ww) / cam(views[i]).w < h / 2;
  // Where the camera is at stop i, gliding from the stop before it when that one is near.
  const pose = (i: number, t: number) => {
    const v = views[i];
    const prev = views[i - 1];
    const c = cam(v);
    const p = near(i) ? glide(Math.min(1, Math.max(0, (t - v.at) / 1.1))) : 1;
    const f = prev && p < 1 ? cam(prev) : c;
    const w = lerp(f.w, c.w, p) * (1 - 0.003 * Math.min(5, Math.max(0, t - views[0].at)));
    const z = ww / w;
    const half = h / z / 2;
    const y = v.shot.h * z <= h ? v.shot.h / 2 : Math.min(v.shot.h - half, Math.max(half, lerp(f.y, c.y, p)));
    const x = Math.min(v.shot.w - w / 2, Math.max(w / 2, lerp(f.x, c.x, p)));
    return {z, x: ww / 2 - x * z, y: h / 2 - y * z};
  };
  const layer = (i: number, o: number) => {
    const v = views[i];
    const {z, x, y} = pose(i, t);
    // Lines of text that jump 50 px a frame flicker: while the camera glides, the picture smears along its way, like a real one.
    const smear = Math.min(8, Math.abs(y - pose(i, t - 1 / 30).y) * 0.3);
    return (
      <div key={i} style={{filter: smear > 1 ? `url(#smear${i})` : undefined, position: 'absolute', left: 0, top: 0, width: v.shot.w, height: v.shot.h, transformOrigin: '0 0', transform: `translate(${x.toFixed(2)}px, ${y.toFixed(2)}px) scale(${z.toFixed(4)})`, opacity: o}}>
        <svg width={0} height={0} style={{position: 'absolute'}}>
          <filter id={`smear${i}`} x="0" y="0" width="1" height="1">
            <feGaussianBlur stdDeviation={`0 ${(smear / z).toFixed(2)}`} />
          </filter>
        </svg>
        <img src={staticFile(v.shot.src)} style={{position: 'absolute', left: 0, top: 0, width: v.shot.w, height: v.shot.h}} />
        {marks.map((m, j) => {
          if (m.shot.src !== v.shot.src || t < m.at) return null;
          const p = ramp(t, m.at, 0.6);
          const fade = m.off === undefined ? 1 : 1 - ramp(t, m.off, 0.3);
          const pad = m.pad ?? 5;
          const [bx, by, bw, bh] = m.shot.boxes[m.box];
          const [mx, my, mw, mh] = [bx - pad, by - pad, bw + 2 * pad, bh + 2 * pad];
          return m.kind === 'ring' ? (
            <div key={j} style={{position: 'absolute', left: mx, top: my, width: mw, height: mh, borderRadius: 10, boxShadow: `0 0 0 ${(3 + 5 * (1 - p)).toFixed(1)}px ${m.color ?? b.hot}, 0 0 0 2000px rgba(0,0,0,${(0.16 * p).toFixed(3)})`, opacity: p * fade}} />
          ) : (
            <div key={j} style={{position: 'absolute', left: mx, top: my, width: mw * p, height: mh, borderRadius: 6, background: m.color ?? b.hot, opacity: 0.26 * fade, mixBlendMode: b.dark ? 'screen' : 'multiply'}} />
          );
        })}
        {taps.map((f, j) => {
          const d = t - f.at;
          if (d < -0.7 || d > 0.6) return null;
          const come = glide(Math.min(1, (d + 0.7) / 0.6));
          const [bx, by, bw, bh] = f.shot.boxes[f.box];
          const cx = bx + bw / 2 + (1 - come) * 60;
          const cy = by + bh / 2 + (1 - come) * 110;
          const press = d < -0.1 ? 1 : lerp(0.72, 1, ramp(t, f.at, 0.25));
          return (
            <React.Fragment key={j}>
              {d > 0 && <div style={{position: 'absolute', left: cx - 40 * lin(d, 0, 0.45), top: cy - 40 * lin(d, 0, 0.45), width: 80 * lin(d, 0, 0.45), height: 80 * lin(d, 0, 0.45), borderRadius: 99, border: `3px solid ${b.hot}`, opacity: 1 - lin(d, 0.1, 0.45)}} />}
              <div style={{position: 'absolute', left: cx - 17, top: cy - 17, width: 34, height: 34, borderRadius: 17, background: 'rgba(120,120,125,.55)', border: '2px solid #fff', boxShadow: '0 3px 10px rgba(0,0,0,.35)', transform: `scale(${press.toFixed(3)})`, opacity: lin(d, -0.7, 0.2) * (1 - lin(d, 0.3, 0.3))}} />
            </React.Fragment>
          );
        })}
      </div>
    );
  };
  const swap = k > 0 && !near(k) && !views[k].cut ? lin(t, views[k].at, 0.18) : 1;
  return (
    <div style={{position: 'absolute', left, top, width: ww, height: h, borderRadius: 44, overflow: 'hidden', background: b.dark ? '#1f1f1f' : '#fff', border: `2px solid ${b.dark ? 'rgba(255,255,255,.14)' : 'rgba(0,0,0,.08)'}`, boxShadow: `0 40px 110px rgba(0,0,0,${b.dark ? 0.6 : 0.16})`, opacity: Math.min(1, up * 2), transform: `translateY(${((1 - up) * 80).toFixed(1)}px)`}}>
      {swap < 1 && layer(k - 1, 1)}
      {layer(k, swap)}
    </div>
  );
};

/** One stop of the camera over a film: from second `at`, the window shows `zoom` times the height of the window, centred on (`x`, `y`), 0 to 1 of the film. */
export type Pan = {at: number; x: number; y: number; zoom: number};
/**
 * A film of the app in use (a game being played) in the app's window, its camera following the action. `src` is a file
 * under public/, `ratio` its width over its height, `from` the second it starts at, `vol` the level of its own sound.
 */
export const Film: React.FC<{t: number; src: string; pans: Pan[]; ratio?: number; from?: number; vol?: number; top?: number; h?: number}> = ({t, src, pans, ratio = 16 / 9, from = 0, vol = 0, top = 220, h = 1120}) => {
  const b = useContext(BrandContext);
  const live = useContext(Live);
  const ww = 940;
  const k = Math.max(0, pans.filter((v) => t >= v.at).length - 1);
  const p = k ? glide(Math.min(1, (t - pans[k].at) / 0.9)) : 1;
  const [f, c] = [pans[Math.max(0, k - 1)], pans[k]];
  const vh = h * lerp(f.zoom, c.zoom, p);
  const vw = vh * ratio;
  const left = Math.max(ww - vw, Math.min(0, ww / 2 - lerp(f.x, c.x, p) * vw));
  const up = Math.max(h - vh, Math.min(0, h / 2 - lerp(f.y, c.y, p) * vh));
  const style: React.CSSProperties = {position: 'absolute', left, top: up, width: vw, height: vh};
  return (
    <div style={{position: 'absolute', left: 70, top, width: ww, height: h, borderRadius: 44, overflow: 'hidden', background: '#000', border: `2px solid ${b.dark ? 'rgba(255,255,255,.14)' : 'rgba(0,0,0,.08)'}`, boxShadow: '0 40px 110px rgba(0,0,0,.5)'}}>
      {live ? <Video src={staticFile(src)} trimBefore={Math.round(from * 30)} volume={vol} style={style} /> : <div data-clip="" style={style} />}
    </div>
  );
};

/** The last scene: logo, name, what it is, and one button with the same words as the button on the app's page. `note`: what the viewer needs to run it. */
export const End: React.FC<{t: number; logo: string; name: string; line: string; cta: string; url: string; note?: string}> = ({t, logo, name, line, cta, url, note}) => {
  const b = useContext(BrandContext);
  const put = (at: number, y: number): React.CSSProperties => ({position: 'absolute', left: W / 2, top: y, whiteSpace: 'nowrap', opacity: lin(t, at, 0.25), transform: `translate(-50%, -50%) translateY(${((1 - ramp(t, at, 0.45)) * 40).toFixed(1)}px)`});
  const press = 1 + 0.035 * Math.max(0, Math.sin((t - 1.2) * 4)) * lin(t, 1.2, 0.3);
  return (
    <div style={{fontFamily: SANS, color: b.ink}}>
      <img src={staticFile(logo)} style={{...put(0, 480), opacity: 1, width: 240, height: 240, borderRadius: 54, boxShadow: '0 24px 70px rgba(0,0,0,.25)'}} />
      <div data-box="" style={{...put(0.1, 710), font: `800 ${Math.min(140, Math.round(1500 / name.length))}px/1 ${SANS}`, letterSpacing: -5}}>{name}</div>
      <div data-box="" style={{...put(0.2, 836), font: `500 46px/1.2 ${SANS}`, opacity: 0.75 * lin(t, 0.2, 0.25)}}>{line}</div>
      <div data-box="" style={{...put(0.35, 1010), font: `700 56px/1 ${SANS}`, background: b.ink, color: b.ground, padding: '40px 64px', borderRadius: 30, scale: press.toFixed(3)}}>{cta}</div>
      <div data-box="" style={{...put(0.45, 1160), font: `500 44px/1 ${SANS}`, opacity: 0.75 * lin(t, 0.45, 0.25)}}>{url}</div>
      {note && <div data-box="" style={{...put(0.55, 1250), font: `500 40px/1 ${SANS}`, opacity: 0.6 * lin(t, 0.55, 0.25)}}>{note}</div>}
    </div>
  );
};

/** The same look for a landscape walkthrough of a minute or more: `look: tourLook(BRAND)`, every scene a `Step`, the last one a `TourEnd`, and every scene in the `titled` list of `app`. */
export const tourLook = (b: Brand): Look => ({...appLook(b), w: 1920, h: 1080, safe: [80, 60, 1840, 1020], minText: 34});
/** What the voice is at, in a few large words on the left; each one takes the place of the one before it. */
export type Say = {at: number; big: string; em?: string; small?: string};
/** One step of a walkthrough: large words on the left, the app's window on the right, or a drawing of your own (`children`, x 720 to 1830). Film the pages 560 CSS px wide for it. */
export const Step: React.FC<{t: number; says: Say[]; views?: View[]; marks?: Mark[]; taps?: Tap[]; children?: React.ReactNode}> = ({t, says, views, children, ...screen}) => {
  const b = useContext(BrandContext);
  const k = Math.max(0, says.filter((s) => t >= s.at).length - 1);
  return (
    <>
      {[k - 1, k].filter((i) => i >= 0).map((i) => {
        const s = says[i];
        const gone = i < k ? ramp(t, says[k].at, 0.25) : 0;
        if (gone >= 1) return null;
        const p = s.at === 0 ? 1 : ramp(t, s.at + (i ? 0.15 : 0), 0.45);
        return (
          <div key={i} data-box="" style={{position: 'absolute', left: 100, top: 540, width: 570, fontSize: 40, color: b.ink, opacity: p * (1 - gone), transform: `translateY(calc(-50% + ${((1 - p) * 40 - gone * 40).toFixed(1)}px))`}}>
            <div style={{font: `800 84px/1.06 ${SANS}`, letterSpacing: -3}}>{s.big}{s.em && <span style={{color: b.hot}}> {s.em}</span>}</div>
            {s.small && <div style={{font: `500 40px/1.35 ${SANS}`, opacity: 0.72, marginTop: 30}}>{s.small}</div>}
          </div>
        );
      })}
      {views ? <Screen t={t} left={720} ww={1110} top={80} h={920} views={views} {...screen} /> : children}
    </>
  );
};

/** The last scene of a walkthrough: as `End`, and the address comes in at second `urlAt`, when the voice gets to it. */
export const TourEnd: React.FC<{t: number; logo: string; name: string; line: string; cta: string; url: string; note: string; urlAt: number}> = ({t, logo, name, line, cta, url, note, urlAt}) => {
  const b = useContext(BrandContext);
  const put = (at: number, y: number, o = 1): React.CSSProperties => ({position: 'absolute', left: 960, top: y, whiteSpace: 'nowrap', opacity: o * lin(t, at, 0.25), transform: `translate(-50%, -50%) translateY(${((1 - ramp(t, at, 0.45)) * 30).toFixed(1)}px)`});
  const press = 1 + 0.03 * Math.max(0, Math.sin((t - 1.2) * 4)) * lin(t, 1.2, 0.3);
  return (
    <div style={{color: b.ink}}>
      <img src={staticFile(logo)} style={{...put(0, 240), opacity: 1, width: 190, height: 190, borderRadius: 42, boxShadow: '0 24px 70px rgba(0,0,0,.25)'}} />
      <div data-box="" style={{...put(0.1, 430), font: `800 130px/1 ${SANS}`, letterSpacing: -5}}>{name}</div>
      <div data-box="" style={{...put(0.2, 540, 0.75), font: `500 46px/1.2 ${SANS}`}}>{line}</div>
      <div data-box="" style={{...put(0.5, 690), font: `700 54px/1 ${SANS}`, background: b.ink, color: b.ground, padding: '36px 60px', borderRadius: 28, scale: press.toFixed(3)}}>{cta}</div>
      <div data-box="" style={{...put(0.7, 800, 0.6), font: `500 36px/1 ${SANS}`}}>{note}</div>
      <div data-box="" style={{...put(urlAt, 900), font: `700 46px/1 ${SANS}`, color: b.hot}}>{url}</div>
    </div>
  );
};
