import React from 'react';
import {C, Svg, Txt, ramp} from '../kit';

/** A small set of math drawings. Every time is in the scene clock, even across cuts.
 * The space above and below belongs to the series heading, traps and closing rule. */
type Beat = {at: number; text: string};
type Point = [number, number];
type Block = {
  at: number; label: string; icon?: string; sub?: string; color: string; hot?: number[];
  data?: string[][]; states?: Beat[]; meterTo?: number;
};
type Icon = React.FC<{name: string; x: number; y: number; size: number; color: string}>;
const paper = '#161b22';

const ordered = (times: number[]) => {
  if (times.some((x, i) => !Number.isFinite(x) || (i > 0 && x <= times[i - 1]))) {
    throw new Error('The narration changed the order of the planned reveals. Recheck the cues.');
  }
};

/** The spoken reason, unit, operation or consequence, one at a time. */
export const Notes: React.FC<{t: number; beats: Beat[]; until?: number}> = ({t, beats, until}) => {
  ordered(beats.map((b) => b.at));
  const entry = beats.filter((b) => b.at <= t).at(-1);
  if (!entry || (until !== undefined && t >= until)) return null;
  const p = ramp(t, entry.at, 0.35);
  const fade = until === undefined ? 1 : 1 - ramp(t, until - 0.2, 0.2);
  return <Txt x={960} y={752 + 14 * (1 - p)} size={41} color={C.gold} o={p * fade}>{entry.text}</Txt>;
};

const cells = (data: string[][]) => data[0].map((_, j) => Math.max(...data.map((row) => row[j].length)) * 17 + 28);
const height = (b: Block) => b.data ? 238 : b.meterTo !== undefined ? 186 : 150;
const box = (b: Block) => Math.max(260, (b.icon ? 132 : 64) + Math.max(
  b.label.length * 19, (b.sub?.length ?? 0) * 16, ...(b.states ?? []).map((s) => s.text.length * 16)),
  b.data ? 20 + cells(b.data).reduce((n, w) => n + w, 0) : 0);

/** Show the join keys and concrete values, with headings above the records. */
const Records: React.FC<{data: string[][]; color: string; t: number; at: number}> = ({data, color, t, at}) => {
  if (t <= at) return null;
  const widths = cells(data);
  const left = -widths.reduce((n, w) => n + w, 0) / 2;
  return (
    <>
      <path d={`M${left} -46 H${-left}`} stroke={color} opacity={0.58} strokeWidth={2} />
      {data.map((row, i) => (
        <g key={i} opacity={ramp(t, at + 0.12 * i, 0.32)}>
          {row.map((value, j) => (
            <text key={j} fontFamily="KaTeX_Typewriter" fontSize={29} textAnchor="middle" fill={i === 0 ? color : C.white}
              x={left + widths.slice(0, j).reduce((n, w) => n + w, 0) + widths[j] / 2} y={-14 + i * 38}>{value}</text>
          ))}
        </g>
      ))}
    </>
  );
};

const Station: React.FC<{t: number; start: number; x: number; y: number; item: Block; icon?: Icon}> = ({t, start, x, y, item, icon: Ico}) => {
  const {at, label, icon, color, hot = [], data, states = [], meterTo} = item;
  ordered([at, ...states.map((s) => s.at)]);
  const state = states.filter((s) => s.at <= t).at(-1);
  const sub = state?.text ?? item.sub;
  const w = box(item);
  const h = height(item);
  const center = data ? -80 : meterTo ? -24 : 0;
  const before = ramp(t, Math.max(start, at - 0.22), 0.36);
  const on = ramp(t, at, 0.48);
  const glow = Math.max(...[state?.at ?? at, ...hot].map((a) => ramp(t, a, 0.36) * (1 - ramp(t, a + 1.1, 0.6))));
  const offset = icon ? 38 : 0;
  if (!before) return null;
  return (
    <g transform={'translate(' + x + ' ' + y + ')'}>
      <rect x={-w / 2} y={-h / 2} width={w} height={h} rx={20} fill={paper} stroke={color} strokeWidth={3}
        opacity={before * (0.46 + 0.54 * on)} pathLength={1} strokeDasharray={before + ' 1'} />
      {icon && Ico && <g opacity={before * (0.42 + 0.58 * on)}>
        <Ico name={icon} x={-w / 2 + 54} y={center} size={52} color={color} />
      </g>}
      {glow > 0 && <rect x={-w / 2 - 9} y={-h / 2 - 9} width={w + 18} height={h + 18} rx={28} fill="none" stroke={color} strokeWidth={5} opacity={0.7 * glow} />}
      <g opacity={on} transform={'translate(0 ' + (center + 12 * (1 - on)) + ')'}>
        <text x={offset} y={sub ? -5 : 13} textAnchor="middle" fontFamily="KaTeX_Main" fontSize={38} fill={C.white}>{label}</text>
        {sub && <text x={offset} y={39} textAnchor="middle" fontFamily="KaTeX_Typewriter" fontSize={30} fill={color}
          opacity={state ? ramp(t, state.at, 0.3) : 1}>{sub}</text>}
      </g>
      {data && <Records data={data} color={color} t={t} at={at} />}
      {meterTo !== undefined && <g opacity={on}>
        <rect x={-w / 2 + 22} y={36} width={w - 44} height={33} fill={C.dim} rx={6} />
        <rect x={-w / 2 + 22} y={36} width={(w - 44) * ramp(t, at, meterTo - at)} height={33} fill={color} rx={6} />
      </g>}
    </g>
  );
};

/** Dots follow only the active route. Shared steps before a fork remain active. */
const Link: React.FC<{t: number; from: Point; to: Point; at: number; color: string; active: boolean}> = ({t, from: [x, y], to: [u, v], at, color, active}) => {
  const mid = (x + u) / 2;
  const d = 'M' + x + ' ' + y + ' C' + mid + ' ' + y + ' ' + mid + ' ' + v + ' ' + u + ' ' + v;
  const p = ramp(t, at, 0.55);
  return (
    <g opacity={p}>
      <path d={d} stroke={active ? color : C.dim} strokeWidth={active ? 5 : 3} fill="none" pathLength={1} strokeDasharray={p + ' 1'} />
      <path d={'M' + (u - 18) + ' ' + (v - 11) + 'l18 11-18 11'} fill="none" stroke={active ? color : C.dim} strokeWidth={4} />
      {active && <path d={d} stroke={color} fill="none" strokeWidth={15} strokeLinecap="round" pathLength={1}
        strokeDasharray="0.048 0.952" strokeDashoffset={-((t - at) % 1.3) / 1.3} />}
    </g>
  );
};

type FlowProps = {
  t: number; start: number; columns: Block[][]; routes?: {at: number; row: 0 | 1 | 'both'}[]; icon?: Icon;
  feed?: number; feedLabel?: Beat; lanes?: [string, string]; illustration?: string;
};
export const Flow: React.FC<FlowProps> = ({t, start, columns, routes = [], icon, feed, feedLabel, lanes, illustration}) => {
  ordered(routes.map((r) => r.at));
  const live = routes.filter((r) => r.at <= t).at(-1)?.row;
  const widths = columns.map((col) => Math.max(...col.map(box)));
  const gap = (1680 - widths.reduce((sum, w) => sum + w, 0)) / (columns.length - 1);
  if (gap < 92) throw new Error('The flow needs shorter labels or another shot.');
  const grid = columns.map((col, i) => col.map((item, row) => ({
    item, x: 120 + widths.slice(0, i).reduce((n, w) => n + w + gap, 0) + widths[i] / 2,
    y: col.length === 1 ? 431 : row === 0 ? (lanes ? 313 : 285) : 577,
  })));
  // A vertical input (e.g. a lookup table) feeds the shared operation in this
  // column. It never accepts a request or sends a result on either route.
  const paths = grid.map((col, i) => i === feed ? [col[1]] : col);
  const source = feed === undefined ? null : grid[feed];
  return (
    <Svg>
      {lanes?.map((label, i) => {
        const left = grid[grid.length - 2][i];
        const x = left.x - widths[widths.length - 2] / 2 - 20;
        const h = Math.max(height(left.item), height(grid[grid.length - 1][i].item));
        const {color, at} = left.item;
        return (
          <g key={i} opacity={ramp(t, at)}>
            <rect x={x} width={1820 - x} y={left.y - h / 2 - 28} height={h + 56} rx={36} stroke={color}
              strokeWidth={live === i ? 4 : 2} fill={color} fillOpacity={live === i ? 0.08 : 0.02} strokeDasharray="12 12" />
            <text x={x + 30} y={left.y - h / 2 - 42} fill={color} fontSize={32} fontFamily="KaTeX_Main">{label}</text>
          </g>
        );
      })}
      {source && <g opacity={ramp(t, Math.max(source[0].item.at, source[1].item.at), 0.45)}
        transform={'translate(' + source[0].x + ' ' + (source[1].y - height(source[1].item) / 2 - 15) + ')'}>
        <path d={'M0 ' + (height(source[0].item) / 2 + height(source[1].item) / 2 - 262) + ' V0 M-11 -18 L0 0 L11 -18'}
          stroke={source[0].item.color} strokeWidth={5} fill="none" />
        {feedLabel && <text x={22} y={-23} fontSize={32} fontFamily="KaTeX_Main" opacity={ramp(t, feedLabel.at, 0.35)}
          fill={source[0].item.color}>{feedLabel.text}</text>}
      </g>}
      {live !== undefined && live !== 'both' && !lanes && paths.map((col, i) => {
        if (col.length !== 2) return null;
        const {item, x, y} = col[live];
        const width = box(item);
        return <g key={i} opacity={ramp(t, item.at)}>
          <rect x={x - width / 2 - 15} y={y - height(item) / 2 - 15} width={width + 30} height={height(item) + 30} stroke={item.color}
            strokeWidth={3} rx={31} fill={item.color} fillOpacity={0.14} strokeDasharray="16 10" />
        </g>;
      })}
      {paths.slice(1).map((col, i) => paths[i].map((a, j) => col.map((b, k) => {
        if (paths[i].length === 2 && col.length === 2 && j !== k) return null;
        const branch = col.length === 2 ? k : paths[i].length === 2 ? j : undefined;
        return <Link key={k} t={t} from={[a.x + box(a.item) / 2 + 14, a.y]} to={[b.x - box(b.item) / 2 - 16, b.y]}
          color={col.length === 1 ? a.item.color : b.item.color} at={Math.max(a.item.at, b.item.at)}
          active={branch === undefined || routes.length === 0 || live === 'both' || live === branch} />;
      })))}
      {grid.map((col) => col.map(({item, x, y}, i) => <Station key={i} t={t} start={start} x={x} y={y} item={item} icon={icon} />))}
      {illustration && <text x={1800} y={104} textAnchor="end" fontSize={30} fontFamily="KaTeX_Main" fill={C.grey}>{illustration}</text>}
    </Svg>
  );
};

type Quantity = {label: string; value: number; at: number; labelAt?: number; color: string; count?: number; show?: string};
/** A shared zero and linear scale. Each group is a total, optionally split into equal units. */
export const Quantities: React.FC<{t: number; start: number; rows: Quantity[]; illustration?: string; divide?: {at: number; label: string}}> = ({t, start, rows, illustration, divide}) => {
  const max = Math.max(...rows.map((r) => r.value));
  // Keep the type size fixed. Reserve half an em per digit and just over one
  // per other character, then shorten every bar by the same scale factor.
  const labels = rows.map(({show, value}) => String(show ?? value));
  const room = Math.max(207, ...labels.map((s) => Array.from(s).reduce((w, c) => w + (/\d/.test(c) ? 19 : 39), 0)));
  const track = 1830 - room - 34 - 459;
  const width = (value: number) => track * value / max;
  const [a, b] = rows;
  if (divide && (a.value <= 0 || b.value <= 0 || divide.at < Math.max(a.at, b.at))) throw new Error('Reveal the ratio after both positive inputs.');
  const reveal = divide ? ramp(t, divide.at, 0.6) : 0;
  const ratio = divide ? a.value / b.value : 0;
  const places = Math.round(ratio * 1000) / 1000;
  const sign = Math.abs(places - ratio) > 1e-9 ? ' ≈ ' : ' = ';
  return (
    <>
      <Svg>
        {rows.map(({at, labelAt, label, value, color, show, count = 1}, i) => {
          const y = divide ? 273 + i * 158 : 431 + (i - (rows.length - 1) / 2) * (rows.length === 4 ? 125 : 162);
          if (labelAt !== undefined) ordered([start - 1 / 30, labelAt, at]);
          const name = ramp(t, labelAt ?? at, 0.5);
          const p = ramp(t, at, 0.85);
          const length = width(value);
          return (
            <g key={i}>
              <rect x={459} y={y - 34} width={track} height={68} rx={6} fill={paper} stroke={C.dim} strokeWidth={2} opacity={name} />
              <text x={426} y={y + 13} fontFamily="KaTeX_Main" fontSize={37} textAnchor="end" fill={C.white} opacity={name}>{label}</text>
              {p > 0 && Array.from({length: count}, (_, k) => {
                const cell = length / count;
                const gap = count === 1 ? 0 : Math.min(cell / 5, 6);
                const progress = count === 1 ? p : ramp(t, at + (k / count) * 0.48, 0.3);
                const inset = k < count - 1 ? gap : 0;
                return <rect key={k} x={459 + k * cell} y={y - 34} width={(cell - inset) * progress} height={68} fill={color} rx={Math.min(6, cell / 3)} />;
              })}
              <text x={1830 - room} y={y + 13} fontFamily="KaTeX_Main" fontSize={37} fill={color} opacity={p}>{show ?? value}</text>
            </g>
          );
        })}
        {divide && <line x1={459 + width(b.value)} y1={216} x2={459 + width(b.value)} y2={483} stroke={C.gold} strokeWidth={4} strokeDasharray="9 8" opacity={reveal} />}
      </Svg>
      {divide && <Txt x={960} y={589} size={62} color={C.gold} o={reveal}>{divide.label} = {a.value} / {b.value}{sign}{places}</Txt>}
      {illustration && <Txt x={1810} y={669} size={30} align="right" color={C.grey} o={ramp(t, start)}>{illustration}</Txt>}
    </>
  );
};

type Strike = React.FC<{t: number; x: number; y: number; w: number; h: number; at: number}>;
/** The series' own cross stays inside a box beside the rejected answer, leaving the reason legible. */
export const Traps: React.FC<{t: number; cross: Strike; choices: {label: string; at: number; reject: number; why: string}[]}> = ({t, cross: Cross, choices}) => (
  <Svg>
    {choices.map(({label, at, reject, why}, i) => {
      if (reject < at) throw new Error('Check the order of the trap and its rejection.');
      const x = 120 + 865 * i;
      const p = ramp(t, at, 0.4);
      const q = ramp(t, reject, 0.4);
      return (
        <g key={i}>
          <rect x={x} y={851} width={62} height={62} rx={12} fill={paper} stroke={q > 0.5 ? C.red : C.grey} strokeWidth={3} opacity={p} />
          <Cross t={t} x={x + 12} y={863} w={38} h={38} at={reject} />
          <text x={x + 90} y={865} fontFamily="KaTeX_Main" fontSize={36} fill={C.white} opacity={p}>{label}</text>
          <text x={x + 90} y={912} fontFamily="KaTeX_Main" fontSize={32} fill={C.red} opacity={q}>{why}</text>
        </g>
      );
    })}
  </Svg>
);

type Group = {label: string; at: number; part: number; whole?: number; reveal?: number; percent?: number; twice?: number};

/** Keep counters the same size across unequal groups. Doubling copies a row exactly. */
export const Sets: React.FC<{t: number; start: number; rows: Group[]; pick?: {i: number; at: number}}> = ({t, start, rows, pick}) => (
  <Svg>
    {rows.map(({label, at, part, whole, reveal = at, percent, twice}, i) => {
      const x = i === 0 ? 535 : 1385;
      const factor = twice !== undefined && t >= twice ? 2 : 1;
      const count = whole ?? part;
      const active = pick?.i === i ? ramp(t, pick.at, 0.55) : 0;
      const ready = ramp(t, at, 0.45);
      const rest = ramp(t, reveal, 0.58);
      const fraction = whole ? 100 * part / whole : 0;
      const show = Math.round(fraction * 10) / 10;
      const ratio = whole && t >= reveal ? part * factor + ' / ' + whole * factor : part + ' / ?';
      const copy = twice === undefined ? 0 : ramp(t, twice, 0.6);
      const twoRows = count > 5;
      return (
        <g key={i} transform={'translate(' + x + ' 0)'} opacity={ramp(t, start, 0.45)}>
          <rect x={-380} y={200} width={760} height={460} rx={50} fill={paper} stroke={active ? C.gold : C.dim} strokeWidth={3 + active * 5} />
          <text x={0} y={274} fontSize={48} fontFamily="KaTeX_Main" textAnchor="middle" fill={active ? C.gold : C.white}>
            {label}{factor === 2 && <tspan fill={C.blue}>{' × 2'}</tspan>}
          </text>
          {ready < 1 && <text x={0} y={462} textAnchor="middle" fill={C.blue} fontFamily="KaTeX_Main" fontSize={112} opacity={1 - ready}>?</text>}
          {Array.from({length: count * factor}, (_, k) => {
            const dup = k >= count;
            const j = k % count;
            const target = j < part;
            const birth = dup ? twice! : target ? at : reveal;
            const p = ramp(t, birth + (j % 5) * 0.07, 0.42);
            const n = twoRows && j >= 5 ? count - 5 : Math.min(5, count);
            const initial = part > 5 && j >= 5 ? part - 5 : Math.min(part, 5);
            const span = target ? initial + (n - initial) * rest : n;
            const xpos = (j % 5 - (span - 1) / 2) * 120;
            const separate = part > 5 || !target ? 1 : rest;
            const ypos = 428 + (twoRows ? (j < 5 ? -56 : 56) * separate : (dup ? 56 : -56) * copy);
            return (
              <g key={k} transform={'translate(' + xpos + ' ' + (ypos - 48 * (1 - p)) + ')'} opacity={p}>
                <circle cx={0} cy={0} r={44} fill={target ? C.blue : C.grey} fillOpacity={target ? 1 : 0.18} stroke={target ? C.blue : C.grey} strokeWidth={4} />
                {target && <path d="M-29 -9 Q-25 -24 -8 -28" stroke={C.white} strokeWidth={8} strokeLinecap="round" fill="none" />}
              </g>
            );
          })}
          <text x={0} y={616} fontSize={54} fontFamily="KaTeX_Main" textAnchor="middle" fill={C.white} opacity={ready}>
            {ratio}
            {percent !== undefined && <tspan fill={C.blue} opacity={rest * ramp(t, percent, 0.45)}>
              {Math.abs(fraction - show) < 1e-9 ? ' = ' : ' ≈ '}{show}%
            </tspan>}
          </text>
        </g>
      );
    })}
  </Svg>
);
