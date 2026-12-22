---
name: news-video
description: >
  Makes a daily news briefing (5 to 8 minutes, or the channel's length), landscape: three to five stories in fixed segments ("What actually
  shipped", "Hype check", "Why it matters to you"), each shown on its real web page (a screenshot with the site, the
  date and a marker on the words the voice says), every claim dated and sourced, the local Phonon voice, and one stop
  for the user each morning: the story list. Built on the explainer pipeline and a channel profile (Signal Over Hype).
  Use it for "today's briefing", "the news video", "a briefing on what happened in AI", "the daily video of Signal
  Over Hype". Not for evergreen explainers (explainer-video), equations (math-video) or ads (ad-video).
allowed-tools: Bash(${CLAUDE_PLUGIN_ROOT}/scripts/workspace.sh *)
---

# News briefing

News goes stale in a day, so a briefing is fast and it is right: every story comes from its primary source, every
claim says who claims it and when, and the viewer sees the real page, not a picture of it. Accuracy and speed
together are what make it not slop.

## Rules that matter most

1. **Primary sources only**: the company's own announcement, the paper, the filing, the release notes, the regulator.
   A news site is a lead to the primary source, never the source.
2. **Say who claims it.** "The company says", "the paper reports". A benchmark is the maker's number until someone
   else repeats it. Speculation is said as speculation, or left out.
3. **Every claim has a date** in `facts.json` (when its source was published); `check.py` refuses one without. A
   story older than 48 hours says so.
4. **Show the real page, briefly, then explain.** A page is proof of who said it: two or three seconds, its site and
   date in view, no zoom, never read on screen. Then explain the idea itself, in simple terms for anyone, with figures,
   2D animation and 3D: how it works, what changed, what it means. The video exists to explain, not to show news for
   its own sake. No AI picture or clip of a real person, no Codex drawing of a product or a logo. A Codex picture only
   for a general idea with no real thing behind it.
5. **Quotes are exact**, with their link. Explain every term in plain words, as in every explainer.
6. **One stop:** the story list. Nothing else waits for the user; they watch the finished file before upload.

## Before you start

1. Run `${CLAUDE_PLUGIN_ROOT}/scripts/workspace.sh <workspace>` and fix what it reports.
   Run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/guide.py" start writer`. Read the explainer skill's
   `references/channels.md`. Use `voice --explainer`, `finisher --explainer` and `release --explainer`
   at the corresponding stages for the narration, check and review rules.
2. Read the channel profile (`src/channels/<channel>.json`): its `sources` and `review` rules, its voice.
3. Read `src/videos/<channel>-<yyyy>-w<nn>/` of this week: the briefings already made (no story twice).

## The day

1. **Gather.** Read the channel's sources for the last 24 to 48 hours (company blogs and newsrooms, arXiv, release
   notes, regulators). Open every page you keep. Start the video in the week's series
   (`python3 scripts/new.py news <series>/<nn>-briefing "<Day, date>: <the top story in a few words>" --channel
   <channel>`) and write `stories.md` beside its script: 5 to 7 candidates, each with a headline, the primary link,
   its date, its segment, one line on why it matters, and for the hype check the claim and the evidence that tests it.
2. **The stop.** Send `stories.md` and a short message: the candidates by number and your pick of 3 to 5. The user
   picks, swaps or changes an angle. Build nothing before the answer.
3. **Script**, the channel's `minutes` (5 to 8 when it says none; 160 to 175 words a minute, pauses included): three
   to five stories, more for a longer briefing. The explainer's script guidance holds (Stage 1, step 2: an
   opening that earns its seconds, a viewer who knows where this is going, the joins, words of weight, problems with
   their own lines, everyday comparisons, an ending that lands). The segments stay the same from day to day, so the
   opening, the map line and the ending must not: `check.py` stops a phrase the last briefings wore out
   (`python3 scripts/variety.py <channel>` lists them). When the channel asks for
   `shorts`, mark that many one-minute runs, one story each, and cut them after the build as the explainer skill's
   "Shorts" section says. The hook gives the day's biggest story at its most surprising: a question, a number, a
   claim or the scene itself. Then a line on where this goes: how many stories and which one to stay for ("Three results
   today, and the third is the strangest."). Then the segments: each opens with
   its own short scene ("First, what actually shipped."), then one scene per story. A story scene has `"shot"` (its
   page), `"cue"` (the word the voice says when the marker should draw; the line must say it), `"date"` (as said,
   "Oct 24, 2026") and its lines. Each story:
   - **opens on its number and why it matters**: "The second result is the BIG one, because ...";
   - **introduces every person, lab and named problem** in one line before it says what they did ("David Gross, who
     won the Nobel Prize in Physics, ..."; "the Yang-Mills problem, one of seven math problems with a million-dollar
     prize");
   - **says its catch in its own lines**: what is not proven, who has not checked it, what it does not do. The
     problems are where the viewer learns most, so they get as much time as the claim.
   The hype check tests one claim against the evidence and ends on a verdict. The end says what the day means for a
   person who uses these tools, in one or two lines, not a summary list. A question for the comments ("Would you trust
   an AI proof?") is one good way to close, not the only one. Write `facts.json` (every claim with `"date"`) and `references.md` (the
   primary links, for the description).
4. **Script review**: one reviewer with no context of your work (`video-reviewer`) gets `script.json`, `facts.json`, the explainer's
   `references/script-review.md`, the rules above and the channel's `review` rules; at the same time a second one gets
   only `script.json`, `facts.json` and the explainer's `references/claim-review.md`. Fix what they find.
5. **Voice and pages at the same time.** The voice as in the explainer skill (`scripts/build.sh <series>/<id> --voice-only`). The pages:
   list them in `"shots"` in `script.json` (`{"<name>": {"url": "...", "find": "words on the page to mark"}}`) and run
   `node scripts/shots.mjs <series>/<id>`. Look at every picture with the Read tool: the right page, the words
   marked, nothing covering them. Take the pages on the day you build (`--again`): pages change. What the first
   briefing taught:
   - A page that blocks the capture (a "verify you are human" check) often opens in the Browser pane: read it there to
     confirm the facts, then show another primary page that names it (or a screenshot the user sends), and say on
     screen and in the voice whose claim it is ("OpenAI's own post, Oct 23"). Never try to get past the check.
   - A page whose text sits in a layer that does not scroll can get a wrong marker box: look at the picture, and set
     the box by hand in the scene.
   - Cut from one page to the next; a cross-fade lays two browser bars over each other.
6. **Scenes.** `new.py news` writes them: a story scene opens with its page (`<Page1 id="story1" {...p} />`) for two
   or three seconds, then cuts to the explanation in code: a diagram of how it works (`Svg2D`, `Draw`, `Arrow`), a
   3D model (`Stage`), numbers that build (`Counter`, `Bar`), a comparison. Keep the `scenes` map in script order.
   `Source` labels the claim a viewer could act on. `stills.mjs` reports a page held over 3 seconds.
7. **Check** each story with `python3 scripts/brief.py <series>/<id> <scene> --words` and
   `scripts/scenes.sh <series>/<id> index.tsx <scene> --compact --changed`. Then run the full
   `scripts/scenes.sh <series>/<id> index.tsx`. Inspect every sheet. Use `--native` for the marked page text at full size.
   Then the focus check of the explainer's `references/review-loop.md` (its News section): the pages and the
   explaining moments at full size, looked at by you and by one `video-reviewer` with only those frames, one round.
8. **Build** with `scripts/build.sh <series>/<id>`. No draft.

## Report

Then the `youtube-publish` skill: the title carries the date, and the news is time-sensitive, so say so.


The finished file and its length, the stories and their sources (`references.md` is the description's source list),
any claim you could not confirm, the speech-check lines kept, and the moments nobody has seen
move yet (the push and the marker on each page).
