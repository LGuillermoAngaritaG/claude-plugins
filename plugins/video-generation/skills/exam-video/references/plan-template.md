# Plan template: `src/videos/<series>/plan.md`

Fill every `<...>`. The builders read the parts table, "Shape of one part" and "Look rules"; keep those headings.

---

# <Series name>: the playlist plan

Series `<series>`, type `math` (1920 x 1080, the dark math look), one video per theme of the study guide
(`study-guide.md`), <N> parts, all <Q> questions. Viewer: <who, what they know, what they do not>. <Language>, B1,
voice `<voice>` at speed <speed>.

Facts: `facts.md` (checked against <sources> on <date>). A video never states a number, price, limit or name that
facts.md marks CHANGED, WRONG or UNVERIFIED as if it were true: say the current fact, say "the study guide uses ..."
for a practice-material example, or leave it out.

## Parts

| part | id | title (card) | questions | what it shows |
|---|---|---|---|---|
| 1 | `01-<slug>` | <18 characters or fewer> | 1, 2, 3 | <the picture of each question, a few words each> |

Two to five questions per part, in the guide's order where the themes allow. Kicker:
`<Series> · Part N of <N>`. The recap's `next` names the next part's title.

## Shape of one part

- Title card with a moving picture of the part's subject.
- Per question, the question first, in full: a card (`Ask`) shows the exam question word for word while the voice
  reads it, then "Pause here, and answer it in your head". Then:
  1. **The answer**, built on screen step by step as the voice names each part, with a short concrete case.
  2. **Why** it is right, from the "why this answer fits" text.
  3. **The traps**: the tempting wrong answers, drawn and struck out (`Cross`), one clause each on why they fail.
  4. **The rule**: one short takeaway (`Rule`, 8 words or fewer) on the question's last line.
- Recap: 3 to 5 rules, one per question.
- About 140 to 190 spoken words per question, plus the cards. A part is 2.5 to 7 minutes. For YouTube the parts are
  joined later into videos of 10 minutes or more (`join.py`), so a part does not need to reach 10 on its own.

## Look rules (on top of the math-video skill)

- Pictures over words: boxes, wires and moving packets from `_shared.tsx`; on-screen text is short tags, code names
  in mono, the question heading and the rule line. No bullet lists outside the recap.
- Every term is explained the first time the voice says it, in one plain clause.
- Everything the voice names is on screen at that moment.
- Something moves all the time. Never a still picture over 3 s.
- The faded preview from the first frame, with its limits (the skill's rule 3).
- Colours: <one meaning per colour, for example: blue the app and requests, teal the model, green a right path, red a
  trap or a failure, gold money and tokens, purple people and approvals, grey infrastructure>.
