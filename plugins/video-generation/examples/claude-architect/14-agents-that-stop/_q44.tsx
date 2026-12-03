// Q44, the answer: your code runs the agent loop as a state machine with hard budgets (a44); then why, the traps and
// the rule (a44b).
import React from 'react';
import {SceneProps, VideoDef, said} from '../../../engine';
import {C, Draw, Svg, Txt, lerp, lin, line, ramp, span} from '../../../kit';
import {Cross, Ico, Node, P, Packet, QHead, Rule, Wire, Zone, along, clamp} from '../_shared';

const CARD = '#161b22';

/** Where a Packet (same timing and easing) is at time t, or null when it is not on screen. */
const ride = (t: number, pts: P[], at: number, len: number): P | null => {
  if (t < at || t > at + len + 0.3) return null;
  const u = clamp((t - at) / len);
  return along(pts, u * u * (3 - 2 * u));
};

/** The whole drawing stands faded from the first frame; each piece lights up (GHOST to 1) when the voice names it. */
const GHOST = 0.4;
const lit = (t: number, at: number) => GHOST + (1 - GHOST) * ramp(t, at, 0.5);

// ---- a44: the state machine (plan, code, review, done, escalate) inside your code, then agents, checks, budgets ----

const RY = 590;
const NX = [280, 800, 1320];
const NW = 256;
const AGENTS: [string, string][] = [['Planner', 'doc'], ['Coder', 'code'], ['Reviewer', 'eye']];
const DONE: P = [1735, RY];
const ESC: P = [1605, 800];
const fwdW: P[][] = [[[408, RY], [672, RY]], [[928, RY], [1192, RY]]];
const exitW: P[] = [[1448, RY], [1693, RY]];
const backW: P[] = [[1240, 638], [1240, 715], [860, 715], [860, 638]];
const escW: P[] = [[1400, 638], [1400, 800], [1565, 800]];
const taskW: P[][] = [
  [[740, 338], [740, 425], [280, 425], [280, 542]],
  [[800, 338], [800, 542]],
  [[860, 338], [860, 425], [1320, 425], [1320, 542]],
];
const taskP: P[][] = [
  [[740, 362], [740, 425], [280, 425], [280, 518]],
  [[800, 362], [800, 518]],
  [[860, 362], [860, 425], [1320, 425], [1320, 518]],
];
const planP: P[] = [[460, RY], [620, RY]];
const patchP: P[] = [[987, RY], [1133, RY]];
const backP: P[] = [[1240, 668], [1240, 715], [860, 715], [860, 668]];
const escP: P[] = [[1400, 664], [1400, 800], [1480, 800]];
const GX = [540, 1060];
const ROWY = [240, 290, 340];
const BX = [160, 600, 1040];
const BW = 380;
const BY = 905;
// the yellow "current step" ring: centre x, width, height for planner, coder, reviewer, done
const SLOT: [number, number, number][] = [[NX[0], NW + 26, 122], [NX[1], NW + 26, 122], [NX[2], NW + 26, 122], [DONE[0], 112, 112]];

const A44: React.FC<SceneProps> = ({t, b, words}) => {
  const code = said(words, 0, 'code');
  const state = said(words, 0, 'state');
  const fixed0 = said(words, 0, 'fixed');
  const steps = said(words, 0, 'steps');
  const rules = said(words, 0, 'rules');
  const moving = said(words, 0, 'moving');
  const between = said(words, 0, 'between');
  const agentAt = [said(words, 1, 'planner'), said(words, 1, 'coder'), said(words, 1, 'reviewer')];
  const sup = said(words, 1, 'supervisor');
  const hands = said(words, 1, 'hands');
  const each = said(words, 1, 'each');
  const message = said(words, 2, 'message');
  const fixed = said(words, 2, 'fixed');
  const format = said(words, 2, 'format');
  const checks = said(words, 2, 'checks');
  const rowAt = [said(words, 2, 'records'), said(words, 2, 'attempt'), said(words, 2, 'attempt') + 0.9];
  const rep = said(words, 2, 'repeated');
  const rev3 = said(words, 3, 'reviewer');
  const status = said(words, 3, 'status');
  const appr = said(words, 3, 'approved');
  const changes = said(words, 3, 'changes');
  const exact = said(words, 3, 'exact');
  const budgets = said(words, 4, 'budgets');
  const rounds = said(words, 4, 'rounds');
  const time = said(words, 4, 'time');
  const token = said(words, 4, 'token');
  const approves = said(words, 5, 'approves');
  const loop5 = said(words, 5, 'loop');
  const ends = said(words, 5, 'ends');
  const budget = said(words, 5, 'budget');
  const out = said(words, 5, 'out');
  const stops = said(words, 5, 'stops');
  const esc = said(words, 5, 'escalates');
  const person = said(words, 5, 'person');
  const takes = said(words, 5, 'takes');

  // the patches from the coder to the reviewer: three attempts in line 2, then the rounds of line 4 and 5
  const P4 = b[4];
  const P5 = rounds + 0.3;
  const P6 = b[5];
  const patches: [number, number][] = [[format, 1.0], [rowAt[0] - 1.2, 1.1], [rowAt[1] - 1.2, 1.1], [rowAt[2] - 1.2, 1.1], [P4, 1.0], [P5, 1.0], [P6, 0.8]];
  const backs = [changes, budgets + 0.5, P5 + 1.5];
  const firstCheck = rowAt[0] - 1.2 + 0.6;

  // the budgets: rounds count the patches, cost follows them, time runs on
  const rv = 3 + ramp(t, P4, 0.4) + ramp(t, P5, 0.4) + ramp(t, P6, 0.4) + 2 * ramp(t, budget, 0.5);
  const full = ramp(t, out, 0.3);
  const minutes = 4 + Math.max(0, t - time) / 2.5;
  const cost = rv * 0.3;
  const dim5 = 1 - 0.58 * ramp(t, budget, 0.5); // 0.42: just above the 0.4 the check reads as too dim

  // the current-step ring: plan, code, review in line 0; review, done in line 5
  const kf = t < b[5] ? ramp(t, moving, 0.5) + ramp(t, between + 0.4, 0.5) : 2 + ramp(t, ends, 0.6);
  const k0 = Math.min(2, Math.floor(kf));
  const f = kf - k0;
  const k1 = Math.min(3, k0 + 1);
  const mx = lerp(SLOT[k0][0], SLOT[k1][0], f);
  const mw = lerp(SLOT[k0][1], SLOT[k1][1], f);
  const mh = lerp(SLOT[k0][2], SLOT[k1][2], f);
  const mo = Math.max(span(t, rules + 0.5, b[1]), span(t, approves, budget));

  const pulse = span(t, approves, budget, 0.3);
  const apprOn = t >= appr;
  return (
    <>
      <QHead t={t} n={44}>A loop that cannot run forever</QHead>
      <Svg>
        <g opacity={lit(t, code)}>
          <Zone t={t} x={110} y={180} w={1700} h={805} at={0.2} label="your code" color={C.blue} />
        </g>

        {/* the message format and the record of attempts */}
        <rect x={150} y={280} width={470} height={112} rx={14} fill={CARD} stroke={C.blue} strokeWidth={2.5} opacity={lit(t, fixed)} />
        <rect x={1050} y={208} width={400} height={164} rx={14} fill={CARD} stroke={C.grey} strokeWidth={2.5} opacity={lit(t, rowAt[0])} />
        <rect x={1062} y={318} width={376} height={44} rx={10} fill={C.red} fillOpacity={0.1} stroke={C.red} strokeWidth={3} opacity={ramp(t, rep, 0.4)} />

        {/* the map: arrows (the rules), the end states */}
        {fwdW.map((pts, k) => (
          <g key={k} opacity={lit(t, rules + k * 0.15)}>
            <Wire t={t} pts={pts} at={0.2} color={C.blue} />
          </g>
        ))}
        <g opacity={lit(t, rules + 0.3) * dim5}>
          <Wire t={t} pts={exitW} at={0.2} color={C.green} />
        </g>
        <g opacity={lit(t, rules + 0.45)}>
          <Wire t={t} pts={escW} at={0.2} color={C.purple} />
        </g>
        <g opacity={lit(t, rules + 0.6)}>
          <Wire t={t} pts={backW} at={0.2} color={C.blue} cut={stops} />
        </g>
        <Draw d={line(exitW)} p={ramp(t, loop5, 0.6)} color={C.green} w={11} o={0.35 * dim5} />
        <Draw d={line(escW)} p={ramp(t, esc, 0.6)} color={C.purple} w={11} o={0.35} />
        <g opacity={lit(t, steps + 0.3) * dim5}>
          <circle cx={DONE[0]} cy={DONE[1]} r={42} fill={C.green} fillOpacity={0.3 * ramp(t, ends, 0.5)} stroke={C.green} strokeWidth={3} />
          <circle cx={DONE[0]} cy={DONE[1]} r={33} fill="none" stroke={C.green} strokeWidth={2} />
          <Ico name="check" x={DONE[0]} y={DONE[1]} size={34} color={C.green} w={2.6} />
        </g>
        <g opacity={lit(t, steps + 0.5) * (1 - ramp(t, person, 0.4))}>
          <circle cx={ESC[0]} cy={ESC[1]} r={40} fill={CARD} stroke={C.purple} strokeWidth={3} />
          <circle cx={ESC[0]} cy={ESC[1]} r={31} fill="none" stroke={C.purple} strokeWidth={2} />
          <Ico name="warning" x={ESC[0]} y={ESC[1]} size={32} color={C.purple} />
        </g>

        {/* the check points on the forward arrows */}
        {GX.map((x) => (
          <g key={x} opacity={lit(t, checks)}>
            <circle cx={x} cy={RY} r={17} fill={C.bg} stroke={C.green} strokeWidth={3} />
            <Ico name="check" x={x} y={RY} size={22} color={C.green} w={2.6} />
          </g>
        ))}

        {/* the steps, then the agents that work them, and the supervisor */}
        {NX.map((x, k) => (
          <Node key={`s${k}`} t={t} x={x} y={RY} at={0.2} o={lit(t, fixed0 + k * 0.3)} icon="gear" label={`Step ${k + 1}`} color={C.blue} w={NW} out={agentAt[k]} />
        ))}
        {NX.map((x, k) => (
          <Node key={`a${k}`} t={t} x={x} y={RY} at={agentAt[k]} icon={AGENTS[k][1]} label={AGENTS[k][0]} color={C.teal} w={NW} hot={k === 2 ? [rev3, b[4]] : undefined} />
        ))}
        {taskW.map((pts, k) => (
          <g key={k} opacity={lit(t, hands + k * 0.1)}>
            <Wire t={t} pts={pts} at={0.2} color={C.blue} />
          </g>
        ))}
        <Node t={t} x={800} y={290} at={0.2} o={lit(t, sup)} icon="router" label="Supervisor" color={C.teal} />
        {taskP.map((pts, k) => (
          <Packet key={k} t={t} pts={pts} at={each + k * 0.45} len={1.0} text="task" color={C.blue} />
        ))}

        {/* the yellow ring on the current step */}
        <rect x={mx - mw / 2} y={RY - mh / 2} width={mw} height={mh} rx={Math.min(28, mh / 2)} fill="none" stroke={C.yellow} strokeWidth={4} opacity={mo} />

        {/* messages: the plan, the patches (checked once the check points exist), the changes needed */}
        <Packet t={t} pts={planP} at={message} len={1.0} text="plan" color={C.teal} />
        {patches.map(([at, len]) => (
          <Packet key={at} t={t} pts={patchP} at={at} len={len} text="patch" color={C.teal} />
        ))}
        {patches.map(([at, len]) => {
          const p = at >= checks ? ride(t, patchP, at, len) : null;
          if (!p || p[0] < GX[1]) return null;
          return <Ico key={at} name="check" x={p[0]} y={RY - 44} size={30} color={C.green} w={2.8} o={1 - ramp(t, at + len, 0.3)} />;
        })}
        {backs.map((at) => (
          <Packet key={at} t={t} pts={backP} at={at} len={1.3} text="changes needed" color={C.red} />
        ))}
        <Packet t={t} pts={escP} at={esc} len={1.0} text="escalate" color={C.purple} stay />
        <Node t={t} x={1680} y={800} at={person} icon="user" label="Person" color={C.purple} />

        {/* the status the reviewer returns: an empty slot, then approved */}
        <rect x={1481} y={523} width={170} height={44} rx={22} fill={C.bg} stroke={apprOn ? C.green : C.grey} strokeWidth={3 + 3 * pulse} strokeDasharray={apprOn ? undefined : '8 6'} opacity={lit(t, status) * dim5} />
        <rect x={850} y={745} width={400} height={50} rx={12} fill={CARD} stroke={C.red} strokeWidth={2.5} opacity={span(t, exact, budgets)} />

        {/* the budgets */}
        {BX.map((x, k) => {
          const v = k === 0 ? rv / 8 : k === 1 ? minutes / 10 : cost / 5;
          const on = ramp(t, [rounds, time, token][k], 0.5);
          const c = k === 0 && full > 0.5 ? C.red : k === 2 ? C.gold : C.blue;
          return (
            <g key={x}>
              <rect x={x} y={BY - 12} width={BW * clamp(v)} height={24} fill={c} opacity={0.85 * on} />
              <rect x={x} y={BY - 20} width={BW} height={40} rx={8} fill="none" stroke={k === 0 && full > 0.5 ? C.red : C.grey} strokeWidth={3} opacity={lit(t, budgets + k * 0.2)} pathLength={1} strokeDasharray={`${ramp(t, 0.2 + k * 0.2, 0.7)} 1`} />
            </g>
          );
        })}
      </Svg>
      <Txt x={146} y={236} size={34} align="left" o={lit(t, state)}>
        a state machine
      </Txt>
      <Txt x={175} y={312} size={28} color={C.grey} align="left" o={lit(t, fixed)}>
        every message, one format
      </Txt>
      <Txt x={175} y={360} size={28} color={C.blue} align="left" mono o={lit(t, fixed + 0.2)}>
        from, to, kind, body
      </Txt>
      {ROWY.map((y, k) => (
        <Txt key={y} x={1075} y={y} size={30} align="left" color={k === 2 && t >= rep ? C.red : C.white} o={ramp(t, rowAt[k], 0.4)}>
          attempt {k + 1}: test 7 fails
        </Txt>
      ))}
      <Txt x={1470} y={340} size={30} color={C.red} align="left" o={ramp(t, rep, 0.4)}>
        same failure
      </Txt>
      <Txt x={1060} y={645} size={28} color={C.green} o={ramp(t, firstCheck, 0.4)}>
        checked
      </Txt>
      <Txt x={1566} y={545} size={28} color={apprOn ? C.green : C.grey} o={lit(t, status) * dim5}>
        {apprOn ? 'approved' : 'status'}
      </Txt>
      <Txt x={1050} y={770} size={28} mono o={span(t, exact, budgets)}>
        fix: handle empty input
      </Txt>
      <Txt x={1735} y={672} size={32} color={C.green} o={lit(t, ends) * dim5}>
        done
      </Txt>
      <Txt x={1050} y={765} size={32} color={C.red} o={ramp(t, stops, 0.4)}>
        stop
      </Txt>
      <Txt x={1680} y={885} size={32} color={C.purple} o={ramp(t, takes, 0.5)}>
        takes over
      </Txt>
      <Txt x={BX[0]} y={858} size={30} align="left" o={lit(t, rounds)}>
        rounds
      </Txt>
      <Txt x={BX[0] + BW} y={858} size={30} align="right" color={full > 0.5 ? C.red : C.blue} o={ramp(t, rounds, 0.5)}>
        {Math.round(rv)} / 8
      </Txt>
      <Txt x={BX[1]} y={858} size={30} align="left" o={lit(t, time)}>
        time
      </Txt>
      <Txt x={BX[1] + BW} y={858} size={30} align="right" color={C.blue} o={ramp(t, time, 0.5)}>
        {Math.floor(minutes)} / 10 min
      </Txt>
      <Txt x={BX[2]} y={858} size={30} align="left" o={lit(t, token)}>
        tokens and cost
      </Txt>
      <Txt x={BX[2] + BW} y={858} size={30} align="right" color={C.gold} o={ramp(t, token, 0.5)}>
        ${cost.toFixed(2)} / $5
      </Txt>
      <Txt x={BX[2] + BW} y={950} size={28} align="right" color={C.grey} o={lit(t, rounds)}>
        illustration
      </Txt>
    </>
  );
};

// ---- a44b: page 1, the agents talking freely (left) and the same three under your code (right); page 2, the traps ----

const CY = 570;
const R = 290;
const LX = 520;
const RX = 1400;
const pol = (cx: number, cy: number, r: number, a: number): P => [cx + r * Math.cos((a * Math.PI) / 180), cy + r * Math.sin((a * Math.PI) / 180)];
const arcP = (cx: number, cy: number, r: number, a0: number, a1: number): P[] => {
  const n = Math.ceil(Math.abs(a1 - a0) / 4);
  return Array.from({length: n + 1}, (_, i) => pol(cx, cy, r, a0 + ((a1 - a0) * i) / n));
};
const SEAT = [270, 30, 150]; // planner on top, coder right, reviewer left: the loop runs clockwise
const HOP: [number, number][] = [[315, 370], [55, 125], [170, 225]]; // planner to coder, coder to reviewer, reviewer to planner
const HOPTXT = ['plan', 'patch', 'review'];
const STATUS: [string, string][] = [['plan: ok', C.teal], ['patch: ok', C.teal], ['changes needed', C.red]];
const ARC: [number, number][] = [[298, 377], [44, 136], [163, 242]]; // the ring between the boxes
const WALL = 0.286; // where the halted patch stops on the bottom arc, just before the limit wall
// the small loop of trap 1
const MX = 500;
const MY = 615;
const MR = 180;
const MARC: [number, number][] = [[285, 375], [45, 135], [165, 255]];
const MHOP: [number, number][] = [[305, 358], [66, 114], [182, 235]];

const Ring: React.FC<{t: number; cx: number; at: number}> = ({t, cx, at}) => (
  <>
    {ARC.map(([a0, a1], k) => (
      <Wire key={k} t={t} pts={arcP(cx, CY, R, a0, a1)} at={at + k * 0.2} color={C.grey} w={3} />
    ))}
    {SEAT.map((a, k) => {
      const [x, y] = pol(cx, CY, R, a);
      return <Node key={k} t={t} x={x} y={y} at={at + 0.2 + k * 0.2} icon={AGENTS[k][1]} label={AGENTS[k][0]} color={C.teal} />;
    })}
  </>
);

const Panel: React.FC<{t: number; x: number; at: number; on: number; off: number; n: number; nAt: number}> = ({t, x, at, on, off, n, nAt}) => (
  <g>
    <rect x={x} y={190} width={760} height={700} rx={24} fill={C.white} fillOpacity={0.02 * ramp(t, at, 0.6)} stroke={C.grey} strokeWidth={2.5} opacity={0.6 + 0.4 * span(t, on, off)} pathLength={1} strokeDasharray={`${ramp(t, at, 1)} 1`} />
    <g transform={`translate(${x + 45} 235)`} opacity={ramp(t, nAt, 0.4)}>
      <circle r={24} fill={C.red} />
      <text y={10} textAnchor="middle" fontFamily="KaTeX_Main" fontSize={30} fill={C.bg}>
        {n}
      </text>
    </g>
  </g>
);

const A44b: React.FC<SceneProps> = ({t, b, words}) => {
  const left = said(words, 0, 'left');
  const talk = said(words, 0, 'talk');
  const circles = said(words, 0, 'circles');
  const same = said(words, 0, 'same');
  const clear = said(words, 1, 'clear');
  const code = said(words, 1, 'code');
  const see = said(words, 1, 'see');
  const limits = said(words, 1, 'limits');
  const stop = said(words, 1, 'stop');
  const whatever = said(words, 1, 'whatever');
  const first = said(words, 2, 'first');
  const prompt = said(words, 2, 'prompt');
  const agents2 = said(words, 2, 'agents');
  const stop2 = said(words, 2, 'stop');
  const done2 = said(words, 2, 'done');
  const nothing = said(words, 2, 'nothing');
  const second = said(words, 3, 'second');
  const framework = said(words, 3, 'framework');
  const lang = said(words, 3, 'lang');
  const state = said(words, 3, 'state');
  const ckpt = said(words, 3, 'checkpoints');
  const still = said(words, 3, 'still');
  const design = said(words, 3, 'design');
  const steps = said(words, 3, 'steps');
  const limits3 = said(words, 3, 'limits');
  const rule = said(words, 4, 'rule');

  const p1 = 1 - ramp(t, b[2], 0.4);
  const head = t < b[2] ? 'Why limits live in code' : 'The traps';
  const hd = clamp(Math.abs(t - b[2]) / 0.3);

  // left: the loop never stops; one hop every 0.6 s, the same failure from "same" on
  const L0 = talk + 0.3;
  const LI = 0.6;
  const lk = Math.floor((t - L0) / LI);
  const lround = Math.floor(Math.max(0, lk) / 3) + 1;

  // right: a hop every 0.75 s, the seventh (a patch) halts at the limit wall when the voice says "stop"
  const RI = 0.75;
  const RL = 0.65;
  const halt = stop - 0.35 * RL;
  const R0 = halt - 6 * RI;
  const rhop = (k: number) => (k + 1) % 3;
  let last = -1;
  for (let k = 0; k < 6; k++) if (t >= R0 + k * RI + RL) last = k;
  const rround = t >= R0 + 3 * RI ? 2 : 1;
  const stopped = ramp(t, stop, 0.3);

  // trap 1: a small loop that keeps counting
  const M0 = agents2 + 0.5;
  const MI = 0.7;
  const mk = Math.floor((t - M0) / MI);
  const mround = Math.floor(Math.max(0, mk) / 3) + 1;

  // page 2: both trap panels stand faded from the page turn; each piece lights up at its words
  const pg2 = ramp(t, b[2] + 0.3, 0.5);
  const g2 = (at: number) => pg2 * lit(t, at);

  const hl = (w: string, at: number) => <span style={{color: t >= at ? C.gold : C.white}}>{w}</span>;
  return (
    <>
      <QHead t={t} n={44}>
        <span style={{opacity: hd}}>{head}</span>
      </QHead>
      <Svg>
        {p1 > 0 && (
          <g opacity={p1}>
            {/* left: talking freely */}
            <Ring t={t} cx={LX} at={left} />
            {[lk - 1, lk].map((k) => {
              if (k < 0) return null;
              const at = L0 + k * LI;
              const h = k % 3;
              const bad = at >= same;
              return <Packet key={k} t={t} pts={arcP(LX, CY, R, HOP[h][0], HOP[h][1])} at={at} len={0.55} text={bad ? 'same failure' : HOPTXT[h]} color={bad ? C.red : C.teal} />;
            })}

            {/* right: the same three under your code */}
            <g opacity={lit(t, code)}>
              <Zone t={t} x={995} y={190} w={810} h={775} at={0.2} label="your code" color={C.blue} />
            </g>
            <g opacity={lit(t, b[1])}>
              <Ring t={t} cx={RX} at={0.2} />
            </g>
            {Array.from({length: 7}, (_, k) => {
              const h = rhop(k);
              return <Packet key={k} t={t} pts={arcP(RX, CY, R, HOP[h][0], HOP[h][1])} at={R0 + k * RI} len={RL} text={HOPTXT[h]} color={C.teal} stop={k === 6 ? WALL : undefined} />;
            })}
            <Packet t={t} pts={arcP(RX, CY, R, HOP[1][0], HOP[1][1])} at={whatever} len={RL} text="patch" color={C.teal} stop={WALL} />
            <rect x={RX - 130} y={502} width={260} height={46} rx={23} fill={C.bg} stroke={last < 0 ? C.grey : STATUS[rhop(last)][1]} strokeWidth={3} strokeDasharray={last < 0 ? '8 6' : undefined} opacity={lit(t, clear)} />
            <Ico name="eye" x={RX - 82} y={470} size={36} color={C.blue} o={lit(t, see)} />
            <path d={`M${RX},826V894`} stroke={stopped > 0.5 ? C.red : C.gold} strokeWidth={10} strokeLinecap="round" opacity={lit(t, limits)} />
          </g>
        )}

        {/* page 2: the traps */}
        <Panel t={t} x={120} at={b[2] + 0.2} on={first} off={b[3]} n={1} nAt={first} />
        <Panel t={t} x={1040} at={b[2] + 0.5} on={b[3]} off={b[4]} n={2} nAt={second} />

        {/* trap 1: a prompt asks them to stop; the loop keeps counting */}
        <rect x={160} y={275} width={680} height={100} rx={16} fill={CARD} stroke={C.blue} strokeWidth={3} opacity={g2(prompt)} />
        <Ico name="doc" x={200} y={325} size={40} color={C.blue} o={g2(prompt)} />
        {MARC.map(([a0, a1], k) => (
          <g key={k} opacity={lit(t, agents2 + k * 0.15)}>
            <Wire t={t} pts={arcP(MX, MY, MR, a0, a1)} at={b[2] + 0.3} color={C.grey} w={3} />
          </g>
        ))}
        {SEAT.map((a, k) => {
          const [x, y] = pol(MX, MY, MR, a);
          const o = g2(agents2 + k * 0.15);
          return (
            <g key={k} opacity={o}>
              <circle cx={x} cy={y} r={44} fill={CARD} stroke={C.teal} strokeWidth={3} />
              <Ico name="model" x={x} y={y} size={40} color={C.teal} />
            </g>
          );
        })}
        {[mk - 1, mk].map((k) => {
          if (k < 0) return null;
          const h = k % 3;
          return <Packet key={k} t={t} pts={arcP(MX, MY, MR, MHOP[h][0], MHOP[h][1])} at={M0 + k * MI} len={0.6} text={HOPTXT[h]} color={C.teal} />;
        })}
        <Cross t={t} x={170} y={265} w={660} h={560} at={nothing} />

        {/* trap 2: the framework saves state at checkpoints; the steps and limits stay yours */}
        <rect x={1080} y={275} width={680} height={80} rx={16} fill={CARD} stroke={C.grey} strokeWidth={3} opacity={g2(framework)} />
        <rect x={1080} y={410} width={680} height={450} rx={18} fill={CARD} stroke={C.grey} strokeWidth={3} opacity={g2(lang)} pathLength={1} strokeDasharray={`${ramp(t, b[2] + 0.3, 0.8)} 1`} />
        <Ico name="gear" x={1125} y={458} size={38} color={C.grey} o={g2(lang + 0.2)} />
        <rect x={1110} y={522} width={140} height={46} rx={23} fill={C.green} fillOpacity={0.1} stroke={C.green} strokeWidth={3} opacity={g2(state)} />
        <rect x={1280} y={522} width={240} height={46} rx={23} fill={C.green} fillOpacity={0.1} stroke={C.green} strokeWidth={3} opacity={g2(ckpt)} />
        <path d="M1120,640H1720" stroke={C.dim} strokeWidth={4} opacity={g2(ckpt)} />
        {Array.from({length: 6}, (_, i) => (
          <circle key={i} cx={1160 + i * 100} cy={640} r={14} fill={C.green} fillOpacity={ramp(t, ckpt + 0.3 + i * 0.55, 0.2)} stroke={C.green} strokeWidth={3} opacity={g2(ckpt)} />
        ))}
        <circle cx={lerp(1120, 1720, lin(t, ckpt, 3.3))} cy={640} r={8} fill={C.teal} opacity={span(t, ckpt, ckpt + 3.3, 0.3)} />
        <rect x={1110} y={715} width={620} height={110} rx={16} fill="none" stroke={C.gold} strokeWidth={3} strokeDasharray="12 9" opacity={g2(design)} />
        <Cross t={t} x={1100} y={272} w={640} h={86} at={still} />
      </Svg>

      {p1 > 0 && (
        <>
          <Txt x={150} y={215} size={32} color={C.grey} align="left" o={p1 * ramp(t, talk, 0.5)}>
            talking freely
          </Txt>
          <Txt x={LX} y={515} size={28} color={C.grey} o={p1 * ramp(t, circles, 0.5)}>
            round
          </Txt>
          <Txt x={LX} y={580} size={64} color={t >= same ? C.red : C.white} o={p1 * ramp(t, circles, 0.5)}>
            {lround}
          </Txt>
          <Txt x={LX} y={645} size={28} color={C.grey} o={p1 * ramp(t, circles, 0.5)}>
            no limit
          </Txt>
          <Txt x={RX + 18} y={470} size={28} color={C.grey} o={p1 * lit(t, clear)}>
            status
          </Txt>
          <Txt x={RX} y={525} size={28} color={last < 0 ? C.grey : STATUS[rhop(last)][1]} o={p1 * ramp(t, R0 + RL, 0.3)}>
            {last < 0 ? '' : STATUS[rhop(last)][0]}
          </Txt>
          <Txt x={RX} y={612} size={36} color={stopped > 0.5 ? C.red : C.white} o={p1 * lit(t, R0)}>
            round {rround}
            <span style={{opacity: ramp(t, limits, 0.4)}}> / 2</span>
          </Txt>
          <Txt x={RX} y={928} size={30} color={C.gold} o={p1 * lit(t, limits)}>
            limit
          </Txt>
          <Txt x={RX} y={790} size={32} color={C.red} o={p1 * ramp(t, stop, 0.4)}>
            stop
          </Txt>
        </>
      )}

      <Txt x={840} y={235} size={28} color={C.grey} align="right" o={g2(prompt)}>
        prompt
      </Txt>
      <Txt x={235} y={325} size={32} align="left" o={g2(prompt)}>
        Please {hl('stop', stop2)} when you are {hl('done.', done2)}
      </Txt>
      <Txt x={MX} y={588} size={28} color={C.grey} o={g2(M0)}>
        round
      </Txt>
      <Txt x={MX} y={640} size={52} o={g2(M0)}>
        {mround}
      </Txt>
      <Txt x={MX} y={862} size={30} color={C.red} o={ramp(t, nothing, 0.5)}>
        nothing forces a stop
      </Txt>
      <Txt x={1420} y={315} size={32} o={g2(framework)}>
        The framework decides the flow.
      </Txt>
      <Txt x={1160} y={458} size={34} align="left" mono o={g2(lang + 0.2)}>
        LangGraph
      </Txt>
      <Txt x={1180} y={545} size={30} color={C.green} o={g2(state)}>
        state
      </Txt>
      <Txt x={1400} y={545} size={30} color={C.green} o={g2(ckpt)}>
        checkpoints
      </Txt>
      <Txt x={1420} y={770} size={34} o={pg2}>
        <span style={{opacity: lit(t, steps)}}>steps</span>
        <span style={{opacity: lit(t, limits3)}}>
          {' '}
          and limits: <span style={{color: C.gold}}>yours</span>
        </span>
      </Txt>
      <Rule t={t} at={rule}>
        Every loop gets hard limits in code
      </Rule>
    </>
  );
};

export const scenes = {a44: A44, a44b: A44b};
export const sounds: NonNullable<VideoDef['sounds']> = {
  a44: (b, dur, words) => [{at: said(words, 5, 'ends'), name: 'tick', vol: 0.2}],
  a44b: (b, dur, words) => [{at: said(words, 4, 'rule'), name: 'chime', vol: 0.2}],
};
