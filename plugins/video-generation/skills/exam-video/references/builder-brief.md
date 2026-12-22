# Builder brief template: one part of an exam playlist

Copy this into `src/videos/<series>/BUILDER.md` and fill every `<...>`. It is the only brief a builder gets, so it
names files, not ideas. It comes from the first series (`claude-architect`, 34 parts): keep its lessons.

---

# Builder brief: one part of the <Series name> playlist

You build ONE part of the playlist, end to end, alone. Do not ask anything: decide, and say what you decided in
your report. Part 1 (`<01-id>`) is finished and is your model for look, pace and code.

## Read first (in this order, by parts, never whole code files)

1. The math-video skill's SKILL.md (the plugin's `skills/math-video/`), all of it once.
2. `src/videos/<series>/plan.md`: your row in the parts table, "Shape of one part", "Look rules".
3. Your questions in `src/videos/<series>/study-guide.md`: `grep -n "### Question <n>$" -A6`. The "why this answer
   fits" text names the trap and the right design.
4. Your questions in `src/videos/<series>/facts.md`, and its "Top issues" list at the top. A fact marked CHANGED,
   WRONG or UNVERIFIED is never said as the guide words it: use its "Say:" sentence, or leave the fact out. Do not
   state any number, price, limit or name that is not CONFIRMED there or in the guide's own answer.
5. The pilot: `<01-id>/script.json` (all of it: tone, length, how a question is told), and from its `index.tsx` the
   imports, `Title`, one answer scene, the `Ask` lines, `Sum` (the recap) and the `VideoDef` at the end.
6. The series parts in `src/videos/<series>/_shared.tsx`: use `python3 scripts/brief.py <series>/<01-id> --api kit` for signatures. Do NOT edit
   `_shared.tsx`: other builders use it at the same time. A helper you need goes in your own folder.

## What you make

Folder `src/videos/<series>/<id>/` with `script.json`, `index.tsx` (and one `_q<n>.tsx` per question when the file
grows long), and the `timing.json` the voice step writes. Touch nothing outside your folder.

- `script.json`: `{"title": "<card title from plan.md>", "voice": "<voice>", "speed": <speed>, "scenes": [...]}`.
  Scene ids: `title`, then per question `q<n>` (the card) and `a<n>` (the answer; `a<n>b` if the design needs a
  second scene), then `recap`. Title scene: two lines, the second says "This is part <N> of a study series for the
  <exam name> exam. Today: ...". Recap lines: "To sum up. ..." one rule per question, last line "Next time: <next
  part's title in plain words>." (The last part: a short closing line instead.)
- About 140 to 190 spoken words per question in the answer scenes (the card is extra). Simple English, B1. Every
  term explained in one plain clause the first time it is said. A part is 2.5 to 7 minutes with its cards; over 7,
  cut words, not questions.
- `index.tsx`: one `VideoDef` named in camelCase after the id, `id: '<id>'`. Title: `TitleCard` with
  `kicker="<Series> · Part <N> of <total>"`, the title, a `sub` line, and a moving diagram on the right.
- EVERY QUESTION IS SHOWN IN FULL FIRST. The viewer pauses, answers in their head, then sees the answer:
  1. `q<n>`, the card, exactly 2 lines. Line 0: "Question <n in words>. " and the question word for word as
     study-guide.md writes it (the exam's wording; the B1 rule does not apply to it). Line 1: "Pause here, and answer
     it in your head." Code, one line:
     `const Q27: React.FC<SceneProps> = ({t, b, dur}) => <Ask t={t} b={b} dur={dur} n={27} text="<same words>" />;`
     (`size={50}` if the question is over about 30 words.) Check the spoken question with `--hear`.
  2. `a<n>`: `QHead` (outside `<Svg>`) with the badge and a short form of the question. Line 0 starts "The answer:
     ..." and says it in plain words while the right design is built on screen part by part as the voice names each
     part (a concrete case helps: "say your app ..."). Then "Why: ..." from "why this answer fits". Then "The traps:
     ..." each tempting wrong answer drawn and struck with `Cross`, one clause each on why it fails. `Rule` (8 words or
     fewer) on the last line.
- Recap: `Recap` with 3 to 5 short items and `next` = the next part's card title (the last part: no `next`).
- Sounds: one quiet `tick` or `chime` (vol 0.2 to 0.25) per scene at a cross or a rule, at the moment it shows.

## Commands (from the workspace root)

```
npm run -s tts -- --hear "a hard sentence" <voice>     # what Whisper hears: product names, acronyms
scripts/build.sh <series>/<id> --voice-only
python3 scripts/chapters.py <series>/<id> --exam
python3 scripts/brief.py <series>/<id> q3 --words
scripts/scenes.sh <series>/<id> --native q3:12.5 q3:20
scripts/scenes.sh <series>/<id> index.tsx
scripts/build.sh <series>/<id>
```

With a new entry and the series' `Ask` layout, add `--write` to the chapter command. The generated
question cards use the exact two spoken lines. Check the full question and pause against the study
guide. After alignment, optionally add `--plan FILE` to preview and creation for recurring diagrams.
See `examples/scene-plans/README.md` in the workspace. A changed plan can update one unedited
drawing with `--revise SCENE` in place of `--write`. Use `--questions` to suggest additional
focus frames. Verify the actual operations, numbers, wrong answers and spoken timing. Hand-code
every remaining scene and remove its placeholder marker. Keep the
command exit status and follow the log paths for full diagnostics. Only request changed overviews
during fixes. Read all the sheets in the final pass.

## Timing

- Cue on WORDS: `said(words, i, 'word')` for anything the voice names; `b[i]` for "the line starts". Fixed offsets
  such as `b[2] + 4` drift when the voice changes.
- Something visible moves at least every 3 seconds: packets on wires, a counter, a bar filling. Fill a gap with
  motion that shows what the line says, not decoration. Flow dots on wires do not count.
- Before a line's subject appears, keep the earlier picture moving rather than showing things early.

## Layout

- 1920 x 1080, 100 px margins; the question heading top left; the rule bar at y 990: keep y 940 to 1040 free in the
  last line of a question.
- Use the whole frame: each scene's drawing, once built, spans about y 170 to 930 and most of the width. Draw the
  situation big from the first line, then build on it.
- From the scene's first frame show the whole drawing faded (opacity 0.4) at its final size and place; light each
  piece when the voice names it. Never leave a box or half the screen empty or dim for more than about 5 seconds.
  Check the first 10 seconds of every scene on purpose. Do not over-use it: if more than half the drawing would stay
  faded for over 15 seconds, split the scene or bring those parts in later, and keep the answer's key words
  unreadable until the voice says them.
- Text at least 28 px. Mono only for code names.
- `Packet` pills are about `text.length * 14.7 + 34` px wide: give them room; start and end a packet's path outside
  the node boxes (edge plus half the pill), or a cut pill peeks out from under a node.
- Made-up numbers (example rates, example latencies) carry a visible "illustration" label.
- `stills.mjs` flags "a line runs through text" also for a `Cross` over a struck trap or a packet on its wire: look
  at each flag, fix the real ones, list the deliberate ones in your report.

## Done means

1. `check.py`: 0 problems. `tsc`: no errors in your folder.
2. `stills.mjs` full run: 0 dead stretches; every layout flag fixed or explained.
3. You LOOKED at every sheet image and fixed what looks wrong: overlaps, text off screen, empty frames, things named
   by the voice but not on screen, a picture that contradicts the words, a card with a word cut.
4. The speech check shows no word said wrongly (a respelling only after `--hear` proves it helps).
5. `scripts/build.sh <series>/<id>` ran and its qc line says 0 problems (or each one is explained).

## Report (under 150 words, plain)

Part id, length from the build, words, the qc line. Which facts you said in their changed form or left out. The
deliberate layout flags. Any word you respelled. The two moments you are least sure of (scene and second).
