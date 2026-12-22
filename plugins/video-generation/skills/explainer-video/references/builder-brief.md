# Builder brief (fill the angle brackets; one per video of a channel's week)

This brief worked for the first channel week (five videos and fifteen Shorts in one night). Give each video to two
builders in turn (`subagent_type: "video-builder"`), both with this brief and the video's lines at
the end: the writer does steps 1 to 6 and ends with a handoff note; the finisher starts fresh with that note and does
steps 7 to 10. In the second channel week one builder per video grew to 600k to 700k tokens, paid for all of it on
every step, and paid again after each wait of over five minutes (align, scene agents), when its cache had expired.
The builders work alone: they do not ask the user anything; they decide and report.

```markdown
# Brief: build one video of <channel>'s week

You own ONE video and its Shorts, up to (not including) the render: you are its <writer (steps 1 to 6) | finisher
(steps 7 to 10)>. Other builders work on other videos on this Mac at the same time. The user approved your outline;
there is no other stop for the user.

The writer ends with <scratchpad>/<series>/handoff.md: what is done, the decisions and why, open review points, the
clip paths, what the finisher must not change. The finisher reads it first.

Workspace: <workspace> (run every command from there). Plugin (read only): <plugin>. Your working files (briefs for
your scene agents, notes): <scratchpad>/<series>/ only.

## Read for your step

Both roles use the profile src/channels/<channel>.json. Honor its length, Shorts, voice, closing line,
sources, fact reviewers and review rules. Consult the relevant parts of <plugin>/docs/tools.md when needed.
The following references are in <plugin>/skills/explainer-video/references/. If `guide.py` reports a missing
section, open the named original. Keep the same editorial, source, voice and picture checks.

- Writer. Read your outline in src/videos/<series>/outlines.md and the research in the video folder. Your direction is
  <letter>: "<form>". Write its form in script.json ("form"). It decides how the video opens, moves and ends; the
  defaults of the guides (question first, map, chapters, closing question, default music) give way to it. Run
  `python3 scripts/variety.py <channel>` and use nothing it lists as used up.
  Run `python3 <plugin>/scripts/guide.py writer voice --explainer --media choose`. For news, use `writer voice`
  and the news-video skill in place of the explainer script instructions. Consult channels.md, outline.md
  and plan.md for the channel, outline and plan. Use script-review.md and claim-review.md with the full
  script and facts. Read the relevant passage of a finished example for the voice and structure. At the
  voice and picture step, use `python3 <plugin>/scripts/guide.py --media pictures` and
  the guide for any other selected medium.
- Finisher. Start from handoff.md, plan.md and `python3 scripts/brief.py <series>/<id>`.
  Run `python3 <plugin>/scripts/guide.py finisher --explainer --chapters assign` for assignments,
  review.md for craft and review-loop.md for the focus check. Send the coding guide to the scene author.
  Select each planned medium with
  `python3 <plugin>/scripts/guide.py --media 3d 2d` or the applicable names from `--help`.
  Use `--api kit` on a new chapter and `--api used` on an existing one. Read the declaration
  or a scene from a finished example when a signature leaves the behavior unclear.
- Both. Read the script, timing and facts needed for each change. Keep complete sources for the blind
  reviews. Write down the questions, decisions, exceptions and paths in the handoff so the next person
  can follow them without rereading the work log.

## Steps (SKILL.md Stage 1 and 2, channel-week mode: no plan stop)
1. Research what the script needs beyond the outline: facts.json, references.md.
2. Script in script.json. Keep "channel", "voice", "speed", and any "images", "clips", "style" already there.
   The Short runs: 150 to 190 words each, counted.
3. Blind script review (`video-reviewer` with script-review.md plus the channel's review rules), and at the same
   time the claim review (`video-reviewer` with only script.json, facts.json and claim-review.md); the
   second blind fact reviewer if the profile says "fact_reviewers": 2. Fix what they find before the voice.
4. plan.md, for the record.
5. `scripts/build.sh <series>/<id> --voice-only`, the speech-check flags, and the pace check of check.py (SKILL.md Stage 2, step 1).
   align.py is slow on a busy Mac: get the script right before the first take, so it runs as few times as possible.
6. Make approved pictures alongside voice preparation (art.py, about 12 or fewer). Inspect each one.
7. Preview the chapter split with `python3 scripts/chapters.py <series>/<id> <chapter starts>`. Add
   `--write` before hand-coding a new entry. After alignment, `--plan FILE` can fill selected scenes
   using the existing explainer parts. See the workspace's `examples/scene-plans/README.md`.
   Give each builder the generated scenes to check and the custom drawings still needed.
   Update an unedited drawing with `--revise SCENE` instead of repeating `--write`. After hand
   edits, work directly in the chapter.
   First the rough cut (directions.md): the opening and the hardest scene, nothing else, with their motion previews.
   Report the two files to the main session, stop, and go on when it answers. The opening, the hardest idea, the
   strongest moment and the ending are drawn for this video, never a kit part or a copy of an earlier scene.
   Then use one `scene-coder` per chapter, at most three at once (scene-agents.md). The channel's
   colours: useTheme() in 2D, the profile JSON in 3D.
8. Run `scripts/scenes.sh <series>/<id> index.tsx --compact`. Inspect every sheet and the full timeline.
   Follow review-loop.md with `scripts/scenes.sh <series>/<id> --review questions.txt` for the 10 to 15
   native focus frames. Look at each, then give one fresh `video-reviewer` the list and checklist.
   Fix through fresh scene-coders, one per file.
9. For Shorts, use short.py, `build.sh --voice-only` and the full `scenes.sh` check. Fix the upright
   layouts in the long video's scenes with useTall().
10. Stop before rendering. Only `--voice-only` and `--plan` are in scope for build.sh. Leave check.py at 0 problems and clean stills for the long
    video and each Short.
<clips, if any: "The main session made your clips: <names and paths>. Use them with <Clip src=...>; if one is
missing, animate that moment in code and say so.">

## Rules
- Touch only src/videos/<series>/, public/art/<series>/ and public/audio/<series>/. Never the plugin, the engine,
  another series or the profiles; a part the kit lacks goes in your series' _shared.tsx, and you say so.
- No commits, no emojis.
- Sounds: from the shared library (`scripts/sfx.py find`), the specific sound of the thing on screen. One that is not
  there: name it in the scenes and list it in sounds-wanted.json (pipeline.md, Sound effects, "A builder in a batch");
  the main session makes it. Never start the GPU yourself.
- Log each step's start and end clock time in src/videos/<series>/pilot-log.md.

## Report (short, plain)
The writer: the path of handoff.md and what is still open. The finisher: ids and lengths; one line per scene (what is on screen, why); what the reviewers found, what you fixed and what you
left (and why); claims you could not confirm; speech-check lines kept; the time log; the two or three moments you are
least sure of (motion and tone nobody has seen or heard yet).
```

Then, per video, add what only that video needs: its folder and outline, its rules (health, money, psychology,
news), its clips, and any number the main session already recomputed.
