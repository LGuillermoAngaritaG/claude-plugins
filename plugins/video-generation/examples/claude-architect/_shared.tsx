// The parts every video of the Claude Architect series shares: architecture diagrams in the dark math look.
// Boxes (Node) with a line icon, wires (Wire) that draw themselves and carry dots, labelled packets (Packet) that ride
// a wire, dashed zones (Zone) for where a part lives, a red cross (Cross) for the trap, a token bar (Bar), and the
// question heading (QHead) and takeaway line (Rule) of the exam format. Everything is a pure function of t.
// Draw Node, Wire, Packet, Zone, Cross and Bar inside the kit's <Svg>; QHead and Rule outside it.
import React from 'react';
import {C, Txt, lerp, ramp} from '../../kit';

export type P = [number, number];
export const clamp = (v: number) => Math.min(1, Math.max(0, v));
const SERIF = 'KaTeX_Main';
const MONO = 'KaTeX_Typewriter';
const CARD = '#161b22';

/** A number counting from `from` to `to` between `at` and `at + d`, eased. */
export const count = (t: number, at: number, d: number, to: number, from = 0) => Math.round(lerp(from, to, ramp(t, at, d)));

// ---- icons: 24 x 24 line drawings, drawn inside the SVG ----

const ICON: Record<string, React.ReactNode> = {
  user: <><circle cx="12" cy="8" r="4" /><path d="M4 21v-1a6 6 0 0 1 6-6h4a6 6 0 0 1 6 6v1" /></>,
  users: <><circle cx="9" cy="8" r="3.5" /><path d="M2.5 20v-1a5 5 0 0 1 5-5h3a5 5 0 0 1 5 5v1" /><circle cx="17" cy="7" r="2.8" /><path d="M17.5 13a4.5 4.5 0 0 1 4 4.5v1" /></>,
  model: <><rect x="6" y="6" width="12" height="12" rx="1.5" /><rect x="9.5" y="9.5" width="5" height="5" /><path d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4" /></>,
  router: <><circle cx="12" cy="12" r="3" /><path d="M2 12h7M15 12l7-7M15 12h7M15 12l7 7" /><path d="M19 3h3v3M19 21h3v-3" /></>,
  server: <><rect x="3" y="3" width="18" height="7" rx="1.5" /><rect x="3" y="14" width="18" height="7" rx="1.5" /><path d="M7 6.5h.01M7 17.5h.01M11 6.5h6M11 17.5h6" /></>,
  db: <><ellipse cx="12" cy="5" rx="8" ry="3" /><path d="M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3" /></>,
  queue: <><rect x="2" y="7" width="5" height="10" rx="1" /><rect x="9.5" y="7" width="5" height="10" rx="1" /><rect x="17" y="7" width="5" height="10" rx="1" /></>,
  doc: <><path d="M6 2h8l5 5v15H6z" /><path d="M14 2v5h5M9 12h7M9 16h7" /></>,
  chat: <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />,
  code: <path d="m8 7-5 5 5 5M16 7l5 5-5 5M14 4l-4 16" />,
  tag: <><path d="M3 3h8l10 10-8 8L3 11z" /><circle cx="7.5" cy="7.5" r="1.5" /></>,
  shield: <><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" /><path d="m9 12 2 2 4-4" /></>,
  lock: <><rect x="4" y="11" width="16" height="10" rx="2" /><path d="M8 11V7a4 4 0 0 1 8 0v4" /></>,
  key: <><circle cx="7.5" cy="15.5" r="4.5" /><path d="M10.7 12.3 20 3M15.5 7.5l3 3M18 5l2 2" /></>,
  clock: <><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></>,
  coin: <><circle cx="12" cy="12" r="9" /><path d="M14.5 9a2.5 2 0 0 0-2.5-1.5c-1.7 0-2.5.8-2.5 2s1 1.7 2.5 2 2.5.8 2.5 2-1 2-2.5 2a2.5 2 0 0 1-2.5-1.5M12 6v1.5M12 16.5V18" /></>,
  bolt: <path d="M13 2 4 14h7l-1 8 9-12h-7z" />,
  gauge: <><path d="M3 16a9 9 0 0 1 18 0" /><path d="m12 16 4-5" /><circle cx="12" cy="16" r="1.2" /></>,
  globe: <><circle cx="12" cy="12" r="9" /><path d="M3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18" /></>,
  gear: <><circle cx="12" cy="12" r="3" /><path d="M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9 7 7M17 17l2.1 2.1M4.9 19.1 7 17M17 7l2.1-2.1" /></>,
  eye: <><path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z" /><circle cx="12" cy="12" r="3" /></>,
  flask: <path d="M9 3h6M10 3v6L4.3 18.5A2 2 0 0 0 6 21.5h12a2 2 0 0 0 1.7-3L14 9V3M7 15h10" />,
  check: <path d="m5 12.5 4.5 4.5L19 7.5" />,
  x: <path d="M6 6l12 12M18 6 6 18" />,
  warning: <><path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z" /><path d="M12 9v4M12 17h.01" /></>,
  terminal: <><rect x="2.5" y="4" width="19" height="16" rx="2" /><path d="m7 10 3 2.5L7 15M12 15h5" /></>,
  cloud: <path d="M7 18a5 5 0 0 1-.5-10A6 6 0 0 1 18 9a4.5 4.5 0 0 1-.5 9z" />,
  scale: <><path d="M12 3v18M5 21h14M4 7h16" /><path d="M4 7 1.5 13a3 3 0 0 0 5 0zM20 7l-2.5 6a3 3 0 0 0 5 0z" /></>,
  search: <><circle cx="10.5" cy="10.5" r="6.5" /><path d="m15.5 15.5 6 6" /></>,
};

/** An icon centred on x, y, `size` px wide. */
export const Ico: React.FC<{name: string; x: number; y: number; size: number; color: string; o?: number; w?: number}> = ({name, x, y, size, color, o = 1, w = 1.8}) => (
  <g transform={`translate(${x - size / 2} ${y - size / 2}) scale(${size / 24})`} fill="none" stroke={color} strokeWidth={w} strokeLinecap="round" strokeLinejoin="round" opacity={o}>
    {ICON[name]}
  </g>
);

// ---- boxes ----

/** The width a Node takes for its label and sub line (never less than `w`). */
export const nodeW = (label: string, sub?: string, w = 0) => Math.max(w, Math.ceil(120 + Math.max(label.length * 17, (sub?.length ?? 0) * 15.5)));

/**
 * A box: a dark card with an icon and a label (and a small mono line under it), centred on x, y. It draws itself in
 * from `at` (border, then icon, then words). `hot` [from, to] lights it; from `bad` it turns red; from `out` it fades.
 * `o` dims it (a part that is not the point right now).
 */
export const Node: React.FC<{t: number; x: number; y: number; at: number; icon: string; label: string; sub?: string; color?: string; w?: number; hot?: [number, number]; bad?: number; out?: number; o?: number}> = ({t, x, y, at, icon, label, sub, color = C.blue, w = 0, hot, bad = 1e9, out = 1e9, o = 1}) => {
  const p = ramp(t, at, 0.6);
  if (p <= 0) return null;
  const W = nodeW(label, sub, w);
  const h = sub ? 124 : 96;
  const gone = ramp(t, out, 0.5);
  if (gone >= 1) return null;
  const c = t >= bad ? C.red : color;
  const lit = hot ? Math.min(ramp(t, hot[0], 0.4), 1 - ramp(t, hot[1], 0.4)) : 0;
  const s = 0.92 + 0.08 * p;
  const x0 = x - W / 2;
  return (
    <g opacity={o * (1 - gone)} transform={`translate(${x} ${y}) scale(${s.toFixed(3)}) translate(${-x} ${-y})`}>
      {lit > 0 && <rect x={x0 - 8} y={y - h / 2 - 8} width={W + 16} height={h + 16} rx={24} fill="none" stroke={c} strokeWidth={3} opacity={0.45 * lit} />}
      <rect x={x0} y={y - h / 2} width={W} height={h} rx={18} fill={CARD} fillOpacity={0.95 * p} stroke={c} strokeWidth={3 + 1.5 * lit} pathLength={1} strokeDasharray={`${p} 1`} />
      <rect x={x0 + 18} y={y - 30} width={60} height={60} rx={12} fill={c} opacity={0.14 * ramp(t, at + 0.15, 0.5)} />
      <Ico name={icon} x={x0 + 48} y={y} size={42} color={c} o={ramp(t, at + 0.15, 0.5)} />
      <text x={x0 + 98} y={sub ? y - 12 : y + 12} fontFamily={SERIF} fontSize={36} fill={C.white} opacity={ramp(t, at + 0.25, 0.5)}>
        {label}
      </text>
      {sub && (
        <text x={x0 + 98} y={y + 32} fontFamily={MONO} fontSize={28} fill={t >= bad ? C.red : C.grey} opacity={ramp(t, at + 0.3, 0.5)}>
          {sub}
        </text>
      )}
    </g>
  );
};

/** A dashed box around the parts that live in one place (a service, a network, a team), its name in its top-left corner. */
export const Zone: React.FC<{t: number; x: number; y: number; w: number; h: number; at: number; label: string; color?: string; out?: number}> = ({t, x, y, w, h, at, label, color = C.grey, out = 1e9}) => {
  const p = ramp(t, at, 0.8);
  if (p <= 0) return null;
  const o = 1 - ramp(t, out, 0.5);
  const lw = label.length * 14.7 + 24;
  return (
    <g opacity={o}>
      <rect x={x} y={y} width={w} height={h} rx={26} fill={color} fillOpacity={0.04 * p} stroke="none" />
      {/* the outline leaves a gap for the label, so no line runs through it */}
      <path d={`M${x + 30 + lw},${y}H${x + w - 26}A26,26 0 0 1 ${x + w},${y + 26}V${y + h - 26}A26,26 0 0 1 ${x + w - 26},${y + h}H${x + 26}A26,26 0 0 1 ${x},${y + h - 26}V${y + 26}A26,26 0 0 1 ${x + 26},${y}H${x + 18}`} fill="none" stroke={color} strokeWidth={2.5} strokeDasharray="14 10" opacity={p * 0.8} />
      <text x={x + 36} y={y + 9} fontFamily={MONO} fontSize={28} fill={color} opacity={p}>
        {label}
      </text>
    </g>
  );
};

// ---- wires ----

const lens = (pts: P[]) => pts.slice(1).map((q, i) => Math.hypot(q[0] - pts[i][0], q[1] - pts[i][1]));
/** The point `u` (0..1) of the way along the polyline. */
export const along = (pts: P[], u: number): P => {
  const L = lens(pts);
  let d = clamp(u) * L.reduce((a, v) => a + v, 0);
  for (let i = 0; i < L.length; i++) {
    if (d <= L[i] || i === L.length - 1) {
      const k = L[i] ? Math.min(1, d / L[i]) : 0;
      return [lerp(pts[i][0], pts[i + 1][0], k), lerp(pts[i][1], pts[i + 1][1], k)];
    }
    d -= L[i];
  }
  return pts[pts.length - 1];
};
const dOf = (pts: P[]) => pts.map((q, i) => `${i ? 'L' : 'M'}${q[0].toFixed(1)},${q[1].toFixed(1)}`).join('');

/**
 * A wire through `pts`, drawn in from `at`, with an arrow head at its end. `flow` > 0 sends that many dots a second along
 * it from `flowAt` until `flowTo` (ambient: the dead-stretch check ignores them). `label` sits at `labelU` of the way,
 * `labelDy` above. From `cut` the wire greys out and a red cross sits at `cutU`. `dash` draws it dashed (optional path).
 */
export const Wire: React.FC<{t: number; pts: P[]; at: number; color?: string; w?: number; flow?: number; flowAt?: number; flowTo?: number; label?: string; labelAt?: number; labelU?: number; labelDy?: number; cut?: number; cutU?: number; out?: number; dash?: boolean; head?: boolean}> = ({t, pts, at, color = C.grey, w = 4, flow = 0, flowAt, flowTo = 1e9, label, labelAt, labelU = 0.5, labelDy = -30, cut = 1e9, cutU = 0.5, out = 1e9, dash, head = true}) => {
  const p = ramp(t, at, 0.6);
  if (p <= 0) return null;
  const gone = ramp(t, out, 0.5);
  if (gone >= 1) return null;
  const cp = ramp(t, cut, 0.3);
  const col = cp > 0.5 ? C.dim : color;
  const L = lens(pts).reduce((a, v) => a + v, 0);
  const end = along(pts, 1);
  const prev = along(pts, 1 - 20 / L);
  const ang = (Math.atan2(end[1] - prev[1], end[0] - prev[0]) * 180) / Math.PI;
  const f0 = flowAt ?? at + 0.6;
  const dots: React.ReactNode[] = [];
  if (flow > 0 && t > f0 && cp < 0.5) {
    const speed = 360;
    const n = Math.ceil((L / speed) * flow) + 1;
    for (let i = 0; i < n; i++) {
      const born = f0 + (Math.floor((t - f0) * flow) - i) / flow;
      if (born < f0 || born > flowTo) continue;
      const u = ((t - born) * speed) / L;
      if (u < 0 || u > 1) continue;
      const [dx, dy] = along(pts, u);
      dots.push(<circle key={i} cx={dx} cy={dy} r={6.5} fill={color} />);
    }
  }
  const [lx, ly] = along(pts, labelU);
  const [cx, cy] = along(pts, cutU);
  const lo = label ? (labelAt === undefined ? p : ramp(t, labelAt, 0.5)) * (cp > 0.5 ? 0.6 : 1) : 0;
  const lw = (label?.length ?? 0) * 14.7 + 20;
  return (
    <g opacity={1 - gone}>
      <path d={dOf(pts)} fill="none" stroke={col} strokeWidth={w} strokeLinejoin="round" strokeLinecap="round" pathLength={1} strokeDasharray={dash ? '0.012 0.012' : `${p} 1`} opacity={dash ? 0.9 * p : 0.9} />
      {head && p > 0.96 && <path d="M-15 -9 L0 0 L-15 9" transform={`translate(${end[0]} ${end[1]}) rotate(${ang.toFixed(1)})`} fill="none" stroke={col} strokeWidth={w} strokeLinecap="round" strokeLinejoin="round" />}
      <g data-ambient="">{dots}</g>
      {cp > 0 && (
        <g transform={`translate(${cx} ${cy}) scale(${cp.toFixed(3)})`}>
          <circle r={22} fill={C.red} />
          <path d="M-8 -8 8 8M8 -8 -8 8" stroke={C.bg} strokeWidth={5} strokeLinecap="round" />
        </g>
      )}
      {label && lo > 0 && (
        <g opacity={lo}>
          <rect x={lx - lw / 2} y={ly + labelDy - 22} width={lw} height={40} rx={8} fill={C.bg} />
          <text x={lx} y={ly + labelDy + 8} textAnchor="middle" fontFamily={MONO} fontSize={28} fill={cp > 0.5 ? C.grey : color}>
            {label}
          </text>
        </g>
      )}
    </g>
  );
};

/**
 * A labelled packet riding along `pts` from `at` for `len` seconds. `stop` (0..1) halts it there and turns it red,
 * refused; `stay` keeps it at the end once it arrives (until `out`), else it is gone 0.3 s after arriving.
 */
export const Packet: React.FC<{t: number; pts: P[]; at: number; len?: number; text: string; color?: string; stop?: number; stay?: boolean; out?: number}> = ({t, pts, at, len = 1.2, text, color = C.blue, stop, stay, out = 1e9}) => {
  if (t < at) return null;
  const u0 = clamp((t - at) / len);
  const e = u0 * u0 * (3 - 2 * u0);
  const refused = stop !== undefined && e >= stop;
  const u = stop === undefined ? e : Math.min(e, stop);
  const fade = refused ? ramp(t, at + len + 0.2, 0.5) : stay ? ramp(t, out, 0.4) : ramp(t, at + len, 0.3);
  if (fade >= 1) return null;
  const [x, y] = along(pts, u);
  const c = refused ? C.red : color;
  const pw = text.length * 14.7 + 34;
  return (
    <g opacity={1 - fade} transform={`translate(${x} ${y + (refused ? 30 * fade : 0)})`}>
      <rect x={-pw / 2} y={-22} width={pw} height={44} rx={22} fill={C.bg} stroke={c} strokeWidth={3} />
      <text x={0} y={9} textAnchor="middle" fontFamily={MONO} fontSize={28} fill={c}>
        {text}
      </text>
    </g>
  );
};

// ---- the trap, bars ----

/** A red cross drawn over the box (x, y, w, h) from `at`: this answer is the trap. */
export const Cross: React.FC<{t: number; x: number; y: number; w: number; h: number; at: number; out?: number}> = ({t, x, y, w, h, at, out = 1e9}) => {
  const a = ramp(t, at, 0.35);
  const b = ramp(t, at + 0.25, 0.35);
  if (a <= 0) return null;
  const o = 1 - ramp(t, out, 0.4);
  return (
    <g opacity={o} stroke={C.red} strokeWidth={9} strokeLinecap="round">
      <path d={`M${x},${y}L${x + w},${y + h}`} pathLength={1} strokeDasharray={`${a} 1`} />
      {b > 0 && <path d={`M${x + w},${y}L${x},${y + h}`} pathLength={1} strokeDasharray={`${b} 1`} />}
    </g>
  );
};

/**
 * A horizontal bar of parts laid end to end, `max` filling `w`. Each part grows from its `at` over `d` seconds. A part
 * may run past the frame: that is an overflow. `frame` draws the outline of `w` (a window, a budget) in that colour.
 */
export const Bar: React.FC<{t: number; x: number; y: number; w: number; h: number; max: number; parts: {v: number; color: string; at: number; d?: number}[]; frame?: string; frameAt?: number}> = ({t, x, y, w, h, max, parts, frame, frameAt = 0}) => {
  let x0 = x;
  return (
    <g>
      {parts.map((s, i) => {
        const full = (s.v / max) * w;
        const len = full * ramp(t, s.at, s.d ?? 1);
        const r = <rect key={i} x={x0} y={y - h / 2} width={Math.max(0, len)} height={h} fill={s.color} opacity={0.85} />;
        x0 += len;
        return r;
      })}
      {frame && <rect x={x} y={y - h / 2 - 8} width={w} height={h + 16} rx={8} fill="none" stroke={frame} strokeWidth={4} opacity={ramp(t, frameAt, 0.6)} />}
    </g>
  );
};

// ---- the exam format ----

/** The heading of a question: its number in a gold badge, then the question in a few words. Outside the <Svg>. */
export const QHead: React.FC<{t: number; n: number; children: React.ReactNode}> = ({t, n, children}) => {
  const o = ramp(t, 0, 0.5);
  const bw = 34 + (String(n).length + 1) * 21;
  return (
    <>
      <div style={{position: 'absolute', left: 110, top: 63, width: bw, height: 64, borderRadius: 12, border: `3px solid ${C.gold}`, boxSizing: 'border-box', opacity: o}} />
      <Txt x={110 + bw / 2} y={95} size={40} color={C.gold} mono o={o}>
        Q{n}
      </Txt>
      <Txt x={110 + bw + 28} y={95} size={50} color={C.white} align="left" o={ramp(t, 0.15, 0.5)}>
        {children}
      </Txt>
    </>
  );
};

/**
 * The exam question in full, as its own scene: line 0 reads "Question <n>." and then the question word for word,
 * line 1 asks the viewer to pause and answer. The words light up as the voice reaches them (by characters, over
 * line 0, starting `from` seconds in, after "Question <n>."); in line 1 a ring fills until the scene ends.
 */
export const Ask: React.FC<{t: number; b: number[]; dur: number; n: number; text: string; from?: number; size?: number}> = ({t, b, dur, n, text, from = 1.2, size = 58}) => {
  const words = text.split(' ');
  const t0 = b[0] + from;
  const t1 = (b[1] ?? dur) - 0.4;
  const read = clamp((t - t0) / Math.max(0.5, t1 - t0)) * text.length;
  const o = ramp(t, 0, 0.5);
  const bw = 34 + (String(n).length + 1) * 21;
  const pause = b[1] === undefined ? 0 : ramp(t, b[1], 0.5);
  const fill = b[1] === undefined ? 0 : clamp((t - b[1]) / Math.max(0.5, dur - b[1] - 0.3));
  let acc = 0;
  return (
    <>
      <div style={{position: 'absolute', left: 110, top: 63, width: bw, height: 64, borderRadius: 12, border: `3px solid ${C.gold}`, boxSizing: 'border-box', opacity: o}} />
      <Txt x={110 + bw / 2} y={95} size={40} color={C.gold} mono o={o}>
        Q{n}
      </Txt>
      <Txt x={110 + bw + 28} y={95} size={40} color={C.grey} align="left" o={o}>
        Exam question
      </Txt>
      <div style={{position: 'absolute', left: 210, top: 170, width: 1500, height: 620, display: 'flex', alignItems: 'center', justifyContent: 'center', opacity: o}}>
        <div style={{fontFamily: 'KaTeX_Main', fontSize: size, lineHeight: 1.4, textAlign: 'center', transform: `translateY(${(1 - o) * 20}px)`}}>
          {words.map((w, i) => {
            const start = acc;
            acc += w.length + 1;
            return (
              <span key={i} style={{color: read > start + w.length / 2 ? C.white : C.grey}}>
                {w}
                {i < words.length - 1 ? ' ' : ''}
              </span>
            );
          })}
        </div>
      </div>
      <div style={{position: 'absolute', left: 0, top: 840, width: 1920, height: 70, display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 22, opacity: pause}}>
        <svg width={56} height={56} viewBox="0 0 56 56">
          <circle cx={28} cy={28} r={22} fill="none" stroke={C.dim} strokeWidth={6} />
          <circle cx={28} cy={28} r={22} fill="none" stroke={C.gold} strokeWidth={6} strokeLinecap="round" pathLength={1} strokeDasharray={`${fill} 1`} transform="rotate(-90 28 28)" />
        </svg>
        <span style={{fontFamily: 'KaTeX_Main', fontSize: 42, color: C.gold}}>Pause, and answer it in your head</span>
      </div>
    </>
  );
};

/** The takeaway of a question, at the bottom: a gold bar and a short line (8 words or fewer) sliding in. */
export const Rule: React.FC<{t: number; at: number; children: React.ReactNode}> = ({t, at, children}) => {
  const p = ramp(t, at, 0.6);
  const dx = (1 - p) * -40;
  return (
    <>
      <div style={{position: 'absolute', left: 130 + dx, top: 960, width: 10, height: 60, borderRadius: 5, background: C.gold, opacity: p}} />
      <Txt x={164 + dx} y={990} size={46} align="left" o={p}>
        {children}
      </Txt>
    </>
  );
};

// ---- the title picture: requests flowing from an app through a gateway to a model ----

/** A small moving system for a title card, on the right half (x 1230 to 1810). Three boxes and packets between them. */
export const TitleNet: React.FC<{t: number; labels?: [string, string, string]; icons?: [string, string, string]; packets?: string[]}> = ({t, labels = ['App', 'Gateway', 'Claude'], icons = ['user', 'router', 'model'], packets = ['request', 'tokens', 'answer']}) => {
  const A: P = [1520, 300];
  const B: P = [1520, 560];
  const D: P = [1520, 820];
  const down1: P[] = [[A[0], A[1] + 52], [B[0], B[1] - 52]];
  const down2: P[] = [[B[0], B[1] + 52], [D[0], D[1] - 52]];
  return (
    <>
      <Node t={t} x={A[0]} y={A[1]} at={0.2} icon={icons[0]} label={labels[0]} color={C.blue} w={300} />
      <Wire t={t} pts={down1} at={0.6} color={C.blue} flow={1.2} />
      <Node t={t} x={B[0]} y={B[1]} at={0.9} icon={icons[1]} label={labels[1]} color={C.grey} w={300} />
      <Wire t={t} pts={down2} at={1.3} color={C.teal} flow={1.2} />
      <Node t={t} x={D[0]} y={D[1]} at={1.6} icon={icons[2]} label={labels[2]} color={C.teal} w={300} />
      {packets.map((s, i) => (
        <Packet key={s} t={t} pts={i % 2 ? down2 : down1} at={2 + i * 1.4} len={1.1} text={s} color={i % 2 ? C.teal : C.blue} />
      ))}
    </>
  );
};
