# Marketing an app

On 2026-12-19 the user rejected 24 app videos made in one night. They were true and tidy, and nobody would have stopped for
them: an app screenshot in a card, a headline, a voice that explained the screen, a logo at the end, the same for seven
apps. This is the process that replaces that one.

## The process: six gates, one ad at a time

Do not start a gate before the one above it has passed. Never make a second ad before the user has said yes to the first.

1. **Does this app need a video ad?** Where are its users when they can try it? An app that opens on a phone with no
   account can have an upright ad. One that needs a computer is shown to people at a computer (a landscape recording, a
   GIF in a post). One that needs an account first needs something to try without it, not an ad. Say so and stop there.
2. **Name the moment.** One sentence: "a stranger sees ___ and wants to try it". It is something that happens (a kick, a
   mistake repaired, a chord that at last sounds right), not a feature. If the sentence needs the word "and", or only a
   person who knows the app would care, look for another moment.
3. **Film the moment, moving, with its own sound.** In this order: the app's own recorder or demo mode (a game can often
   replay a match, at any size and frame rate), a screen recording of the app in real use, real hands or a real person.
   `capture.mjs` takes still screens: they can support the moment and can never be it. Film it for this frame: full
   screen and upright, not a landscape recording inside a card. Cannot be filmed without the user? Ask the user for
   that one recording, say what to do and how long it takes, and make nothing in its place.
4. **Cut it in its own look.** 8 to 15 seconds:
   - the strongest moment in the first second, with at most three words over it;
   - then the thing itself, at real speed, whole, so it can be believed;
   - then what the viewer does, over more of the same footage.
   The words take the app's own typeface and colours. The sound is the app's sound first. No narrator, unless the moment
   cannot be understood without one. **Not allowed**: the app in a floating card, a logo end card, captions of one word,
   a voice that says what the picture shows, the default music, a layout copied from the last ad.
5. **The stranger test.** Give a sheet of frames, without sound, to a reviewer who knows nothing (a new agent with the sheet
   and only these questions): What is this? What happened? What should you do now? What was hard to read? What would make you
   scroll past? If it gets one of the first three wrong, go back to gate 2 or 4. Then show the one ad to the user.
   An agent is a filter, not proof: before money or a batch, the user shows it without sound to five people, and four must get it.
6. **Post one, then count what matters.** Count what people do in the app (a game started, a file made), not views. Change one
   thing at a time (the first second first). Make the next ad from the result, not from the plan.

True in every ad: claims come from the product; made-up scores, names and results say "example" in the picture; a game played by
the computer says so; the link opens what the ad showed.

**Example**: `jetbreak-duel/01-beat` in the workspace. The game replays one fixed match, so `film.gd` filmed it
again at 1080 x 1920 with a closer camera, and at 240 frames a second for the slow knockout. Measure the sound
before you believe it: the first recording had lost every punch, and only a level for each half second showed it. A phone
plays little below 300 Hz, so measure above that too. Work on a copy of a product's
repository (`cp -cR`), never in it. A video without a voice has `"lines": []` and the length in `"hold"`; `stills.mjs` cannot
place its frames, so render it and look at frames of the file.

## When still screens are enough: the type `app`

For a walkthrough on the app's own page, or a step inside an ad that has passed the gates. Not for an ad by itself.

A 15 to 20 second upright video for Shorts, Reels and TikTok posts where the real app is the picture: its screens fill
a window, a camera moves over them, a finger taps, a marker lights the words the voice says. The look is
`src/kits/app.tsx`. Use it for any app that runs in a browser. It has nothing drawn by a model and needs no GPU.

It is for organic posts (text from y 200 to 1520, captions at y 1440). A paid placement needs the stricter box of
`src/kits/ad.tsx`.

### Steps

1. **Read the product first**: its repository, its live pages, its prices. Write down every claim with the line or the
   page that backs it. A claim without one is cut. The button of the end card has the same words as the button on the
   page it leads to, and leads to what the ad shows (a feature that needs an account gets the sign-up page, not the
   download).
2. **Film the screens**: `src/videos/<series>/capture.mjs` exports `async ({open, snap}) => {...}`, and
   `node scripts/capture.mjs <series>` runs it: `open(url, {store, now})` opens the live app as a fresh visitor, with
   demo data in its localStorage and its clock stopped; `snap(page, 'name', {box: locator}, {full: true})` saves one
   screen and the boxes of the parts you will point at. Film the state before and after a tap as two screens. Public
   demo pages and guest modes are best. Invented data only, and leave the page's own "example" label in the picture.
   `.venv/bin/python scripts/screens.py <series>` puts all the screens on one sheet: look at it before writing.
3. **Start it**: `python3 scripts/new.py app <series>/<id> "<title>"`. Put `BRAND`, the screens and the end cards in
   `src/videos/<series>/_shared.tsx` when there is a second ad.
4. **Write 35 to 45 words** in five scenes: hook, two or three steps on the screen, end card.
5. The usual loop: voice, `align.py`, `check.py`, `stills.mjs`, `build.sh`, and `safezones.py` on the finished file.

### What three reviewers asked for on the first seven ads

- **The app is on screen in the first frame**, under the title, and shows the thing the title asks about. Not a page of
  text, not another question that happens to be selected.
- **The finger and the mark do what the voice says.** A tap on Accept while the voice says "or reject it" breaks the
  whole ad. Check every `Mark` box on a big frame: a ring must not cut through a heading or an icon.
- **Closer.** A whole phone page is readable, small print is not. Bring the one line that matters to the middle.
- **Short moves.** The camera glides between near stops and cuts to far ones by itself; two stops in a scene is enough.
- **One idea for each picture**: follow one goal, one task, one sentence through the screens.
- **Show the result** (the ticked task, "1 of 6 done") for a second before the end card.
- The end card stays about three seconds, with what the viewer needs to run the app in `note`.
- Say what the viewer does ("give each goal time"), not what the app does by itself, unless it does.
- Words with two meanings ("they want a date") bring the wrong viewer.

### A walkthrough (landscape, about a minute)

For normal YouTube and the top of the app's page. One question, followed through the whole app to its answer, in 60 to
90 seconds (150 to 230 words). `look: tourLook(BRAND)`; film the pages with `open(url, {w: 560, h: 900})`, so their
words are large; every scene is a `Step` (large words on the left; on the right the window, or your own drawing as `children` between
x 720 and 1830 when no screen shows the idea) and the last is a `TourEnd` with `"hold": 4` in its scene of `script.json` (the address needs time, and YouTube puts its end screen there);
give `app` every scene id as its third argument, because a landscape video has no captions. Write `"subs": {"eleven percent": "11%"}` in `script.json`, so the `.srt` shows figures where the voice says words. Explain every
result on screen (421.60 − 36.48 = 385.12): a stranger cannot guess it. Seed the demo data so each
screen agrees with the one before it: a best score of 21 must not show before the round that makes it. Say on screen
that the data is an example, in words or with the page's own label.

### Games

`Film` plays a recording in the same window and its `pans` follow the action. Keep the fighters big (zoom 2 or more on
a 1080p recording), and say on screen that the players are bots when they are.
