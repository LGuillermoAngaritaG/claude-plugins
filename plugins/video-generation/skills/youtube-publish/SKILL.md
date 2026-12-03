---
name: youtube-publish
description: >
  Gets finished videos ready to upload to YouTube: for each long video a title, a description (an intro, chapters with
  times, every source the video used, the channel's note and its AI-assisted line), tags, and a 1280 x 720 thumbnail
  whose words are drawn in code; for each Short a title and a short description with its own sources. Writes
  videos/<series>/publish.md and videos/<series>/parts/<id>.jpg and checks YouTube's limits. Use after a video or a
  channel's week is built: "get these ready for YouTube", "titles and descriptions", "make the thumbnails", "the
  publish kit", "what do I need to upload". When the user asks, it uploads them as private videos to their channels
  with the user's own uploader: "upload these videos", "put them on the channels".
allowed-tools: Bash(${CLAUDE_PLUGIN_ROOT}/scripts/workspace.sh *)
---

# YouTube publish kit

The video is finished; this skill makes what goes around it. Most of it comes from the video's own files: the chapters
from `references.md` and the timing, the sources from `references.md`, the note, the about line and the channel's tags
from the channel profile. You write only what needs judgement: the title, the intro, the video's own tags and the
thumbnail's words and picture.

## Rules that matter most

1. **An honest title.** It says what the video answers, and it promises nothing the video does not keep: no "cure",
   no "secret", no "4x better" where the source says something narrower. Aim for 70 characters or fewer (search can
   cut longer ones); YouTube allows 100. A news title carries the date and says whose claim it is ("Microsoft's \"4x
   doctors\" claim", not "AI is 4x better than doctors").
2. **A plain intro**, two to four short sentences: the question, and what the viewer will understand. Use only numbers
   the video says, and say "in our example" where they are one.
3. **Every source the video used is in the description.** They come from `references.md`. A source missing there is
   missing here: fix `references.md`, never type sources into `publish.json`.
4. **Thumbnail words** are two to four words on two or three lines: the video's question or its payoff, true to the
   video. The picture has no text; the words are drawn in code, so they are spelled right.
5. **Private uploads, and only when asked.** `upload.py` sends every video private, unless the user asked for public
   videos (`--public`); otherwise the user makes them public in Studio. Never connect a channel, renew a grant or
   read the uploader's credentials. Say what is time-sensitive (a news briefing that says "today").

## Before you start

1. Run `${CLAUDE_PLUGIN_ROOT}/scripts/workspace.sh <workspace>` and fix what it reports.
2. Read the channel profile (`src/channels/<channel>.json`; the fields are in the explainer skill's
   `references/channels.md`). It needs `note`, `about`, `tags` and `thumbnail`. A channel without them: write them
   first, from the channel's launch kit, or ask the user for its colours and its line about AI-assisted production.
3. Read each video's `script.json`, `references.md` and its build report (the lines to listen to, what was left).

## Steps

1. **For each long video**, write `publish.json` beside its `script.json`:

   ```json
   {"title": "Inside a Microwave Oven: Why the Middle Stays Frozen",
    "intro": "Heat frozen soup in a microwave, and the edge can boil while the middle is still ice. ...",
    "tags": ["microwave oven", "magnetron"],
    "thumbnail": {"words": ["HOT EDGE,", "FROZEN", "MIDDLE"], "hot": 1,
                  "subject": "A microwave oven, large, split down the middle: ..."}}
   ```

   `tags` are the video's own; the channel's are added in front. A first scene that belongs to no chapter of
   `references.md` (a hook, a news intro) gets a chapter at 0:00 named by `"first_chapter"` (default "Intro").
   `"note"` replaces the channel's note for this video only, for a warning that belongs to its topic (the microwave's
   capacitor); the channel's note itself stays general, true for every video of the channel.
   `thumbnail.hot` is the line drawn in the channel's highlight colour. `subject` is what the picture shows, in one
   or two sentences; the channel's style and the empty third are added for you.
2. **For each Short**, `publish.json` with `title` and `intro` only.
3. `python3 scripts/publish.py <series>` writes `videos/<series>/publish.md`. Fix every problem it prints: a
   description over 5,000 characters (it already cuts each source line to the start of its title and its link when
   the list is long, so shorten the intro or a long line of `references.md`, such as a worked-out number written in
   words), fewer than three chapters or one under 10 seconds (fix the
   chapter headings and their scene lists in `references.md`), a title over 100 characters.
   Then run `python3 scripts/qc.py <series>`: a part it reports with flicker is not uploaded until it is fixed and
   rendered again ("Flicker" in explainer-video's media.md), unless the builder's report explains that moment.
4. `.venv/bin/python scripts/thumbnail.py <series>/<id>` for each long video: Codex draws the picture (about a minute)
   and the words are drawn on the empty third. Look at every thumbnail with the Read tool:
   - the words are readable and sit on plain background, not over the subject: if the picture fills the frame, set
     `"shrink": 0.72` and run it again (no new drawing);
   - the picture is true to the video: right parts, no text, no logos, no real person;
   - a wrong picture: change `subject` (it draws again), or set `"picture"` to an image under `public/` (a frame of
     the video, a picture you drew for it).
5. **Upload, when the user asks.** The request is the approval for private uploads of those videos; ask before
   anything public, unlisted or scheduled. The user's own uploader (`~/Library/Application
   Support/YouTubeUploader/uploader/upload`, its README beside it) holds the channel connections, one per channel
   profile name; never run its onboarding. For each series:
   - `python3 scripts/upload.py <series>`: the uploader's dry run on every file, nothing sent. Fix what it reports.
   - `python3 scripts/upload.py <series> --execute`, in the background (about a minute per long video). The long videos
     go first, then each Short with its long video's link. The IDs land in `videos/<series>/upload/ids.json`.
   - Exit 3: every video is up, but YouTube refused a thumbnail, most likely because the channel is not verified for
     custom thumbnails. The user verifies it; then the same command sends only the thumbnail.
   - Any other stop: read the uploader's message. Never delete its receipts or change the metadata of a video that is
     up to force a retry; a video that is up is changed in Studio.
   - Public videos only when the user asks for public: add `--public` (the uploader's `--allow-publication` is sent
     with it); check each with `https://www.youtube.com/oembed?url=https://youtu.be/<id>&format=json` (200 = public).
     Parts too short for mid-roll ads (under 8 minutes) can be joined first with `join.py` and sent with `--joined`
     (exam-video skill, steps 10 to 12, also for the playlist).
   - A video just up plays at 240p or 360p only: YouTube makes the HD versions after the upload, and a long video
     takes longer. The files are 1920 x 1080 (`ffprobe`); the uploader cannot see when HD is ready (upload-only
     access). Tell the user to watch once Studio shows HD, not right after the upload.
6. **Report**: the path of each `publish.md` and thumbnail, the upload settings below, the lines to listen to before
   publishing (from the build report), and anything time-sensitive. After an upload: each video's link, the thumbnails
   YouTube refused, and what is left for Studio (captions, the Shorts' thumbnails and related video, going public). If the user wants a page to work from or share,
   make a Claude Doc from `publish.md` with the thumbnails uploaded.

## Upload settings (`upload.py` sets them; by hand, choose the same)

| Setting | Choose |
|---|---|
| Visibility | Private. The user makes a video public in Studio |
| Audience | Not made for kids |
| Category | The profile's `youtube_category`: `"27"` Education by default, `"28"` Science & Technology for a news or tech channel |
| Subtitles | The `.srt` beside each video, in the video's language, added in Studio: the uploader cannot send captions |
| Altered or synthetic content | On only when a realistic-looking person, place or event is made or changed by AI. Illustrations and drawn clips do not need it; the description already says the video is made with AI-assisted narration and visuals. When it is on, `"synthetic": true` in `publish.json` |
| Thumbnail | Long video: `parts/<id>.jpg`. Short: pick a frame in Studio or the YouTube app |
| Shorts | The long video goes up first and its link goes in each Short's description; in Studio set it as each Short's related video |
