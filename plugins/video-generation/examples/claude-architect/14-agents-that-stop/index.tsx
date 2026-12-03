import React from 'react';
import {SceneProps, VideoDef, said} from '../../../engine';
import {C, Recap, Svg, TitleCard, lin, ramp} from '../../../kit';
import {Ask, Ico} from '../_shared';
import * as A from './_q44';
import * as B from './_q45';
import script from './script.json';
import timing from './timing.json';

// The answer scenes live in one file per question: _q44.tsx (a44, a44b), _q45.tsx (a45, a45b).

// ---- title: an agent loop (think, tool, result) that goes round and round, spending tokens, until a limit stops it ----

const CX = 1510;
const CY = 510;
const R = 230;
const LAP = 2.4;
const STN: {a: number; icon: string; label: string; color: string; dy: number}[] = [
  {a: -90, icon: 'model', label: 'think', color: C.teal, dy: -78},
  {a: 30, icon: 'terminal', label: 'tool', color: C.blue, dy: 84},
  {a: 150, icon: 'doc', label: 'result', color: C.grey, dy: 84},
];
const at = (deg: number): [number, number] => [CX + R * Math.cos((deg * Math.PI) / 180), CY + R * Math.sin((deg * Math.PI) / 180)];
const BX = 1270;
const BW = 480;
const BY = 880;

const Title: React.FC<SceneProps> = ({t, b, words}) => {
  const stop = said(words, 1, 'stop');
  const go = Math.min(t, stop) - 0.4;
  const u = Math.max(0, go) / LAP;
  const deg = -90 + 360 * u;
  const dot = at(deg);
  const turn = 1 + Math.floor(u);
  const halted = ramp(t, stop, 0.5);
  const spent = lin(t, 0.4, stop - 0.4);
  return (
    <TitleCard t={t} kicker="Claude Architect · Part 14 of 34" title="Agents that stop" sub="Bounded loops and calm instructions">
      <Svg>
        <circle cx={CX} cy={CY} r={R} fill="none" stroke={C.dim} strokeWidth={6} opacity={ramp(t, 0.1, 0.5)} />
        <circle cx={CX} cy={CY} r={R} fill="none" stroke={C.teal} strokeWidth={6} strokeLinecap="round" pathLength={1} strokeDasharray={`${u % 1} 1`} transform={`rotate(-90 ${CX} ${CY})`} opacity={0.7 * (1 - halted)} />
        {STN.map((s, i) => {
          const [x, y] = at(s.a);
          const near = Math.abs(((((deg - s.a) % 360) + 540) % 360) - 180) < 22 && halted < 1 ? 1 : 0;
          return (
            <g key={i} opacity={ramp(t, 0.2 + i * 0.25, 0.5)}>
              <circle cx={x} cy={y} r={50} fill="#161b22" stroke={s.color} strokeWidth={3 + 3 * near} />
              <Ico name={s.icon} x={x} y={y} size={46} color={s.color} />
              <text x={x} y={y + s.dy} textAnchor="middle" fontFamily="KaTeX_Main" fontSize={36} fill={C.white}>
                {s.label}
              </text>
            </g>
          );
        })}
        <circle cx={dot[0]} cy={dot[1]} r={14} fill={halted > 0 ? C.gold : C.teal} />
        <text x={CX} y={CY + 14} textAnchor="middle" fontFamily="KaTeX_Main" fontSize={44} fill={C.white} opacity={ramp(t, 0.4, 0.5) * (1 - halted)}>
          turn {turn}
        </text>
        <text x={CX} y={CY + 16} textAnchor="middle" fontFamily="KaTeX_Main" fontSize={52} fill={C.gold} opacity={halted}>
          stop
        </text>
        <g opacity={ramp(t, 0.6, 0.5)}>
          <text x={BX} y={BY - 40} fontFamily="KaTeX_Main" fontSize={32} fill={C.grey}>
            tokens spent
          </text>
          <rect x={BX} y={BY - 14} width={BW} height={28} rx={6} fill="none" stroke={C.dim} strokeWidth={3} />
          <rect x={BX} y={BY - 14} width={BW * spent} height={28} rx={6} fill={C.gold} opacity={0.85} />
        </g>
        <g opacity={halted}>
          <line x1={BX + BW} y1={BY - 40} x2={BX + BW} y2={BY + 40} stroke={C.gold} strokeWidth={6} strokeLinecap="round" />
          <text x={BX + BW} y={BY - 52} textAnchor="end" fontFamily="KaTeX_Main" fontSize={32} fill={C.gold}>
            limit
          </text>
        </g>
      </Svg>
    </TitleCard>
  );
};

// ---- the two questions in full ----

const Q44: React.FC<SceneProps> = ({t, b, dur}) => <Ask t={t} b={b} dur={dur} n={44} text="How do you design a multi-agent loop that cannot run indefinitely?" />;

const Q45: React.FC<SceneProps> = ({t, b, dur}) => <Ask t={t} b={b} dur={dur} n={45} text="How should agent instructions prevent guessing, premature action, tool overuse or gaming tests?" />;

// ---- recap ----

const Sum: React.FC<SceneProps> = ({t, b}) => (
  <Recap
    t={t}
    b={b}
    items={[
      [C.gold, 'Hard limits on rounds, time and tokens'],
      [C.green, 'Stop on approval; escalate when a budget runs out'],
      [C.teal, 'Calm, precise words; enforce in code'],
    ]}
    next="Who runs the loop"
  />
);

export const agentsThatStop: VideoDef = {
  id: '14-agents-that-stop',
  script,
  timing,
  scenes: {title: Title, q44: Q44, a44: A.scenes.a44, a44b: A.scenes.a44b, q45: Q45, a45: B.scenes.a45, a45b: B.scenes.a45b, recap: Sum},
  sounds: {
    title: (b, dur, words) => [{at: said(words, 1, 'stop'), name: 'tick', vol: 0.2}],
    ...A.sounds,
    ...B.sounds,
  },
};
