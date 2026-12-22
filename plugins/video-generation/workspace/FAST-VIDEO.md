# Editing a video

Run commands from the workspace. Set `v` to one `series/id`. A bare series passed to the builder selects **all** its scripts.

```bash
v=claude-architect/01-choosing-models
scripts/build.sh "$v" --plan
scripts/build.sh "$v" --voice-only --offline
python3 scripts/brief.py "$v"
python3 scripts/brief.py "$v" ask1 --words
python3 scripts/brief.py "$v" ask1 --api kit
python3 scripts/brief.py "$v" @2.5 --source
scripts/scenes.sh "$v" index.tsx ask1 --compact
scripts/scenes.sh "$v" index.tsx ask1:3
```

The plan is read-only. The voice command writes timing and clips and reports speech flags. Listen to them. `--offline` blocks cloud speech requests and tells the model loaders to use local files. Run it after installing the voices and models. For an approved cloud voice, leave that flag off. Prepare independent art, page captures and footage while the approved narration runs.

### Start with feedback at a timestamp

```bash
scripts/scenes.sh "$v" --focus @23.5 --motion --strict
```

One command finds the active narration line, shows related code, makes a compact overview and renders the same interval to an MP4 with sound. The picture and motion passes share a browser and a bundle when their scale matches. `--strict` returns an error on layout or draft QC findings. The full report and media remain available. Use `--changed` on later rounds to list only changed media. For sparse changes the compact view shows just the changed tiles, in order, and names the original full sheet. It keeps every diagnostic.

Omit `--motion` for just the brief and pictures. For a silent hold or an explicit scene name the selection covers that scene. A timestamp selects a line, including the first line during lead-in. For a single exact frame, run `scripts/scenes.sh "$v" index.tsx @23.5`. Motion, composition-wide checks and editorial review still matter before release.

## Send less to the scene author

- The outline lists scene ids, absolute start times, lengths and source locations. Select a scene or chapter file for its lines and adjacent transitions. Add `--words` for exact local word starts, `--api Label Stage` for prop types and signatures, or `--lines 2-4` with one scene for a small fix. Line numbers start at zero. Keep the complete script, sources and claims in the editorial and fact reviews.
- Use `python3 scripts/brief.py "$v" --api kit` for the list alone. Add a scene id before `--api` to include its brief. The list shows exports from the active kit, engine and available series and video helpers. Each file heading is followed by line numbers. A bare name is a pointer to an untyped or computed value. Request the specific declaration or a relevant example when the signature is insufficient. For an original drawing, first decide which visual explains this moment.
- Add `--api used` to a selected scene or chapter to see direct JSX and function signatures with their source lines. Local aliases and imports take priority over same-named helpers in other kits. For wrappers, re-exports and dynamic calls, follow the declaration in the file. No project code runs during this lookup.
- To investigate feedback at a specific time, pass `@23.5` or `hook:2.5` to `brief.py`. It selects the line active on that frame, the first line during lead-in, or the hold for silent scenes. `--source` includes the scene declaration. `--find "Label"` shows matching source lines and two lines on each side. These excerpts help locate code. Check helpers and callers, especially for shared components and localized copy.
- For a channel, run `python3 scripts/variety.py <channel>` first: it lists what the last ten videos did and what is used up. After voice, build the opening and the hardest scene before the others and watch both with `--motion --strict`. A weak idea is cheap to change there.
- Start new projects with `python3 scripts/new.py`. After voice, preview a chapter split with `python3 scripts/chapters.py "$v"`. Optionally name the first scene of each later chapter in script order. Add `--write` only on a new video with no entry or an untouched generated starter. Replace **every** `UNFINISHED_SCENE` function. A targeted check can run while other chapters are still being drawn.
- For math exams with a shared `Ask` layout, `--exam` builds the two-line `q1` or `ask1` cards from the narration. Write each explanation, diagram and recap for its own question. Explainers, original explainer Shorts, math, ads, sketches, stories and particles support chapter files. Keep the specialized starters for news, apps, cutouts and diagrams, `podcastVideo` for podcast episodes and `short.py` for cuts of a long video.
- For a recurring math diagram, exam answer or explainer sequence, add `--plan FILE` after voice alignment. The [scene plan examples](examples/scene-plans/README.md) show how to choose a drawing and time it to exact words. Preview the hardest scene before repeating it. `--write` creates editable chapters once. `--revise SCENE` updates one untouched generated drawing and its sound. `--emit` prints a standalone module and `--questions` suggests focus frames. Keep custom drawings and all usual review steps.
- Set `VIDEO_QUEUE_TIMES=1` to log time waiting for locks on speech, previews and builds. Cache hits and waiting for a browser are separate from drawing time.
- After changing the source voice or facts, recut its Shorts with `short.py ... --again`, then run the Short's voice step and inspect its upright layout. A verified cut carries the original word times and speech flags. A cut without proof is aligned from its recording.

## Review the change

```bash
scripts/scenes.sh "$v" index.tsx --check-only --strict
scripts/scenes.sh "$v" index.tsx --compact --changed
node scripts/render.mjs "$v" --draft --range 2:5 --qc
```

The first command checks dependencies, cues, layout and the full timeline without saving images. Editorial findings such as a short runtime still produce revision previews and a failing exit status. Invalid cues, missing evidence and incomplete selected scenes block the preview. `--strict` returns a failure on visual findings. Open the printed log or use `--verbose` for details. A scene list narrows the pictures and omits the dead-screen scan. Use `@2.5` for an absolute timestamp, including silent holds. One exact moment produces a full-resolution image. `--changed` filters the list of paths, keeping all findings. Full sheets, `--compact` overviews and the layout report share one picture pass. After a compact preview, drop `--compact` to open the large version without rendering again. A layout run keeps images and footage mounted so it can measure text that they move. It discards the captured frames. If you already intend to look at the pictures, use `--compact --strict` for both tasks in one pass. Use `--fresh` to repeat the check from scratch.

For an overlap, clipped label or safe-area error, add `--boxes` to the same request. A verified preview already contains those measurements. Each line gives a sampled scene time, absolute frame number and the untrimmed text rectangles in frame pixels `[left,top,right,bottom]`. For example, `overlap 120×24 px` is the intersection of the rectangles. The layout detector separately allows for space above and below the ink. Moving groups and camera scaling can change the result at other frames. The report shows the largest sampled overlap or boundary violation per scene and issue, up to six examples. Use `--verbose` for the rest. Rerun the checks after editing and inspect the native frames for legibility, contrast, formulas, strokes and motion.

Drafts are half size. `--scene ask1` can replace `--range`. Use `--sample --range 2:5` without `--draft` for an isolated final-quality comparison. A draft or sample never becomes a finished part.

### Compare several revisions

If you inspected a sheet and want to track later fixes, save a fixed reference with that first preview.

```bash
scripts/scenes.sh "$v" index.tsx ask1 --compact --strict --baseline
# Copy the printed ID into ref, then use it after the edits.
scripts/scenes.sh "$v" index.tsx ask1 --compact --strict --since "$ref"
```

Use the same video, selection and scale. Omit `--compact` on both commands for the original sheet tiles. `--since` compares with the chosen reference every time, even after a failed check or someone else's preview. It can group the changed tiles into a smaller PNG. `--changed` compares with the immediately preceding preview for that selection. A lost reference, different timestamps or incompatible sheets cause the complete selection to be listed again.

An ID records the pictures, with no claim that anyone reviewed them. Only reuse your own reference after viewing the original pictures. New reviewers need the surrounding shots. Always use complete sheets for final checks and separate native frames for fine details. Neither comparison checks motion between samples. To measure the compact images listed, run `.venv/bin/python scripts/bench.py "$v" --sheets --picks ask1 --since "$ref" --resume`.

### Inspect fine details

Ordinary multi-frame requests make half-size tiles. For small text and other details, request individual full-size PNGs in one batch. These images have no timestamp over the picture. Layout findings still refer to the original frames.

```bash
scripts/scenes.sh "$v" --native title:2 ask1:3 @23.5
```

For a blind review, write a text file with one timestamp and one question per line. Use the actual moments that matter to this video. A short example follows.

```text
title:2 Is the title clear against its background?
ask1:3 Can every word of the question be read?
```

```bash
scripts/scenes.sh "$v" --review questions.txt --strict
scripts/scenes.sh "$v" --review questions.txt --strict --changed
```

The command prints the path of a JSON list under `out/stills/<series>/<id>/native/`. Give the reviewer that list and the appropriate checklist. It preserves question order, including multiple questions about one frame. Keep the first full review. After a fix, inspect each changed picture and its neighbors. Both native modes check only the requested moments. Run all sheets and the whole timeline separately before release.

### Check one line or several edits

Use the same selector for text, pictures and motion. In a cutout with one continuous scene called `all`, choose `'all#3'` to see just the fourth line. `'all#3-5'` includes lines 3, 4 and 5. The selection begins at the first voice cue and ends immediately before the next line or at the end of the scene. For a silent scene, choose a timestamp or a range.

```bash
python3 scripts/brief.py "$v" 'ask1#0' --words
python3 scripts/brief.py "$v" 'ask1#0' --cues
scripts/scenes.sh "$v" index.tsx 'ask1#0' --compact
scripts/scenes.sh "$v" index.tsx 'ask1#0' --motion --strict
```

For a timing fix in a busy scene, try `python3 scripts/brief.py "$v" 'ask1#0' --cue-index`. It lists the cue definitions and the line numbers where each name appears, including nearby cutout modules. The numbers after a name refer to source lines. If you need the code at those locations, use `--cues` with the same timestamp or line range. It prints numbered references such as `line[3]`, `said(words, 3, ...)`, local word helpers, named beat references in neighboring UI modules and global `W('hook', 3, ...)` calls. A small title or question card without a named cue appears in full. This is a navigation aid. Read nearby code for computed timings, earlier motion and effects that continue past the line. If there is no direct match, use `--find` or `--source`.

`--motion` renders a half-size MP4 with sound. Give it one scene, one line range or one timestamp. A timestamp expands to its narration line or the whole silent scene. Without a selector it renders the whole draft. `--strict` runs draft media QC. Repeat requests can reuse the verified MP4 and passing QC. This also works for a targeted draft after an isolated display edit in a different scene. Shared code, timing or sound changes invalidate it. Use `--fresh` to regenerate it. This step checks motion and audio. Run the full sheet check and final QC separately.

For several checks while editing one file, run `scripts/scenes.sh "$v" index.tsx --session` in a terminal. Type requests as you work, one per line. For example,

```text
ask1 --check-only
ask1 --compact --changed
ask1:3
ask1#0 --motion --strict
--all --strict
:quit
```

The session rechecks the inputs each time. It keeps one browser and one bundle at a time. Changing the source rebuilds the bundle. Changing the scale or asking for `--fresh` restarts the browser. The session runs in the foreground and closes on `:quit` or end of input. Check each printed status. The process exits with a failure if any request failed, even when a later request passed.

## Finish and verify

```bash
scripts/scenes.sh "$v" index.tsx
scripts/build.sh "$v" --offline
```

Inspect all sheets, full-size focus frames, motion, credits and speech. Follow the format's independent review and safe-zone checks. The build writes `videos/<series>/parts/<id>.mp4` and its SRT. It checks mix, captions and final media, including flicker, freezes, silence and loudness. Inspect the rendered result. Fix or account for every finding. A failed QC leaves the series join untouched. Repeating the same build can replay the visual findings and still returns a failure. `--force` runs a fresh scan. Only for an intentional visual effect, inspect the flagged frames, fill in a reason per finding in the printed `qc-review.json` and explicitly rerun with `--review-qc`. This records a local exception for that exact cut. Audio failures always require a fix.

Use `--parts-only` to skip joins. A complete group of verified parts of the same dimensions produces a chaptered join. A skipped join leaves the previous file in place. Read the message before handing it off. `scripts/stitch.sh <series>` can finish known renders. For legacy or stale raw files, run the builder on the named parts first. A missing membership record or a removed chapter protects an existing join. Check the complete chapter list, then use `scripts/stitch.sh <series> --force` only when you intend to replace that cut. Picture dimensions, range and timing must agree.

A join checks chapter order and times, video and audio formats and packet counts. With PyAV it also compares ordered picture and audio payloads against the parts. Incomplete membership, incompatible parts or failed checks leave the destination in place. If the existing cut has no verifiable chapter list, inspect it and the new membership before requesting a forced replacement.

## What can be reused

Receipts and stage logs live under `out/build/`. On the first build, the voice step rechecks takes without audio hashes locally and may adjust their word times. It keeps existing takes when their speaker and language match. An unmarked Spanish or custom Phonon voice may need fresh synthesis. The same applies to a WAV without a matching timing entry. Before replacing those files, the builder saves the existing narration and any timing file under `out/voice-backups/<series>/<id>/` and prints the folder. Review the new takes and retain the backup before clearing `out/`. The same Libra line keeps its selected seed during language migration. Use `--offline` to prevent chargeable requests. A cloud-only take that needs replacing will stop with an explanation.

Alignment groups up to eight videos at a time, checks uncertain lines with the larger local model and writes each completed timing file atomically. Rerun the same command after an interruption. MLX Whisper 0.4.3 reuses one identical audio window during the larger model’s word timing pass. Set `VIDEO_WHISPER_REUSE=0` to disable that optimization. Other versions use their default alignment path.

Shared code, media, timing changes and ambiguous edits normally trigger a full picture render. Runtime scene order, duration and narration starts must agree with the script and timing on disk. A private scene's text, color or geometry can change without replacing other closed H.264 groups. The whole audio track stays intact. The analyzer also recognizes diagram headings, walkthrough captions and pan positions, generated Shorts with verified source maps, and clips known to be muted. Distant edits can use separate ranges. Builds print the number of frames replaced or the reason for a full render. The full finished part still goes through QC. The first build following this pipeline upgrade needs one complete render. `--force` bypasses build receipts while retaining voice takes and protecting prior chapter membership. Remove a particular take only when you intend to regenerate it.

On this Mac, full builds can mix engine narration, sound effects and music while the browser draws. The fast path checks the installed renderer, browser and media versions, each input and its timing, and the risk of clipping. Unsupported formats, overlapping duplicates or scene audio use browser mixing. Both paths produce a complete soundtrack and use the same mastering and QC. Set `VIDEO_SCORE=0` to select the browser explicitly.

For math and exam videos, changing a single spoken line can redraw just its scene. Use the normal build command. This requires a previous complete build with verified sound, simple scene-local code, unchanged pace and assets, and a new mix covering the entire video. The builder shifts the retained frames by the duration change, verifies their packets and timing, and rebuilds captions. Check the new take, any word cues, and the transition into the following scene. Use `VIDEO_RETIME=0` to disable this optimization. A full render is automatic when the proof fails.

For photographic story scenes the renderer includes the previous and next shot to give the encoder context. Only complete keyframe groups inside the edited range replace the original. The extra frames count toward the limit for switching to a full render. In the build timing log, `frames_rendered` includes that context and `frames_replaced` counts the frames kept from it. Inspect texture and sharpness on both sides of a cut.

For a long scene with independent text labels, the renderer can track when each label actually draws. It checks the component's early return and records the visible frames for each call, so identical words at two positions stay separate. This currently covers direct text children of compatible explainer kit components. Missing evidence uses the whole scene. An ambiguous state write uses the whole video. Extra closed keyframes can increase file size. Set `VIDEO_OVERLAY_TRACE=0` to disable the extra keyframes and tracking. Keep the setting consistent across builds.

For a continuous cutout, try `scripts/scenes.sh "$v" --focus @42 --motion --strict` when revising a beat. During a full build the renderer can record when individual shapes and labels appear. A later change to just a supported label or geometry reuses frames outside the affected keyframe ranges. The camera and word clock continue across those ranges. Changing a cue, guard, pose list, helper or camera still requires a full render, as does a missing or ambiguous trace. This works for a subset of single-file cutouts. An unrecognized layout keeps the ordinary full render and all review steps.

The movie renderer reads local PCM headers to stop requesting ended speech and effects. It preserves explicit trims, the full music track and cross-scene tails. Files with uncertain durations follow normal playback. In `out/build/logs/<series>/<id>/`, `render.json` records the capture mode and timing for a new render. A picture patch requires verified shared-memory capture on both runs. `scan.json` reports how much of the picture the last QC run decoded and why a full scan was necessary. Changes to an uncertain frame range trigger full scanning. The rolling motion tests always cover the complete part. When the AAC packets, timing, decoder settings and measurement code still match, QC can reuse verified loudness, peak and silence measurements. It evaluates every finding against the current thresholds and scene times. An existing flicker strip can be reused only when its image bytes and every contributing group of frames still match. A missing or edited strip is regenerated. The `strips_reused` count appears when a scan finds flicker. See `sound_reused` in `scan.json` for this decision on an incremental scan. `--force` measures the whole picture and audio again.

When a spoken edit shifts later scenes, QC can reuse picture measurements only for verified, unchanged groups of frames. It rescans both sides of the edit, shifts disjoint freeze and black intervals, and runs motion checks across the whole timeline. It measures the new audio and regenerates any flicker strips. Uncertain boundaries or detector state trigger a full scan.

For a new render of at least 20 seconds, the last part in a batch can scan every picture while mastering normalizes the sound. This runs only when mastering copies the picture. QC compares the master's picture packets, decoder settings and timing with the scan, measures the mastered sound and extracts evidence from the finished part. If anything differs or the scan fails, QC checks the master again. In `out/build/logs/<series>/<id>/times.json`, `picture_scan` overlaps `master`. Use the wall time for the total. Set `VIDEO_QC_OVERLAP=0` to run those stages in sequence. `--force` always checks the finished file independently.

For troubleshooting, `VIDEO_SCENE_IDR=0` lets x264 choose all keyframes. `VIDEO_BUNDLER=webpack` selects the previous bundler. `VIDEO_ALL_ART=1` and `VIDEO_ALL_AUDIO=1` expose the full inventories to custom compositions that use computed paths. Keep those settings consistent across previews and builds.

```bash
.venv/bin/python scripts/bench.py --check --tokens --kit
.venv/bin/python scripts/bench.py "$v" --cue-lines --tokens
.venv/bin/python scripts/bench.py "$v" --coverage
.venv/bin/python scripts/bench.py "$v" --preview --sample 2:5 --rounds 3
.venv/bin/python scripts/bench.py "$v" --sheets --picks @0 @1.6 @3.2 @4.9 --rounds 3
.venv/bin/python scripts/bench.py "$v" --motion --picks @2 --rounds 3
```

Results go to `out/bench/`. `--kit` compares the selected source files with the signatures in `--api kit`, counted once per video. An unavailable lookup is charged at the size of the original files. `--cue-lines` compares a separate request for each spoken line with repeating the scene declaration each time. It counts the full declaration on a miss. Omit `--tokens` for character counts without the optional `tiktoken` package. Token counts describe the selected text input only. The source comparison counts the full module where a scene is defined and the actual output of `--source`.

Preview benchmarks start fresh, then allow reuse. `--fresh` forces every round. After a real edit, repeat the same picks with `--resume` to measure just the revision. The JSON retains logs and timings even for failed checks. `--sheets` records the paths listed, bytes and pixels for the compact images (including changed tiles) and their original sheets. These numbers describe the images offered for review. They do not measure whether anyone opened them or how many tokens a provider billed.

`--coverage` runs scoped type checks and counts scenes eligible for local picture edits. The actual edit must still pass the dependency, keyframe and packet checks. Use a scratch copy for `--build` measurements because they write real parts and timing. `npm run check` checks the entire workspace. `npm run check:tools` checks the JavaScript renderer and preview tools.
