# Directions

Before a script, each idea gets three different treatments, and the user picks one. A direction costs a few lines; the
same choice made after the voice and the scenes costs the video. This is where a video gets its own character: later
steps only make it correct and clear.

## Before you write them

1. Run `python3 scripts/variety.py <channel>`: how the last ten long videos and Shorts opened, ended, looked and
   sounded, what is used up, what the user scored and why, and how many free-lane videos are due.
2. Look at one contact sheet of the channel's newest two videos. The three directions must not look like them.
3. Ask what is particular to this idea: its strangest fact, the person it happens to, the thing you could film, the
   thing the viewer believes that is wrong. The form comes from that, not from a list.

## The three

Each one is short, and says only what the user would choose by:

```markdown
### A. <a name for the treatment>
- **Form:** <a few words; this goes in script.json as "form">
- **Opens:** "<the exact first line>", over <the first picture, moving>
- **The strongest moment:** <the one image or scene a viewer would tell a friend about>
- **Ends:** "<the last line>", over <the last picture>
- **Look and music:** <the channel's default, or what changes>
- **Risk:** <what could go wrong, or what it costs more than the others>
```

- **They differ where it counts.** Any two of them differ in at least three of these: form, opening, look, who speaks
  to whom, the order things are told, the strongest moment. One idea with three first lines is one direction.
- **At most one is a plain explanation** (say it, show it, sum it up). It is often right; it is never the only offer.
- **Each one can be true and be built.** No direction needs a fact you cannot source or a picture the tools cannot make.
- **Say which you would pick, and why**, in one line. The user answers "1B, 2A", or mixes them.

Forms that came up, as sparks and not a menu (a form used in the last ten videos is a weak offer): one object followed
from start to end; a race between two answers; a case solved clue by clue; a letter to someone; one long shot with no
cut; a day told by the clock; the end first, then how it got there; a bet the viewer makes at the start; an argument
between two people who are both partly right; a tour of a place; a thing taken apart and put together again; the wrong
explanation told well, then broken; a letter from the future; one number that keeps changing.

## Defaults a direction may break

A default is what a video does when nobody chose something better. The direction chooses:

- the **opening**: a question is one way in. A scene already happening, a claim, a sound, a number, a person work too;
- a **map** of the video in the first minute;
- the **chapters** and their order, or no chapters at all;
- the **ending**: a question for the comments, a last image, the opening seen again with new eyes, one thing to do;
- the **look** and its layout, camera and transitions;
- the **music** (`public/art/music/`, or your own) or none;
- **captions, tags and cards** (AnswerCard, VideoMap, Ask).

What no direction may break, because it protects the viewer or the channel:

- every fact is sourced, and the health, money and mental health rules hold;
- every term is explained where it is first said, and the thing the voice names is on screen;
- text can be read, and stays inside the safe area;
- something that explains is always moving;
- the first frame is full and moving, and the first seconds give a reason to stay;
- sound is clean and the pace is at least 155 words a minute;
- the channel's voice, colours, closing line, sources and review rules.

## Too close

`scripts/check.py` compares a new video of a channel with its last ten of the same shape (`scripts/variety.py`): how it
opens, how it ends, its form, its look, its music. It stops a video when four of the five are the same as in three or
more of them, and when it repeats a phrase or a card that three of them used. Change the idea of the video, not the
word in `"form"`: the script reviewer reads the script and says if it really takes the form it names.
`"same_as": "<series>/<id>"` turns the check off, only when the user asked for the same treatment again.

## The free lane

About two videos in ten try something no video of the channel did: a new look, a new way to tell it, a new kind of
video. `variety.py <channel>` says when one is due. Mark it in the list the user approves ("free lane"). How one is
made, from a 20-second test to a type of its own: `docs/pipeline.md`, "The free lane".

## The rough cut

Once the voice is ready, and before the rest is drawn, build only two scenes: the **opening** and the **hardest one**
(the idea that is hardest to show, or the strongest moment of the direction). Leave the others as chapters.py made
them, then:

```bash
scripts/scenes.sh <series>/<id> index.tsx <opening> --motion --strict
scripts/scenes.sh <series>/<id> index.tsx <hardest> --motion --strict
```

Watch both, with sound, and answer three questions: would I stay after the opening? Do I understand the hard idea from
the picture? Does it feel like the direction that was chosen? A no is fixed here, or the direction is changed here;
the other scenes wait. A single video's rough cut goes to the user before the rest is built. In a week or a batch the
main session looks at it, and sends the user only the free-lane ones and the ones it doubts.

## After it is out

- The user's score: `python3 scripts/variety.py rate <series>/<id> <1-5> "<their words>"`. Ask for it once, when they
  have watched the video, with one question: what would you keep, what would you never do again?
- YouTube's numbers, when the user gives an export (Studio, Analytics, Advanced mode, Export current view):
  `python3 scripts/variety.py stats <channel> <export.csv>`. How long people watched says more than views.
- **How a rule is born.** One video never makes a rule: write the note as its score. When at least two videos of a
  channel show the same thing, write it as a default in that channel's profile (`"defaults"`), with the videos that
  prove it. It holds for that channel only, and a direction may still break it. Only the user makes a rule for every
  channel, or one no video may break.
