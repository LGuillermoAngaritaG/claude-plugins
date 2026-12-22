# Tools

Every step of making a video has a tool. Use them before writing a script of your own. All workspace tools run from the
workspace folder; each prints its usage when run without arguments.

## In the workspace (`scripts/`)

Use `python3 <plugin>/scripts/guide.py start` for workspace setup. Replace `start` with `writer`,
`voice`, `scene`, `fix`, `sound`, `series`, `finisher` or `release` for that stage's instructions.
The command reads the relevant sections of the original guides with source line numbers.

Start with [Editing a video](../workspace/FAST-VIDEO.md) for the short authoring loop. Direct
voice and stills commands below are also available for troubleshooting individual stages.

| Tool | Does | When |
|---|---|---|
| `python3 scripts/new.py <type> <series/id> "<title>" [--channel <name>]` | Starts a video folder: `script.json`, an `index.tsx` with the right look and placeholder scenes, empty `timing.json` and `art.json` (and `facts.json` for an explainer); types `math`, `sketch`, `story`, `cutout`, `particles`, `diagram`, `ad`, `app`, `explainer`, `explainer-short`, `news`, `free` and `free-short` (a look of its own, pipeline.md "The free lane"), and any look that became a kit in `src/kits/`; `--channel` makes it for a channel of `src/channels/` | First step of every new video |
| `python3 scripts/variety.py <channel>` | What the channel's last ten long videos and Shorts did (opening, ending, form, look, music), what is used up, the scores, how many free-lane videos are due | Before directions, outlines or ideas |
| `python3 scripts/variety.py check <series/id>` | Is this video too close to the last ten? `check.py` runs it too | After the script |
| `python3 scripts/variety.py rate <series/id> <1-5> "<why>"` and `stats <channel> <export.csv>` | Saves the user's score in their words, and YouTube Studio's numbers (Analytics, Advanced mode, Export current view), in `src/channels/<channel>.scores.json` | When the user has watched a video; when they give an export |
| `scripts/build.sh <series/id> --plan` | Lists stale stages without generating media | Before a batch or after an edit |
| `scripts/build.sh <series/id> --voice-only` | Prepares narration, word times and the speech check. Add `--offline` for installed local voices | After script approval |
| `scripts/scenes.sh <series/id> --focus @23.5 --motion --strict` | Show a narration line and its code, overview, moving preview and draft QC | Investigate feedback at one timestamp |
| `python3 scripts/brief.py <series/id> [scene or file.tsx]` | Outline or focused narration, exact cues with `--words`, line range with `'hook#1-3'`, `@seconds` for a reported moment, `--cue-index` for definitions and use locations, `--cues` for the matching lines of code, `--source` for a declaration, `--find` for nearby lines and `--api` for helpers | Give a scene author a narrow task |
| `python3 scripts/brief.py <series/id> <scene> --api kit` | Exports from the kit, engine and shared helpers with locations | When a scene has no calls yet |
| `python3 scripts/brief.py <series/id> <scene> --api used` | Direct component and helper signatures with prop types and source locations. Name specific helpers in place of `used` to look them up | Before opening an entire kit |
| `python3 scripts/chapters.py <series/id> [chapter starts] [--exam] [--write]` | Preview the split or create a typed scene map, files and exam question cards | New videos before hand coding |
| `python3 scripts/chapters.py <series/id> [--exam] --plan FILE` | Validate spoken anchors and drawing times. Add `--write` once on a new entry, `--revise SCENE` for one untouched generated scene, `--emit` for a separate TSX module or `--questions` for review frames. See `examples/scene-plans/README.md` in the workspace | After alignment for recurring math, exam and explainer scenes |
| `scripts/scenes.sh <series/id> index.tsx [scene ...]` | Type-check imports, check cues and inspect sheets. Flags include `--check-only`, `--compact`, `--changed`, `--strict` and `--fresh`. Use `'hook#1'` for line 1 or `--session` for successive checks. For the same author, `--baseline` saves a fixed sheet reference and `--since ID` lists later changes. `--motion --strict` previews sound and movement with draft QC | While editing, then the whole video |
| `scripts/scenes.sh <series/id> --native @0.5 hook:1.8` | Separate full-resolution PNGs with no label over the picture | Small text, captions, fine details |
| `scripts/scenes.sh <series/id> --review questions.txt` | Native PNGs and an ordered review list. One timestamp and question per input line | Focus check and blind review |
| `.venv/bin/python scripts/bench.py --check --tokens --kit` | Measure brief size and script findings. `--coverage` also checks types and counts scenes eligible for local edits. Add named videos with `--preview --sample 2:5 --rounds 3` to time them. `--sheets` measures review images, `--motion` measures drafts. Use `--picks @2` for a targeted review | Before and after pipeline changes |
| `node scripts/shots.mjs <series/id> [name ...] [--again]` | Screenshots of the real web pages a news briefing shows (`"shots"` in `script.json`), with the box of the words to mark, into `public/art/<series>/<id>/shots/` and `shots.json`; reports a page that blocks it or lacks the words | After the story list is approved |
| `node scripts/capture.mjs <series>` | Films a real app for an ad: runs `src/videos/<series>/capture.mjs` in a headless browser and saves each screen with the boxes of the parts to point at, into `public/art/<series>/screens/` and `src/videos/<series>/screens.json` | Before the script of an `app` ad, and when the app's page changes |
| `.venv/bin/python scripts/screens.py <series> [top height] [names]` | All the filmed screens on one sheet, `out/screens/<series>.png` | After every capture |
| `npm run -s tts <series/id>` | The local voice (Phonon in English on the GPU, Kokoro in Spanish), one clip per line, `timing.json`, the timing table. `-- --phonemes` shows what every line reads, `-- --hear "..."` what Whisper hears in one phrase, `-- --say-es "..."` the Spanish phonemes | After the script, and after every script change |
| `.venv/bin/python scripts/art.py <series/id>` | Pictures from Codex for sketch, story, ad and explainer videos, three at a time; `"ref"` keeps a person or a place from an earlier picture | After `images` are written |
| `.venv/bin/python scripts/voice.py <series/id>` | A Google Cloud voice (Gemini TTS with a style in words, or Chirp 3 HD) as `voice.wav`, read in takes of about a minute, for scripts with `"google"`; only when the text or style changed. A new take that fades or moves in pitch is read again (up to three readings, the steadiest kept). `--try "a line" --voice Kore --style "..."` compares voices | Before `align.py`; the build runs it |
| `.venv/bin/python scripts/align.py <series/id>` | Word times for captions and `said()`, cuts a `"recording"` into lines, and the speech check (words Whisper did not hear; a larger model gets a second listen to every flagged line) | After the voice |
| `python3 scripts/take.py <series/id> <files or folder>` | Joins voice lines made one at a time (Chatterbox, ElevenLabs) into `voice.wav` at the level of the local voice, and names it as the `"recording"` | When the voice is not the local one |
| `python3 scripts/clips.py <series/id> jobs` | Writes the Colab jobs for the clips, the music and the sound effects listed in `script.json` (`"style"`, `"clips"`, `"music"`, `"sfx"`); a transparent drawing becomes a start frame on white | Before a GPU session with the `ai-clips` skill |
| `python3 scripts/clips.py <series/id> import <dir>` | Brings the clips, music and effects from `studio.py run` into `public/art/<series>/<id>/` under fixed names (`clips/<name>.mp4`, `music.mp3`, `sfx/<name>.wav`) | After each GPU run, and after redos |
| `python3 scripts/footage.py <series/id> search pexels\|pixabay "<words>"` or `search steam <appid>` | Real footage to choose from: stock in the video's shape (keys `PEXELS_API_KEY`, `PIXABAY_API_KEY`) or a game's Steam trailers, with thumbnails in `out/footage/` | When a moment needs the real thing filmed |
| `python3 scripts/footage.py <series/id> get <name> <ref> [--from S] [--seconds N] [--focus F]` | Brings one piece in (stock, a Steam trailer, a YouTube excerpt through `uvx yt-dlp`, or a file of yours with `--credit` and `--license`): cut, no sound, cropped to the frame, `public/art/<series>/<id>/footage/<name>.mp4`, and where it came from in `footage.json` (credited by `publish.py`, required by `check.py`). Someone else's footage: 8 s a piece at most | After `search`, or with a known source |
| `python3 scripts/frames.py <file.mp4> ...` | A row of six large frames per file, `out/frames/<name>.png` | To check every AI clip, or any finished file |
| `python3 scripts/short.py <series/long-id> <short-id> "<title>" <scene> ... [--again]` | Cuts (or with `--again` cuts again) an upright Short out of a long explainer: those scenes, the long video's own voice joined as `voice.wav`, its facts, its references cut to those scenes' chapters, an `index.tsx` that plays its scenes under `EXPLAIN_V` | When the user asks for Shorts from a long explainer; then `align.py`, the checks and the build |
| `python3 scripts/check.py <series/id>` | Scenes match the script (also when they are coded in several scene files), cues land in time and land on words their line says, the look matches the type; for an explainer, every number of the narration is in a claim of `facts.json` with a source, and every source is listed in `references.md` | After writing `index.tsx` |
| `node scripts/stills.mjs <series/id> [scene \| scene:sec \| @sec]` | Contact sheets, first frame first, with the layout checks (text, crossing tag lines, numbers on screen the narration does not say) and the dead-screen check | After every change to the scenes |
| `scripts/cutout_draw.sh <series/id> <name> <ar> <char\|obj\|animal\|person> "<what>" [ref ...]` | One cut-out picture from Codex on a flat ground, in the video's own cast (`character.txt`; after `hero`, the hero is the reference; a second character draws `<who>-hero`, then `<who>-<pose>` uses it); `person` = a real-looking adult for the particle look | Each pose and prop of a cutout Short (shorts plugin, cutout-video); the people of a particles Short (particle-video) |
| `.venv/bin/python scripts/cutout_prep.py <series/id> [--gaps]` | Clears the ground, trims, measures each pose's head, writes `sprites.json` and `out/art/<series/id>/qa.png`; `--gaps` also clears the ground left between arms and body (people of the particle look) | After each round of `cutout_draw.sh` |
| `python3 scripts/sfx.py find <word>` / `add <file> <group/name> "<what>" ...` | Searches the shared sound library; adds a checked sound to it (cut, levelled, in the catalog); `missing <series/id>` lists sounds a video plays that are not made yet (build.sh runs it) | Every sound effect; see Sound effects in the pipeline |
| `python3 scripts/mix.py <series/id>` | How many dB the music bed sits under the voice, and the `vol` to use (aim: about 20 dB) | Any video with a `bed` |
| `scripts/build.sh <series/id> ...` | Verify narration, sources, mix, render, master, captions and QC, then update complete joins. `--parts-only` skips joins | After visual review |
| `node scripts/render.mjs <series/id> --draft --scene <id> --qc` | Motion preview with draft QC. `--scene 'hook#1'` selects a single line. Use `--range 2:5` for absolute seconds or `--sample --range 2:5` for a full-quality sample | Before the full render |
| `scripts/stitch.sh <series>` | Finish verified renders and update complete joins. Rebuild unknown or stale parts with `build.sh` first | Recover from an interruption |
| `python3 scripts/srt.py <series/id>` | Subtitles `videos/<series>/parts/<id>.srt` from the word times | The build does it; upload them to YouTube and LinkedIn |
| `python3 scripts/qc.py <series/id>` | The finished file: sound, loudness, silences, frozen or black picture, flicker (its frames in `out/flicker/`) | The build does it; run it alone after a repair |
| `python3 scripts/safezones.py <series/id> [seconds ...]` | The TikTok and Reels buttons and text laid over frames of the finished file, `out/safezones/` | Upright videos, before publishing |
| `python3 scripts/publish.py <series>` | Titles, descriptions (intro, chapters, every source, the channel's note and about line), tags and file list for every video of the series with a `publish.json`, into `videos/<series>/publish.md`; checks YouTube's limits | When the videos are built (youtube-publish skill) |
| `python3 scripts/upload.py <series> [--joined] [--public] [--execute]` | The series to YouTube as private videos with the user's own uploader: long videos first, then each Short with its long video's link; the uploader's dry run without `--execute`; IDs in `videos/<series>/upload/ids.json`. `--joined`: the videos `join.py` made instead (IDs in `long/upload/ids.json`); `--public`: public, only when the user asked for it | When the user asks to upload (youtube-publish skill, exam-video skill) |
| `.venv/bin/python scripts/join.py <series> [--no-video]` | Joins the parts of a series into fewer videos of `min_minutes` or more (default 10; mid-roll ads need 8): the mp4s back to back with no new render, one `.srt`, chapters named after the parts, sources once, a thumbnail from the first part's title scene, the uploader's metadata; `videos/<series>/long/`. You write `src/videos/<series>/join.json` (keys in its docstring) | An exam playlist, or any series whose parts are too short for ads (exam-video skill) |
| `.venv/bin/python scripts/thumbnail.py <series/id>` | A 1280 x 720 thumbnail: a Codex picture (or one you give) with the title's words drawn in code on its empty third, `videos/<series>/parts/<id>.jpg` | With publish.py |
| `npm run studio` | Remotion's preview of every video in the browser | To watch a video while you work |
| `python3 scripts/review.py serve` and `start / stage / wait / read` | The review page of the `guided-video` skill: the user approves each stage or asks for changes; `wait` prints them as a to-do list | When the user reviews the steps |

## In the plugin (`<plugin>/scripts/`)

| Tool | Does | When |
|---|---|---|
| `<plugin>/scripts/workspace.sh <folder> [--apply]` | Lists or copies the engine into a workspace, installs packages, lists missing tools | Start of every task |
| `python3 <plugin>/scripts/compare.py <old.mp4> <new.mp4>` | Length, loudness, sound and frames of two renders of one video | Before and after an engine change or a Remotion upgrade |

## In the `ai-clips` skill

`python3 <ai-clips skill>/references/studio.py connect | status | load | run | unload | kill`: the Colab GPU server
(video, speech, sound effects, music). Its skill says how; `clips.py` writes its jobs and imports its results.

## A tool you need is missing

Write it, and save it in the plugin so the next agent does not write it again. The installed plugin folder is replaced
by every update, so never write there. The source is the git clone of `LGuillermoAngaritaG/claude-plugins` (on the
owner's Mac: `~/Documents/repos/personal/claude-plugins`; clone it there if it is missing):

1. Put a tool that runs inside a workspace in `plugins/video-generation/workspace/scripts/`, one for the plugin itself
   in `plugins/video-generation/scripts/`. Follow the style of the tools beside it: a docstring with what it does and
   its usage, the standard library where possible, and a small `assert` check or a test in `tests/` when it has logic.
2. Add a row to this file, and a line in the skill that should use it.
3. Commit on a branch (no pushing without the user), then run `<clone>/plugins/video-generation/scripts/workspace.sh
   <workspace> --apply` so the workspace gets it.
4. Say in your report that a tool was added, so the user can review and push it.

A script that only one video will ever need stays in that video's folder.
