# Example: Claude Architect exam prep (exam-video)

From the first exam playlist: 34 parts, all 114 questions of the Claude Certified Architect study guide, joined for
YouTube into 16 videos of 10 to 16 minutes.

- `_shared.tsx`: the series' parts. `Ask` (the question card), `QHead`, `Rule`, `Cross` (a struck trap), `Node`,
  `Wire`, `Packet`, `Zone`, `Bar`, `Ico` (icons by name), `TitleNet`.
- `14-agents-that-stop/`: one part, two questions (44 and 45), each with its card (`q44`, `q45`) and two answer
  scenes kept in a file per question (`_q44.tsx`, `_q45.tsx`); its `references.md` (chapters per question, sources)
  and `publish.json`. Voice `libra:bob` at speed 1.2, the user's choice; `timing.json` is that voice's.
- `join.json`: how the 34 parts were joined (two parts per video, three where two would be under 10 minutes).

The study guide, `facts.md` and the builders' briefs stay in the user's workspace; the skill's `references/` holds
the brief and plan templates made from them.
