---
name: exam-video
description: >
  Makes an exam-prep playlist from a study guide or a question bank: one landscape video per theme in the math look
  (dark screen, diagrams that build while a local voice explains), every question shown in full first with a pause
  prompt, then the answer built on screen, why it fits and the traps struck out; every fact checked against the
  sources first; the parts built by parallel builders from one brief; then joined into videos of 10 minutes or more
  for YouTube (mid-roll ads need 8), with chapters, subtitles, thumbnails, and uploaded with a playlist when asked.
  Use it for "make videos for every question of this study guide", "an exam prep playlist", "quiz videos for the X
  certification", "cover all the questions of this exam". Not for one explainer (math-video, explainer-video) or
  Shorts (the shorts plugin).
allowed-tools: Bash(${CLAUDE_PLUGIN_ROOT}/scripts/workspace.sh *)
---

# Exam video

A playlist that walks a viewer through every question of an exam's study guide. Each part covers one theme, two to
five questions, 2.5 to 7 minutes. For YouTube the parts are then joined into videos of 10 minutes or more. Defaults:
English, B1, for an engineer preparing for the exam who knows the field but not every term; the math look; the voice
the user names (the first series used `"voice": "libra:bob", "speed": 1.2`, a male voice the user chose), else the
math default.

## Rules that matter most

1. **The question in full, first.** Each question opens with a card that shows the exam's question word for word
   while the voice reads it, then "Pause here, and answer it in your head." Only then: the answer, built on screen
   part by part as the voice names it; why it fits; the traps, each drawn and struck out with one clause on why it
   fails; a rule of 8 words or fewer. The user asked for this shape; a part that tells the answer before the card is
   wrong.
2. **Facts checked before any script.** Study guides go out of date. Every number, price, limit, model or parameter
   name is checked against the vendor's docs first (`facts.md`, below). A fact that changed is said in its current
   form or not at all; the guide's wording is never said as if it were true.
3. **The whole frame, from the first frame.** Show the scene's whole drawing faded (opacity 0.4) at its final size
   and place from frame one, and light each piece when the voice names it. Limits: never more than half the drawing
   faded for over 15 seconds, and the answer's key words unreadable until said. The first series opened with
   near-empty frames in the top 40% of the screen, and every early part needed a polish pass.
4. **Cues on words**, never on fixed offsets: `said(words, i, 'word')`. Offsets drifted every time the voice changed.
5. **Done per part** is the math-video rule: every sheet looked at, `check.py` 0 problems, 0 dead stretches, the
   speech check read, `build.sh` qc 0 problems.
6. **YouTube is the user's.** Uploads only when asked; public only when the user says public; nothing deleted
   without the user's yes in this conversation, and only after what replaces it is up and checked.

## Before you start

1. Run `${CLAUDE_PLUGIN_ROOT}/scripts/workspace.sh <workspace>` and fix what it reports.
2. Follow `${CLAUDE_PLUGIN_ROOT}/skills/math-video/SKILL.md` for layout, motion and length. Use its
   pipeline guide by stage and `${CLAUDE_PLUGIN_ROOT}/docs/tools.md` for individual commands.
3. Run `python3 scripts/brief.py <series>/<id> --api kit` on the pilot for engine and series parts.
   For examples see `${CLAUDE_PLUGIN_ROOT}/examples/claude-architect/_shared.tsx` and the question
   and answer files in `14-agents-that-stop/`. Before parallel work, settle the recurring parts in the
   series file from the approved pilot. Keep custom diagrams specific to each question.

## Steps

1. **Brief.** You need the study guide (a file or pasted text), the viewer, the language, the voice and, for YouTube,
   the channel. Choose what is missing and say what you chose.
2. **The guide, in the series folder.** `src/videos/<series>/study-guide.md`: the guide as the user gave it, each
   question under `### Question <n>` with the question, the correct answer and "why this answer fits". Builders find
   their questions by that heading.
3. **Fact check**, `src/videos/<series>/facts.md`, before any script. Shape (the example's `facts.md` is not copied;
   this is its form): a header with the date and the source keys (docs sites, files); "Top issues (do not say these
   as the guide words them)", numbered, each with a `Say:` sentence a narrator can use as is; then `## Q<n>` per
   question, each fact with a verdict: CONFIRMED, CHANGED, UNVERIFIED or WRONG, its source and, when not CONFIRMED, a
   `Say:` line. Check against the vendor's own docs (fetch the pages; for Claude, the claude-api skill and
   platform.claude.com). Split the guide's sections over parallel agents when it is long; check their sources.
4. **Plan**, `src/videos/<series>/plan.md`, from `references/plan-template.md`: the parts table (one theme each, two
   to five questions, in the guide's order, card titles of 18 characters or fewer), the shape of one part, the look
   rules and the colours. Show it to the user when they asked to approve plans; otherwise go on.
5. **Shared parts and a pilot.** Copy the example's `_shared.tsx` into the series and change what the subject needs
   (icons, colours, the kicker). Build part 1 yourself, fully, with the math-video loop: it is the model the builders
   copy for look, pace and code. In a new part with two-line question cards, prepare the narration with
   `scripts/build.sh <series>/<id> --voice-only`. Preview `python3 scripts/chapters.py <series>/<id> --exam`
   and add `--write` to create the typed cards from the approved text. When a worked ratio, routing
   diagram, comparison or recap fits, add `--plan FILE` to both commands. See the workspace's
   `examples/scene-plans/README.md`. Check the steps against the study guide, including what every
   arrow means. For changes to a generated answer, keep the plan and use `--revise SCENE` in
   place of `--write` until someone edits that scene by hand. Keep custom drawings when needed.
   Fix the pilot's look before anyone copies it.
6. **The builders.** Write `src/videos/<series>/BUILDER.md` from `references/builder-brief.md` (fill in the series,
   the voice, the part count, the pilot). Start one `video-builder` agent per part with "Build part <N> (`<id>`) of
   `<series>`: follow `src/videos/<series>/BUILDER.md`." Three or four at a time: the voice shares the GPU. When a
   rule changes after parts are built (the user's card-first rule came after part 1 of the first series), write a
   retrofit brief for the finished parts: what to change, what to keep (unchanged lines keep their voice clips), the
   same checks.
7. **Check every part yourself.** Read each builder's report. Look at the sheets of the first 10 seconds of every
   scene (the empty-frame failure starts there), the cards (the whole question visible, no word cut) and the traps.
   Send a fixer with a short list for what is wrong; do not polish by hand in a builder's folder while it works.
8. **The whole file.** After every part has passed, `scripts/build.sh <series>` verifies the complete set and writes `videos/<series>/<series>-full.mp4` with chapters.
9. **Publish files per part** (youtube-publish skill): `publish.json`, and a `references.md` whose chapters are the
   questions: `## Question <n>: <short form>` with `<!-- scenes: q<n> a<n> ... -->` for each question,
   `## Recap` with `<!-- scenes: recap -->`, then `## Sources` with `- ` lines: the study guide and every docs page
   `facts.md` used for that part's questions.
10. **Join for YouTube.** YouTube shows ads in the middle of a video only from 8 minutes (YouTube Help,
    support.google.com/youtube/answer/6175006), and only on a channel in the YouTube Partner Program; the user wants
    10 minutes or more. Write `src/videos/<series>/join.json` (its keys are in `join.py`'s docstring: channel, title,
    about, intro_end, note, tags, words for the thumbnails, optional groups and playlist) and run
    `.venv/bin/python scripts/join.py <series>`. It picks the most runs of 2 to 4 parts in order that each reach
    `min_minutes`, or takes your `groups`; writes `videos/<series>/long/<k>-parts-<a>-<b>.mp4` (no new render),
    `.srt`, `.jpg` and the uploader's metadata; and checks YouTube's limits. Fix every problem it prints. Look at
    every thumbnail (Read the jpg): the title scene's drawing on the right, the words on the left. Titles read
    "<title> <k>/<n>: A and B" or "A, B, C": check they read well and stay under 100 characters.
11. **Upload, when asked.** `python3 scripts/upload.py <series> --joined` is the dry run;
    `python3 scripts/upload.py <series> --joined --execute` sends them private, in the background (about a minute per
    video), IDs in `videos/<series>/long/upload/ids.json`. Add `--public` only when the user asked for public
    videos. Check each public one: `https://www.youtube.com/oembed?url=https://youtu.be/<id>&format=json` answers 200.
    The individual parts can go up the same way without `--joined` (youtube-publish skill).
12. **The playlist** (YouTube Studio in the built-in browser; the uploader has upload-only access). Switch to the
    channel (Account, Switch account). Create the playlist empty, then on it "Add videos", "Choose existing videos",
    and click the videos in order: that dialog keeps the click order. Bulk "Add to playlist" from the Content page
    scrambles the order, and sorting by date published put 14 before 13. Set the
    playlist to manual order and read it back; a wrong place is fixed by dragging on its youtube.com page. Put its id
    in `join.json` `"playlist"` and run `join.py --no-video` again only before an upload: a video that is up is
    changed in Studio.
13. **Subtitles.** Each video has its `.srt` beside it; the uploader cannot send captions. Ask the user whether they
    add them (Studio, the video, Subtitles, Add language, Upload file, With timing) or want you to do it in the
    built-in browser.
14. **Replacing an earlier upload** (the user wants the longer videos instead of the parts). Ask first, naming how
    many videos and that YouTube cannot undo a delete. Delete only after the new videos are up, public if they
    should be, and in their playlist. In Studio's Content page filter by title; a title filter matches words, not the
    phrase, so read the titles of the selected rows before "Delete forever" and untick any new one. Studio deletes in
    the background: wait for its banner to clear before the next batch. Then delete the old playlist, check that only
    the new videos and playlist remain, and rename the old `upload/` folder (`upload-deleted-<n>/`) so no tool takes
    those IDs for live videos.
15. **Report.** The playlist link, each video's length (read from the file), what you checked (the oEmbed answers,
    the playlist order, the joins: audio and video stay in step, under 0.15 s apart at the end), and what nobody has
    watched yet. Inside a joined video each part keeps its own title card ("Part 3 of 34"): say so.

## What went wrong in the first series (so it does not again)

- The card-first rule came after the first parts: 34 parts were retrofitted. Build cards from the start.
- Early parts used the top of the frame only: polish pass on each. The faded preview from the start fixed it.
- Guide facts had changed (forced tool choice, cache prices, retired models): `facts.md` with `Say:` lines kept
  them out of the narration.
- Codex could not draw thumbnails that day (model not available on the account): `join.py` takes the title scene's
  frame instead, which needs no Codex.
- A packet pill under a node showed cut letters ("ll"): start and end packet paths outside the node boxes.
