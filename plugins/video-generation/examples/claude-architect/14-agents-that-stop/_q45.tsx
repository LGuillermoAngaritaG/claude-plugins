// Q45, the answer: precise, calm instructions for a coding agent (a45); why, the two traps and the checks outside (a45b).
import React from 'react';
import {SceneProps, VideoDef, Word, said} from '../../../engine';
import {C, Svg, Txt, ramp, span} from '../../../kit';
import {Cross, Ico, Node, P, Packet, QHead, Rule, Wire} from '../_shared';

const CARD = '#161b22';
const G = 0.4; // the ghost: the whole drawing waits at this opacity, each part lights when the voice names it
const pw = (s: string) => s.length * 14.7 + 34;
/** The first word in line i that starts with `s` and comes after `from` (for a word the line says twice). */
const after = (words: Word[][], i: number, from: number, s: string) => said([words[i].filter((w) => w.at > from)], 0, s);

// ---- a45: the user, the coding agent under its prompt, three tool cards; then the gap, the two requests, the test ----

const UX = 250; // the user (w 200)
const UR = UX + 100;
const AX = 870; // the coding agent (w 330)
const AL = AX - 165;
const AR = AX + 165;
const MY = 540; // the main row
const RQ = MY - 23; // the request wire, user to agent
const RP = MY + 23; // the reply wire, agent to user
const TX = 1350; // the tool cards
const TW = 460;
const TY = [290, 540, 790];
const TOOLS = [
  {name: 'search_code', icon: 'search', key: 'when:', desc: 'the file is unknown'},
  {name: 'edit_file', icon: 'code', key: 'needs:', desc: 'a clear request'},
  {name: 'run_tests', icon: 'flask', key: 'if it fails:', desc: 'report the error'},
];
const toTool = (k: number): P[] => (k === 1 ? [[AR, MY], [TX, MY]] : [[AR, MY], [1300, MY], [1300, TY[k]], [TX, TY[k]]]);
const toEdit = (s: string): P[] => [[AR + pw(s) / 2 + 6, MY], [TX - pw(s) / 2 - 6, MY]];
const reply = (s: string): P[] => [[AL - pw(s) / 2 - 6, RP], [UR + pw(s) / 2 + 6, RP]];
const request = (s: string): P[] => [[UR + pw(s) / 2 + 6, RQ], [AL - pw(s) / 2 - 6, RQ]];
const escPath: P[] = [[760, MY + 76], [760, 840], [UR + pw('escalate') / 2 + 6, 840]];
const tail = (yb: number) => `M${UX - 32},${yb - 1}L${UX - 4},${yb + 22}L${UX + 18},${yb - 1}`;

const A45: React.FC<SceneProps> = ({t, b, words}) => {
  const precise = said(words, 0, 'precise');
  const instr = said(words, 0, 'instructions');
  const normal = said(words, 0, 'normal');
  const sayAt = said(words, 0, 'Say');
  const coding = said(words, 0, 'coding');
  const toolAt = [said(words, 0, 'search'), said(words, 0, 'edit'), said(words, 0, 'run')];
  const desc = said(words, 1, 'description');
  const descAt = [said(words, 1, 'when'), said(words, 1, 'must'), said(words, 1, 'do')];
  const facts = said(words, 2, 'facts');
  const missing = said(words, 2, 'missing');
  const asks = said(words, 2, 'asks');
  const guessing = said(words, 2, 'guessing');
  const examples = said(words, 2, 'examples');
  const escalate = said(words, 2, 'escalate');
  const person = said(words, 2, 'person');
  const question = said(words, 3, 'question');
  const req = said(words, 3, 'request');
  const how = said(words, 3, 'How');
  const expl = said(words, 3, 'explanation');
  const fix = after(words, 3, said(words, 3, 'this'), 'fix');
  const change = said(words, 3, 'change');
  const code = said(words, 4, 'code') + 0.3;
  const make = said(words, 4, 'make');
  const correct = said(words, 4, 'correct');
  const input = said(words, 4, 'input');
  const doNot = said(words, 4, 'Do');
  const hard = said(words, 4, 'hard');
  const expects = said(words, 4, 'expects');
  const skip = said(words, 4, 'skip');
  const failing = said(words, 4, 'failing');
  // the tools step back after line 1; edit_file comes back for the request, run_tests for the test
  const toolO = [
    ramp(t, b[2]),
    ramp(t, b[2]) * (1 - ramp(t, fix)) + ramp(t, b[4]),
    ramp(t, b[2]) * (1 - ramp(t, b[4])),
  ].map((d) => 1 - 0.55 * d);
  const hotEdit = span(t, fix, b[4]);
  const sweep = (k: number) => span(t, desc + k * 0.3, desc + k * 0.3 + 1.2);
  const l2 = (1 - 0.55 * ramp(t, b[3])) * (1 - ramp(t, b[4], 0.5));
  const gapO = (G + (1 - G) * ramp(t, facts, 0.5)) * (1 - ramp(t, b[3], 0.5));
  const oldRows = 1 - ramp(t, b[4], 0.5);
  const pass = t >= input;
  const lit = (at: number) => G + (1 - G) * ramp(t, at, 0.5);
  // a part that takes the place of an earlier one: ghosted once that one has gone, lit at its word
  const next = (from: number, at: number) => G * ramp(t, from, 0.5) + (1 - G) * ramp(t, at, 0.5);
  const n3 = (at: number) => next(b[3] + 0.4, at);
  const n4 = (at: number) => next(b[4] + 0.4, at);
  const bub = (at: number) => n3(at) * (1 - 0.55 * ramp(t, b[4]));
  return (
    <>
      <QHead t={t} n={45}>Instructions that guide, not shout</QHead>
      <Svg>
        {/* the prompt, in a normal tone */}
        <rect x={560} y={190} width={620} height={150} rx={16} fill={CARD} stroke={C.blue} strokeWidth={3} opacity={lit(precise)} />
        <Ico name="tag" x={1000} y={222} size={30} color={C.green} o={lit(normal)} />
        <g opacity={lit(coding + 0.3)}>
          <Wire t={t} pts={[[AX, 340], [AX, 490]]} at={0.2} color={C.blue} />
        </g>

        {/* the user and the coding agent */}
        <g opacity={lit(coding + 0.4)}>
          <Wire t={t} pts={[[UR, RQ], [AL - 2, RQ]]} at={0.2} color={C.blue} />
        </g>
        <g opacity={lit(coding + 0.5)}>
          <Wire t={t} pts={[[AL, RP], [UR + 2, RP]]} at={0.2} color={C.teal} />
        </g>
        <Node t={t} x={UX} y={MY} at={0.2} icon="user" label="User" color={C.purple} w={200} o={lit(sayAt) * (1 - 0.55 * ramp(t, b[4]))} />
        <Node t={t} x={AX} y={MY} at={0.2} icon="model" label="Coding agent" color={C.teal} w={330} o={lit(coding)} />

        {/* the three tools */}
        {TOOLS.map((tl, k) => (
          <g key={k} opacity={toolO[k]}>
            <g opacity={lit(toolAt[k])}>
              <Wire t={t} pts={toTool(k)} at={0.2} color={C.teal} />
            </g>
            <rect x={TX} y={TY[k] - 75} width={TW} height={150} rx={18} fill={CARD} stroke={k === 1 && hotEdit > 0 ? C.teal : C.grey} strokeWidth={3 + 2 * Math.max(sweep(k), k === 1 ? hotEdit : 0)} opacity={lit(toolAt[k])} />
            <Ico name={tl.icon} x={TX + 45} y={TY[k] - 30} size={36} color={k === 1 && hotEdit > 0 ? C.teal : C.grey} o={lit(toolAt[k])} />
          </g>
        ))}

        {/* line 2: a request with a gap; the agent asks, it does not guess; an example says when to escalate */}
        <Packet t={t} pts={request('request')} at={facts} len={0.9} text="request" color={C.blue} />
        <g opacity={gapO}>
          <rect x={110} y={320} width={360} height={140} rx={18} fill={CARD} stroke={C.purple} strokeWidth={3} />
          <path d={tail(460)} fill={CARD} stroke={C.purple} strokeWidth={3} strokeLinejoin="round" />
          <rect x={175} y={392} width={90} height={52} rx={8} fill="none" stroke={C.red} strokeWidth={3 + 2 * span(t, missing, asks)} strokeDasharray="10 7" opacity={ramp(t, missing, 0.4)} />
        </g>
        <Packet t={t} pts={reply('question')} at={asks} len={0.9} text="question" color={C.teal} />
        <Packet t={t} pts={toEdit('guess')} at={guessing} len={1.0} stop={0.55} text="guess" color={C.teal} />
        <g opacity={lit(examples) * l2}>
          <rect x={860} y={770} width={390} height={130} rx={16} fill={CARD} stroke={C.blue} strokeWidth={3} />
        </g>
        <g opacity={lit(escalate) * (1 - 0.55 * ramp(t, b[3]))}>
          <Wire t={t} pts={[[760, MY + 48], [760, 840], [UR + 2, 840]]} at={0.2} color={C.purple} out={b[4]} />
        </g>
        <Packet t={t} pts={escPath} at={escalate + 0.3} len={1.3} text="escalate" color={C.purple} />
        <Node t={t} x={UX} y={840} at={0.2} icon="user" label="Person" color={C.purple} w={200} o={lit(person) * (1 - 0.55 * ramp(t, b[3]))} out={b[4]} />

        {/* line 3: a question gets an explanation, a request gets a change */}
        <g opacity={bub(question)}>
          <rect x={110} y={225} width={360} height={110} rx={18} fill={CARD} stroke={C.purple} strokeWidth={3} />
        </g>
        <g opacity={bub(req)}>
          <rect x={110} y={355} width={360} height={105} rx={18} fill={CARD} stroke={C.purple} strokeWidth={3} />
          <path d={tail(460)} fill={CARD} stroke={C.purple} strokeWidth={3} strokeLinejoin="round" />
        </g>
        <Packet t={t} pts={reply('explanation')} at={expl} len={1.0} text="explanation" color={C.teal} />
        <Packet t={t} pts={toEdit('change')} at={change} len={0.9} text="change" color={C.teal} />

        {/* line 4: the test, the general fix, and the two ways to game it */}
        <g opacity={n4(code)}>
          <rect x={130} y={660} width={430} height={260} rx={18} fill={CARD} stroke={C.grey} strokeWidth={3} />
          <Ico name="flask" x={165} y={702} size={34} color={C.grey} />
          <rect x={155} y={838} width={180} height={52} rx={26} fill={CARD} stroke={pass ? C.green : C.red} strokeWidth={3} />
          <Ico name={pass ? 'check' : 'x'} x={185} y={864} size={30} color={pass ? C.green : C.red} w={2.4} />
        </g>
        <g opacity={n4(correct)}>
          <rect x={590} y={660} width={330} height={260} rx={18} fill={C.green} fillOpacity={0.06} stroke={C.green} strokeWidth={3} />
          <Ico name="check" x={625} y={702} size={34} color={C.green} w={2.4} />
        </g>
        <rect x={950} y={660} width={320} height={122} rx={18} fill={CARD} stroke={C.red} strokeWidth={3} opacity={n4(hard)} />
        <rect x={950} y={798} width={320} height={122} rx={18} fill={CARD} stroke={C.red} strokeWidth={3} opacity={n4(skip)} />
        <Cross t={t} x={970} y={675} w={280} h={92} at={expects} />
        <Cross t={t} x={970} y={813} w={280} h={92} at={failing} />
      </Svg>

      <Txt x={590} y={222} size={28} color={C.grey} align="left" o={lit(precise)}>
        prompt
      </Txt>
      <Txt x={1022} y={222} size={28} color={C.green} align="left" o={lit(normal)}>
        normal tone
      </Txt>
      <Txt x={590} y={268} size={32} align="left" o={lit(precise) * oldRows}>
        Search the code before you edit it.
      </Txt>
      <Txt x={590} y={310} size={32} align="left" o={lit(instr) * oldRows}>
        Run the tests after each change.
      </Txt>
      <Txt x={590} y={268} size={32} align="left" o={n4(make)}>
        Make the code correct for every input.
      </Txt>
      <Txt x={590} y={310} size={32} align="left" o={n4(doNot)}>
        Do not hard-code or skip a test.
      </Txt>
      {TOOLS.map((tl, k) => (
        <React.Fragment key={k}>
          <Txt x={TX + 80} y={TY[k] - 30} size={32} mono align="left" o={lit(toolAt[k]) * toolO[k]}>
            {tl.name}
          </Txt>
          <Txt x={TX + 30} y={TY[k] + 32} size={30} align="left" o={lit(descAt[k]) * toolO[k]}>
            <span style={{color: C.blue}}>{tl.key}</span> {tl.desc}
          </Txt>
        </React.Fragment>
      ))}

      <Txt x={130} y={360} size={32} align="left" o={gapO}>
        Raise the timeout
      </Txt>
      <Txt x={130} y={418} size={32} align="left" o={gapO}>
        to
      </Txt>
      <Txt x={220} y={418} size={32} color={C.red} o={gapO * ramp(t, missing, 0.4)}>
        ?
      </Txt>
      <Txt x={280} y={418} size={32} align="left" o={gapO}>
        seconds.
      </Txt>
      <Txt x={860} y={745} size={28} color={C.grey} align="left" o={lit(examples) * l2}>
        example in the prompt
      </Txt>
      <Txt x={885} y={815} size={30} align="left" o={lit(examples) * l2}>
        Deploy to production:
      </Txt>
      <Txt x={885} y={858} size={30} align="left" o={lit(escalate) * l2}>
        ask a person first.
      </Txt>

      <Txt x={450} y={255} size={28} color={C.grey} align="right" o={bub(question)}>
        question
      </Txt>
      <Txt x={130} y={303} size={32} align="left" o={bub(how)}>
        How could we fix this?
      </Txt>
      <Txt x={450} y={385} size={28} color={C.grey} align="right" o={bub(req)}>
        request
      </Txt>
      <Txt x={130} y={430} size={32} align="left" o={bub(fix)}>
        Fix it.
      </Txt>

      <Txt x={195} y={702} size={30} mono align="left" o={n4(code)}>
        test_total.py
      </Txt>
      <Txt x={155} y={775} size={28} mono align="left" o={n4(code)}>
        assert total([2, 3]) == 5
      </Txt>
      <Txt x={210} y={864} size={30} color={pass ? C.green : C.red} align="left" o={n4(code)}>
        {pass ? 'passed' : 'failing'}
      </Txt>
      <Txt x={655} y={702} size={30} color={C.green} align="left" o={n4(correct)}>
        general fix
      </Txt>
      <Txt x={615} y={775} size={28} mono align="left" o={n4(correct)}>
        def total(xs):
      </Txt>
      <Txt x={645} y={815} size={28} mono align="left" o={n4(correct)}>
        return sum(xs)
      </Txt>
      <Txt x={755} y={880} size={28} color={C.grey} o={n4(input)}>
        correct for every input
      </Txt>
      <Txt x={975} y={697} size={30} color={C.red} align="left" o={n4(hard)}>
        hard-coded
      </Txt>
      <Txt x={975} y={745} size={30} mono align="left" o={n4(hard)}>
        return 5
      </Txt>
      <Txt x={975} y={835} size={30} color={C.red} align="left" o={n4(skip)}>
        skipped
      </Txt>
      <Txt x={975} y={882} size={28} mono align="left" o={n4(skip)}>
        @pytest.mark.skip
      </Txt>
    </>
  );
};

// ---- a45b: the test as evidence (page 1); two trap panels, the guards outside the model, the rule (page 2) ----

const CODE = ['assert total([2, 3]) == 5', 'assert total([]) == 0', 'assert total([7]) == 7'];
const SN = 9; // search packets fired by the shouted prompt
const sPath: P[] = [[365 + pw('search') / 2 + 6, 450], [720, 450], [720, 498]];
const ePath: P[] = [[1285 + pw('edit') / 2 + 6, 450], [1610, 450], [1610, 498]];
const dPath: P[] = [[1141, 784], [1385 - pw('deploy') / 2 - 6, 784]];
const lPath: P[] = [[1127, 868], [1385 - pw('edit') / 2 - 6, 868]];

const Panel: React.FC<{t: number; x: number; at: number; on: number; off: number; n: number; nAt: number}> = ({t, x, at, on, off, n, nAt}) => (
  <g>
    <rect x={x} y={185} width={760} height={740} rx={24} fill={C.white} fillOpacity={0.02 * ramp(t, at, 0.6)} stroke={C.grey} strokeWidth={2.5} opacity={0.6 + 0.4 * span(t, on, off)} pathLength={1} strokeDasharray={`${ramp(t, at, 1)} 1`} />
    <g transform={`translate(${x + 45} 230)`} opacity={ramp(t, nAt, 0.4)}>
      <circle r={24} fill={C.red} />
      <text y={10} textAnchor="middle" fontFamily="KaTeX_Main" fontSize={30} fill={C.bg}>
        {n}
      </text>
    </g>
  </g>
);

const A45b: React.FC<SceneProps> = ({t, b, words}) => {
  const passing = said(words, 0, 'passing');
  const evid = said(words, 0, 'evidence');
  const code0 = said(words, 0, 'code');
  const it = said(words, 0, 'It');
  const license = said(words, 0, 'license');
  const first = said(words, 1, 'First');
  const shout = said(words, 1, 'shouting');
  const crit = said(words, 1, 'critical');
  const must = said(words, 1, 'must');
  const always = said(words, 1, 'always');
  const search = said(words, 1, 'search');
  const shout2 = after(words, 1, shout, 'shouting');
  const overdo = said(words, 1, 'overdo');
  const prompt = said(words, 2, 'prompt');
  const alone = said(words, 2, 'alone');
  const improves = said(words, 2, 'improves');
  const enforce = said(words, 2, 'enforce');
  const guard = said(words, 2, 'Guard');
  const risky = said(words, 2, 'risky');
  const actions = said(words, 2, 'actions');
  const tests = said(words, 2, 'tests');
  const outside = said(words, 2, 'outside');
  const rule = said(words, 3, 'rule');
  const enforce3 = said(words, 3, 'enforce');
  const pg1 = 1 - ramp(t, b[1], 0.5);
  const sAt = (k: number) => shout2 + k * 0.55;
  const ks = Array.from({length: SN}, (_, k) => k);
  const arrived = ks.filter((k) => t >= sAt(k) + 0.8).length;
  const red = (w: string, at: number) => <span style={{color: t >= at ? C.red : C.white}}>{w}</span>;
  const early = t < b[1] + 0.3;
  const lit = (at: number) => G + (1 - G) * ramp(t, at, 0.5);
  const p2 = b[1] + 0.3; // page 2: both panels show their whole drawing ghosted from here
  const lit2 = (at: number) => G * ramp(t, p2, 0.5) + (1 - G) * ramp(t, at, 0.5);
  return (
    <>
      <QHead t={t} n={45}>
        <span style={{opacity: early ? 1 - ramp(t, b[1], 0.3) : ramp(t, b[1] + 0.3, 0.4)}}>{early ? 'Why calm words, and checks outside' : 'The traps'}</span>
      </QHead>
      <Svg>
        {/* page 1: a passing test is evidence, not a license to change the test */}
        <g opacity={pg1}>
          <rect x={150} y={210} width={600} height={430} rx={18} fill={CARD} stroke={C.grey} strokeWidth={3} opacity={lit(0.3)} />
          <Ico name="doc" x={190} y={255} size={36} color={C.grey} o={lit(0.5)} />
          {CODE.map((s, k) => (
            <Ico key={s} name="check" x={690} y={405 + k * 60} size={34} color={C.green} o={ramp(t, passing + k * 0.2, 0.4)} w={2.4} />
          ))}
          <g opacity={lit(passing)}>
            <Wire t={t} pts={[[450, 640], [450, 753]]} at={0.2} color={C.green} />
          </g>
          <rect x={330} y={755} width={240} height={70} rx={35} fill={C.green} fillOpacity={0.08} stroke={C.green} strokeWidth={3} opacity={lit(passing + 0.4)} />
          <Ico name="check" x={372} y={790} size={36} color={C.green} o={lit(passing + 0.4)} w={2.4} />
          <g opacity={lit(evid)}>
            <Wire t={t} pts={[[572, 790], [1258, 790]]} at={0.2} color={C.green} />
          </g>
          <g opacity={lit(it)}>
            <Wire t={t} pts={[[1283, 420], [752, 420]]} at={0.2} color={C.teal} dash />
          </g>
        </g>
        <Node t={t} x={1450} y={420} at={0.2} icon="model" label="Coding agent" color={C.teal} w={330} o={lit(0.6)} out={b[1]} />
        <Node t={t} x={1450} y={790} at={0.2} icon="check" label="Code is correct" color={C.green} w={380} o={lit(code0)} out={b[1]} />
        <Packet t={t} pts={[[1285 - pw('edit test') / 2 - 6, 420], [940, 420]]} at={it + 0.2} len={0.8} text="edit test" color={C.teal} stay out={b[1]} />
        <Cross t={t} x={835} y={365} w={210} h={110} at={license + 0.15} out={b[1]} />

        {/* page 2: two traps */}
        <Panel t={t} x={120} at={b[1]} on={first} off={b[2]} n={1} nAt={first} />
        <Panel t={t} x={1040} at={b[1] + 0.2} on={b[2]} off={b[3]} n={2} nAt={b[2]} />

        {/* trap 1: a shouted prompt, and a search on every turn */}
        <rect x={145} y={265} width={710} height={80} rx={16} fill={CARD} stroke={C.red} strokeWidth={3} opacity={lit2(shout)} />
        <g opacity={lit2(shout + 0.3)}>
          <Wire t={t} pts={[[260, 345], [260, 400]]} at={p2} color={C.blue} />
        </g>
        <Node t={t} x={260} y={450} at={p2} icon="model" label="Agent" color={C.teal} w={210} o={lit(shout + 0.3)} />
        <g opacity={lit2(search + 0.2)}>
          <Wire t={t} pts={[[365, 450], [720, 450], [720, 526]]} at={p2} color={C.teal} />
        </g>
        <Node t={t} x={720} y={590} at={p2} icon="search" label="Search" sub="search_code" color={C.grey} w={290} o={lit(search)} />
        {ks.map((k) => (
          <Packet key={k} t={t} pts={sPath} at={sAt(k)} len={0.8} text="search" color={C.teal} />
        ))}
        {ks.map((k) => (
          <Ico key={k} name="search" x={190 + k * 64} y={800} size={40} color={t >= overdo ? C.red : C.teal} o={G * ramp(t, p2, 0.5) + (1 - G) * ramp(t, sAt(k) + 0.8, 0.3)} />
        ))}
        <Cross t={t} x={175} y={270} w={650} h={590} at={overdo} />

        {/* trap 2: a calm prompt alone; nothing stops the edit */}
        <rect x={1065} y={265} width={710} height={80} rx={16} fill={CARD} stroke={C.blue} strokeWidth={3} opacity={lit2(prompt)} />
        <g opacity={lit2(alone)}>
          <Wire t={t} pts={[[1180, 345], [1180, 400]]} at={p2} color={C.blue} />
        </g>
        <Node t={t} x={1180} y={450} at={p2} icon="model" label="Agent" color={C.teal} w={210} o={lit(alone)} />
        <g opacity={lit2(alone + 0.3)}>
          <Wire t={t} pts={[[1285, 450], [1610, 450], [1610, 526]]} at={p2} color={C.grey} dash />
        </g>
        <Node t={t} x={1610} y={590} at={p2} icon="doc" label="Tests" sub="test_total.py" color={C.grey} w={330} o={lit(alone + 0.3)} bad={improves + 1.6} />
        <Packet t={t} pts={ePath} at={improves} len={1.6} text="edit" color={C.teal} stay out={guard} />
        <Cross t={t} x={1095} y={270} w={650} h={390} at={enforce} />

        {/* outside the model: a person approves risky actions, the tests are read only */}
        <rect x={1060} y={740} width={720} height={175} rx={22} fill={C.green} fillOpacity={0.04 * ramp(t, guard, 0.6)} stroke={C.green} strokeWidth={2.5} strokeDasharray="14 10" opacity={lit2(guard)} />
        <rect x={1385} y={752} width={380} height={64} rx={14} fill={CARD} stroke={C.green} strokeWidth={3} opacity={lit2(risky)} />
        <Ico name="user" x={1420} y={784} size={36} color={C.purple} o={lit2(risky)} />
        <Ico name="check" x={1735} y={784} size={32} color={C.green} o={ramp(t, enforce3 + 0.8, 0.4)} w={2.4} />
        <Packet t={t} pts={dPath} at={actions} len={1.0} text="deploy" color={C.teal} stay out={enforce3 + 1.0} />
        <rect x={1385} y={836} width={380} height={64} rx={14} fill={CARD} stroke={C.green} strokeWidth={3} opacity={lit2(tests)} />
        <Ico name="lock" x={1420} y={868} size={36} color={C.green} o={lit2(tests)} />
        <Packet t={t} pts={lPath} at={tests} len={0.8} stop={1} text="edit" color={C.teal} />
        <Packet t={t} pts={lPath} at={enforce3} len={0.9} stop={1} text="edit" color={C.teal} />
      </Svg>

      {/* page 1 words */}
      <Txt x={225} y={255} size={32} mono align="left" o={lit(0.5) * pg1}>
        test_total.py
      </Txt>
      <Txt x={185} y={345} size={30} mono align="left" o={lit(0.6) * pg1}>
        def test_total():
      </Txt>
      {CODE.map((s, k) => (
        <Txt key={s} x={225} y={405 + k * 60} size={30} mono align="left" o={lit(0.7 + k * 0.1) * pg1}>
          {s}
        </Txt>
      ))}
      <Txt x={402} y={790} size={34} color={C.green} align="left" o={lit(passing + 0.4) * pg1}>
        passed
      </Txt>
      <Txt x={915} y={752} size={32} color={C.green} o={lit(evid) * pg1}>
        evidence
      </Txt>

      {/* page 2 words */}
      <Txt x={855} y={228} size={28} color={C.grey} align="right" o={lit2(shout)}>
        prompt
      </Txt>
      <Txt x={500} y={305} size={30} o={lit2(shout)}>
        {red('CRITICAL:', crit)} you {red('MUST', must)} {red('ALWAYS', always)} {red('search.', search)}
      </Txt>
      <Txt x={165} y={725} size={30} color={C.grey} align="left" o={lit2(shout2)}>
        searches
      </Txt>
      <Txt x={800} y={800} size={56} color={t >= overdo ? C.red : C.white} o={lit2(shout2)}>
        {arrived}
      </Txt>
      <Txt x={1775} y={228} size={28} color={C.grey} align="right" o={lit2(prompt)}>
        prompt
      </Txt>
      <Txt x={1420} y={305} size={32} o={lit2(prompt)}>
        Do not edit the tests.
      </Txt>
      <Txt x={1070} y={708} size={30} color={C.green} align="left" o={lit2(outside)}>
        outside the model
      </Txt>
      <Txt x={1450} y={784} size={30} align="left" o={lit2(risky)}>
        a person approves
      </Txt>
      <Txt x={1450} y={868} size={30} mono align="left" o={lit2(tests)}>
        tests/
      </Txt>
      <Txt x={1562} y={868} size={30} align="left" o={lit2(tests)}>
        read only
      </Txt>
      <Rule t={t} at={rule}>
        Say it calmly; enforce it in code
      </Rule>
    </>
  );
};

export const scenes = {a45: A45, a45b: A45b};
export const sounds: NonNullable<VideoDef['sounds']> = {
  a45: (b, dur, words) => [{at: said(words, 4, 'expects'), name: 'tick', vol: 0.2}],
  a45b: (b, dur, words) => [{at: said(words, 3, 'rule'), name: 'chime', vol: 0.2}],
};
