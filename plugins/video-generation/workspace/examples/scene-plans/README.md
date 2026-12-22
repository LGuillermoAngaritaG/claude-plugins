# Draw a recurring scene from a plan

Use a plan when a diagram, comparison or sequence explains the point. Draw the mechanism yourself when the lesson depends on a special shape, camera move or interaction. You can mix both in one video.

## First run

Keep the usual script, sources and approvals. After voice and alignment, start with the most demanding scene. Read just its words and the closest example. A plan is a JSON object keyed by scene id. Keep it separate from the podcast's `plan.json`.

```bash
v=series/01-part
p=src/videos/$v/scene-plan.json
scripts/build.sh "$v" --voice-only
python3 scripts/brief.py "$v" compare --words
python3 scripts/chapters.py "$v" --plan "$p"
python3 scripts/chapters.py "$v" --plan "$p" --write
```

For exam parts add `--exam` to **each** chapter command. Leave the two-line question cards out of the plan. The standard series supplies `Ask`, `QHead` and, as needed, `Rule`, `Cross` and `Ico`. The default split starts a new file at each question or every five scenes for other videos. You can also name the first scene of each later chapter.

Only use `--write` once, on a new folder or untouched starter. Complete every `UNFINISHED_SCENE`. The editable TSX is now the source of truth.

## Change one drawing

Edit the plan, then name the single scene to update. Use the original chapter starts and `--exam` setting.

```bash
python3 scripts/chapters.py "$v" --plan "$p" --revise count
python3 scripts/check.py "$v"
scripts/scenes.sh "$v" index.tsx count --strict
scripts/scenes.sh "$v" index.tsx count --motion --strict
```

The plan may contain only the selected scene. The command checks the entry, exports and last generated drawing and sound against the saved copy in `out/build/scene-plans`. It refuses a hand-edited target, a changed map or a missing baseline. Finish custom scenes and edit manually whenever useful. Keep edits to other chapters and declarations. For a drawing without a matching baseline, use `--emit` to print a separate TSX module containing only the planned scenes. Integrate the changes by hand. Never redirect it into a working chapter.

## Cues

- `0` means the start of line zero. `[2,"ratio"]` follows the exact word in line two. `[2,"ratio",1]` means its second occurrence. Lines and occurrences both start at zero.
- Use the spelling in the alignment. Matching ignores case, sentence-final punctuation and ordinary quotation marks. It preserves parentheses, decimal separators, signs and units. For example, `1.5` differs from `15`, `−5` differs from `-5`, and `(cache)` differs from `cache`.
- Prefer a unique word. A repeated anchor pins the normalized line. A changed reading can move the times. A rewrite that changes the pinned sentence, loses a word or swaps a reveal order requires review. Rerun preflight after revoicing. Keep `cueAt` calls literal and the generated order checks with them.
- Optional `"sound":["tick",[2,"ratio"]]` follows a cue already used by the drawing. Choose `tick` or `chime`.
- Leave time to see the finished movement. A big number needs 1.7 seconds after its cue, including 0.9 seconds to count, half a second to read and 0.3 seconds for the fade. A panel of comparison objects needs 3.3 seconds. A math bar needs 1.65 seconds, an explainer bar 1.95. Consecutive notes need at least 0.85 seconds between cues. When a cue lands too late, start the movement on an earlier relevant word or extend the scene deliberately. Keep the `cueHold` checks and preview the retake.

## Math and exam answers

```json
{
  "compare": {
    "head": "Price relative to the average",
    "shots": [{
      "kind":"divide", "result":"Price ratio", "at":[2,"ratio"],
      "rows":[
        {"label":"Price ($)", "value":75, "at":[0,"price"]},
        {"label":"Average ($)", "value":50, "at":[1,"average"]}
      ]
    }]
  }
}
```

Each subsequent shot needs a `cut` cue. Place each reveal within its shot. Choose an example by the relationship you want to teach.

| Example | Drawing |
| --- | --- |
| [Price ratio](ratio.json) | `divide` computes the first value divided by the second. `labelAt` introduces units early. In a `flow`, `feed` connects a table to the operation below it. Use `feedLabel` with a cue and a short name to label the arrow. |
| [Deployment](route.json) | `flow` connects two to four columns with one or two items each. `states` names changes. `routes` selects the top (0), bottom (1) or both. `lanes` groups the last two columns. |
| [Cost](budget.json) | `bars` compares two to four totals. `count` splits a bar into equal parts. Use `illustration` to distinguish an example from a measurement. |
| [Blue marbles](blue-marble/plan.json) and [its narration](blue-marble/script.json) | `sets` compares two sets of up to ten counters. Reveal the total, double a set, show percentages and highlight a row. |
| [School fair](school-fair/plan.json) and [its narration](school-fair/script.json) | Six explainer scenes use the same plan in landscape and upright. Start from the appropriate explainer starter and keep its shape, pace and art files. The event and numbers are fictional. |

When the narration names a time, set the clock hands with `"prop":"Clock","time":"9:30"`. Use a twelve-hour reading and label the time of day if it matters. Check numbers inside the drawings as carefully as their labels.

For bars and divisions, enter real amounts in a common unit. To label an amount, pair `"value":5` with `"show":"5 ms"` on a bar. The number must match, and the amount label must fit ten characters. Rescale all rows together for large amounts. For an illustrative equal-total comparison, give the drawing an `illustration` and use the same nonnumeric label on every row. Draw custom scales by hand.

Optional `notes` pair a cue with a short label. A `rule` appears on the last line. Earlier notes fade before the rule unless you also cue a note on that line. Exam `traps` include the choice, appearance cue, reason and rejection cue. A math recap uses `{"kind":"recap","items":[["blue","First"],["teal","Second"],["gold","Third"]]}` with one line per item and one for an optional `next`.

## Explainers in either orientation

```json
{
  "invite": {
    "kind":"Process",
    "steps":[
      {"label":"Call","prop":"Phone","at":[0,"call"]},
      {"label":"Choose","prop":"Clock","at":[0,"time"]},
      {"label":"Mark","prop":"Calendar","at":[0,"calendar"]}
    ],
    "active":[2,[1,"step"]]
  }
}
```

Give each item a label, an ordered cue and either an `art` key in the video's art.json or a `prop` from Coin, Person, Phone, Clock or Calendar. Other parts include `VideoMap` with chapters, `Timeline` with events and a `when` label, and `Compare` with items. For comparison bars, give every item the amount as `value` and optionally add `show` for units. The compiler calculates bar lengths relative to the largest amount. A single `BigNumber` needs `show`, `label` and `at`. An `Ask` needs `question` and `at`. Keep original images and custom scenes wherever they explain more.

## Review the result

```bash
scripts/scenes.sh "$v" index.tsx compare --strict
scripts/scenes.sh "$v" index.tsx compare --motion --strict
python3 scripts/chapters.py "$v" --plan "$p" --questions > "out/checks-$(basename "$v").txt"
scripts/scenes.sh "$v" --review "out/checks-$(basename "$v").txt" --strict
```

Replace `compare` with your scene id. Inspect the hardest case before reusing the design. The questions suggest times from the current plan and alignment. Add your own for claims, transitions and frames on either side of each cut. Revise them after hand edits. Check for misleading connections, missing units, empty reveals, hidden labels and speech drift. Review both shapes where needed. Keep all normal editorial, visual, motion, audio, blind review and final build checks. See [FAST-VIDEO.md](../../FAST-VIDEO.md).
