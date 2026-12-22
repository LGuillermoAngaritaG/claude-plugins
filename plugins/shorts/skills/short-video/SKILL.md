---
name: short-video
description: >
  Makes YouTube Shorts from scratch: upright 1080 x 1920, 45 seconds to 2.5 minutes as each idea needs, one idea each,
  for one of the user's channels (its voice, sources and review rules) or for any topic. For each idea it picks the
  look that explains it best: explainer (3D cutaways, Codex pictures, Colab AI clips, 2D animation), sketch (ink
  drawings that draw themselves) or story (painted pictures, a case), or a new one in the free lane. One stop: the user
  picks a direction for each idea of the list;
  then every Short is built and checked with no other stop, gets its title, description and sources, and goes up to
  YouTube as private. Use it for "make Shorts about X", "five Shorts for Cell to Cure", "a week of Shorts", "a Short
  on X". Not for Shorts cut from a long video (video-generation explainer-video) or for long videos.
---

# Shorts

A Short is one idea that a person gets in a minute or two, on a phone, with their thumb ready to swipe. It wins or
loses in its first second and must pay off before it ends. The video-generation plugin holds the engine (voice,
looks, checks, render, publish); this skill decides what each Short says and shows, and runs a batch of them.

Facts, safety, readable text, clean sound and motion are rules. How a Short opens, ends, is told, looks and sounds are
defaults, and each idea's direction may break them (`<video plugin>/skills/explainer-video/references/directions.md`).
`check.py` stops a channel's Short that is too close to its last ten.

## Rules that matter most

These come from the first three channel weeks and the user's notes on them.

1. **45 seconds to 2.5 minutes, as long as the idea needs**, measured on the voice. The user wants each thing
   explained as well as possible: never pad a small idea, never squeeze a big one. A rough guide:
   - 45 to 60 s: one fact and its reason, one tip, one surprising answer;
   - 60 to 90 s: a mechanism of two or three steps, or a myth and then the truth;
   - 90 s to 2.5 min: a process with several parts, three things compared, three tips each with its reason.

   Each idea's length is planned in ideas.md and approved with it. Over a minute, the hook is followed early by what
   the viewer will get (the three steps, the three tips), so they know why to stay. `check.py` refuses a Short
   outside 45 to 150 s once it is voiced (`"seconds": [min, max]` in script.json only when the user asks for another
   range). Plan about 150 words a minute: about 110 words for 45 s, 150 for one minute, 300 for two, 375 for 2.5.
   Then trust `check.py`, not the count, and fix the length in the script and voice it again before any scene is
   coded: a voice take is cheap, a scene is not.

   YouTube blocks a Short over one minute that has any Content ID claim ("Understand three-minute YouTube Shorts",
   YouTube Help): a Short with someone else's footage (a trailer, gameplay, a YouTube excerpt) stays at 60 s or less.
2. **One idea, one payoff.** The first line is the hook: a surprising fact, a scene already happening, a claim that
   sounds wrong, a question, never "in this video". **The first frame decides whether anyone stays**:
   it fills the upright frame and already moves (the weak openings so far were small objects in an empty frame).
   End on the payoff: the answer, an image that returns, one thing to do, or a question worth answering. Never "follow
   for more", and never the hook or the ending `variety.py` lists as used up.
3. **Explain every term** the voice uses, in plain words, in the line itself, and introduce every person in one line.
   A minute has room for one or two terms, a longer Short for a few more: never more than its length can explain.
4. **Show, do not write.** What the voice names is on screen at that moment. Words on screen are tags of one to four
   words: no lists, no paragraphs, no label pointing at what the viewer already sees.
5. **Motion all the time.** Something moves every second. A still picture for over 3 seconds is a fault (`stills.mjs`
   reports it); a slow camera push on a picture does not count as motion.
6. **Sourced and safe.** Every claim has a source (`facts.json` in the explainer look, `references.md` in every
   look). Health and money: only what is well established, no personal advice, and a second blind fact reviewer when
   the profile says `"fact_reviewers": 2`. Never state a number you are not sure of.
7. **Show what is coming, keep what was said.** When the answer has several parts (picks, steps, tips,
   differences), `AnswerCard` (`src/kits/shared.tsx`) shows every slot early (its key and a locked answer, from the
   hook or the line that names the list), opens each one as the voice gives it, and keeps them all to the end: empty
   slots make the viewer wait for the last one, and they leave with the whole answer on one frame. It sits in the top
   band under the section title, never at the bottom (YouTube covers the bottom fifth and the right side); in the
   real-life look it takes the band the faces do not use. Shrink or move the picture to make room, never the
   background: the look's ground always fills the whole frame. A one-idea Short has no card.
8. **Talk to one friend**: B1 English, short sentences, "you" and "we", at least 155 words a minute.

## Set up

1. Run `${CLAUDE_PLUGIN_ROOT}/scripts/video-plugin.sh`. It prints the folder of the video-generation plugin;
   `<video plugin>` below is that folder.
2. Run `<video plugin>/scripts/workspace.sh <workspace>` (the user's is `~/Documents/explanations`) and fix what it
   reports. Pictures need `atelier` and the `codex-image` conduit; a Speechify channel voice needs the env var
   `SPEECHIFY_API_KEY`; stock footage needs `PEXELS_API_KEY` or `PIXABAY_API_KEY` (free keys).
   The helpers (`scene-coder`, `video-builder`, `video-reviewer`) come with the workspace and load only when a session
   starts: if they are not among the agent types you can start, stop and ask the user to start a new session in
   the workspace. Never run their prompts as `general-purpose` agents (about 62k tokens each at the start, not 13k).
3. Read `<video plugin>/docs/pipeline.md` and `<video plugin>/docs/tools.md`. Then, for each look you will use:
   - **explainer**: `<video plugin>/skills/explainer-video/references/` media.md, scene-agents.md, script-review.md, claim-review.md
     and review.md, and channels.md for a channel. Not that skill's SKILL.md: it is for long videos.
   - **sketch**: `${CLAUDE_PLUGIN_ROOT}/skills/sketch-video/SKILL.md`.
   - **story**: `${CLAUDE_PLUGIN_ROOT}/skills/story-video/SKILL.md`.
   - **cutout**: `${CLAUDE_PLUGIN_ROOT}/skills/cutout-video/SKILL.md` and its example.
   - **particles**: `${CLAUDE_PLUGIN_ROOT}/skills/particle-video/SKILL.md` and its example (its `ace.tsx` first).
   - **diagram**: `${CLAUDE_PLUGIN_ROOT}/skills/diagram-video/SKILL.md` and its example (its `index.tsx` first).

## The brief

How many Shorts, for which channel or topic, in which language. Defaults: five Shorts, English. A channel's Shorts
follow its profile (`src/channels/<channel>.json`); a topic without a channel is for a curious adult, with the default
voice. Say what you chose.

A channel's batch is one series, `<channel>-shorts-<yyyy>-w<nn>` (ISO week); Shorts on a topic go in a short
lowercase series of their own. Ids are `01-<name>`, `02-<name>`, and so on.

## The ideas, the one stop

0. **Look back.** `python3 scripts/variety.py <channel>`: how the last ten Shorts opened, ended, looked and sounded, what
   is used up, the user's scores with their reasons, and how many free-lane Shorts are due.
1. **Pick the ideas.** The channel's topic list `src/channels/<channel>.topics.md` first, then your own, none the
   channel has made already (look in `src/videos/<channel>-*`). An idea is one question with a surprising, true
   answer that 45 seconds to 2.5 minutes can give; pick its length (rule 1).
2. **Pick the look of each**:

   | Look | Best for | Starts with |
   |---|---|---|
   | explainer | a machine, a process, a number that needs 3D, real footage or a moving diagram; news about a game, a film or a product | `new.py explainer-short` |
   | sketch | the body, a habit, an everyday thing told simply in drawings | `new.py sketch` |
   | story | a case, a person, a moment in history | `new.py story` |
   | cutout | the people of a story (one to three characters) acting out an everyday question, a habit or a money decision | `new.py cutout` |
   | particles | what happens inside the body or a thing you cannot see: organs, vessels, cells, drugs and molecules in 3D, printed in dots | `new.py particles` |
   | diagram | how a piece of software, a service or a system works: its parts in boxes for where they live, arrows with moving packets | `new.py diagram` |
   | free | what none of these can show or tell: a look of its own, about two Shorts in ten (pipeline.md, "The free lane") | `new.py free-short` |
   | reallife | everyday psychology acted out by real-looking people: photoreal Codex frames animated as Colab clips, research on white cards with their source | `new.py ad` (the recipe below) |

   **`"short_look"` in a channel's profile is its default look: about eight Shorts in ten.** The other two go to the free
   lane, or to another look of the table when it explains the idea better. The same look does not mean the same video:
   the form, the opening, the layout, the camera and the music change with each idea.
   **`"reallife"` (Inner Mechanics, since 2026-11-02)**: script type `ad`, photographic Codex frames from `art.py` with `ref: hero` so the same people
   and room stay in every clip, Colab LTX image-to-video clips of about 7 s, and the series' `figures.tsx` cards
   (copy it from `src/videos/inner-mechanics-reallife/`) for what studies and books found, each with its source.
   The example is `src/videos/inner-mechanics-reallife/02-sorry-full`. Footage always moves: one clip per 7 s of
   measured voice, never a held last frame. Clips mean a GPU session for the batch.
   **`"cutout"` (Dollar Mechanics)**: the cutout look, with new characters in each Short in the channel's colours (the
   user, 2026-10-31). **`"particles"` (Cell to Cure)**: the particle look (the user, 2026-10-31, after the blood pressure
   pills Short). **`"diagram"` (Signal Over Hype)**: the diagram look (the user, 2026-10-31, after the DeepSeek
   Super-agent Short). The user made these defaults, and not fixed rules, on 2026-12-21. A channel with no `short_look`
   mixes looks across a batch.
3. **Research** each idea enough to source its riskiest claim.
4. **Write `src/videos/<series>/ideas.md`** as `references/ideas.md` shows, with three directions for each idea, send it
   with a short message (the titles, your pick for each, looks and lengths, the clips and GPU time if any) and stop. If any idea needs Colab clips, say so; start the
   notebook yourself when you can (video-generation `ai-clips` skill, Stage 2), else ask for its URL and key now,
   once for the batch.
5. The user answers by number and letter ("1B, 2A, replace 4"): approved, changed or replaced. Apply each change, send again only what changed, until
   every idea is approved. Nothing is built before that. **The approval is also the go-ahead to upload those Shorts
   as private videos** at the end; never public, unlisted or scheduled unless the user asks.

## Each Short, with no other stop

```bash
python3 scripts/new.py <explainer-short | sketch | story | cutout | particles | diagram | free-short> <series>/<id> "<title>" [--channel <channel>]
```

With `--channel` the script takes the channel and its voice and speed; the sketch and story looks keep their own
paper and pictures, and a cutout Short designs its own characters. Then:

1. **Script** in script.json, and the sources: `facts.json` (explainer, diagram) and `references.md` (every look; a fiction
   story has none). Write the direction's form (`"form": "a race"`). Keep `"channel"`, `"made"`, `"voice"` and `"speed"` as
   new.py wrote them.
2. **Blind script review**: a `video-reviewer` with only script.json, facts.json, script-review.md and the profile's
   `review` rules; at the same time the claim review (a `video-reviewer` with only script.json, facts.json and
   claim-review.md); the second fact reviewer when the profile asks. Fix what they find before the voice.
3. **Voice and length**: `npm run -s tts <series>/<id>`, `.venv/bin/python scripts/align.py <series>/<id>`, then
   `python3 scripts/check.py <series>/<id>`. Do not go on until the length, the pace (for a channel explainer) and the
   repeat check pass: a Short too close to the last ten needs another opening, form or ending now, not other words.
4. **Pictures and motion** as the look's guide says: `art.py` (look at every picture), Colab clips from the batch's GPU
   session (about 7 seconds each), 3D in three.js, and real footage through `scripts/footage.py`: stock, an official
   trailer, gameplay or a YouTube excerpt, always without its own sound (media.md, "Real footage"; sketch and story
   import `Clip` from `src/kits/ad.tsx`). Someone else's footage only in a Short about that work, 8 seconds a piece at
   most, and only in a Short of 60 s or less (rule 1). The first scene is the strongest moving picture of the Short.
   **Rough cut first**: the opening and the hardest scene, with their real pictures and sound, then
   `scripts/scenes.sh <series>/<id> index.tsx <scene> --motion --strict` on both. Watch them as a stranger with a thumb on
   the screen. If the opening does not hold you or the hard idea is not clear, change it before the other scenes. A
   free-lane Short starts smaller still, as a 20-second test the user sees.
5. **Scenes**: in the explainer look one `scene-coder` writes them (scene-agents.md); sketch, story, cutout,
   particles and diagram scenes follow their skill (cutout and particles pictures come from `cutout_draw.sh`, not `art.py`).
6. **Check and look**: `check.py` at 0 problems, `node scripts/stills.mjs <series>/<id>`, and read every sheet; the
   first tile is the first frame. Then the focus check of `<video plugin>/skills/explainer-video/references/review-loop.md`:
   the look's 5 to 8 focus moments at full size, looked at by you and by one `video-reviewer` with only those frames,
   one round. No review of every sheet.
7. **Render**: `scripts/build.sh <series>/<id>`, one render at a time, in the background. It ends with `qc.py`, the
   check of the finished file: fix what it finds, or explain it in the report. Flicker (3D and particle Shorts) is
   never left: step 6 of review-loop.md.

**A batch.** For two or more Shorts, give each one to a `video-builder` agent (never a `general-purpose` agent with
its prompt: step 2) with `references/builder-brief.md`
filled in. Start at most three at once: the speech check of `align.py` is what the Mac runs slowest. You run the
batch's clips in one GPU session right after the approval, and the renders yourself, one at a time, as each builder
reports ready; look at its first sheet and its report before you render. Before each render, make the sounds in its
`sounds-wanted.json` (`scripts/sfx.py missing <series>/<id>`; pipeline.md, Sound effects) in your GPU session.

## Publish and upload

1. Each Short has `publish.json` beside its script: `{"title": "...", "intro": "One or two plain sentences.",
   "tags": [...]}` (title at most 100 characters; `"synthetic": true` only when a realistic AI person, place or event
   is shown). No thumbnail: YouTube shows a frame of a Short; the user sets it in Studio if they want another.
2. `python3 scripts/publish.py <series>` writes `videos/<series>/publish.md` (description: the intro, every source,
   the channel's note, #Shorts). Fix every problem it reports.
3. A channel's Shorts go up private: `python3 scripts/upload.py <series>` (a dry run of every file), then
   `python3 scripts/upload.py <series> --execute` in the background. It writes the YouTube IDs to
   `videos/<series>/upload/ids.json` and skips what is up already. A Short without a channel stops at publish.md: there
   is no channel to upload to. More on both: `<video plugin>/skills/youtube-publish/SKILL.md`.

## Report

For each Short: the file and its length read from the file (`ffprobe`), its private YouTube link, its look and why,
what the reviewers found and what you fixed or left, any claim or picture you could not confirm, and the two or three
moments you are least sure of (motion and tone nobody has seen or heard yet). Then the GPU time and anything the
guides got wrong or made you guess. End with one question: a score from 1 to 5 for each, and why. Save each answer:
`python3 scripts/variety.py rate <series>/<id> <1-5> "<their words>"`.
