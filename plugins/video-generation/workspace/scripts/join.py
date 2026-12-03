#!/usr/bin/env python3
"""Joins the finished parts of a series into fewer, longer videos for YouTube (the exam-video skill): YouTube allows
ads in the middle of a video only from 8 minutes, and many channels aim for 10. Each joined video gets its mp4 (the
parts back to back, no new render), one subtitle file, a thumbnail and the uploader's metadata: title, description
(intro, chapters, sources, note, the channel's about line, the playlist), tags. Writes videos/<series>/long/:
  <k>-parts-<a>-<b>.mp4 / .srt / .jpg     upload/<k>-parts-<a>-<b>.json (privacy private: upload.py --public changes it)

You write src/videos/<series>/join.json:
  {"channel": "signal-over-hype",                          the channel profile: category, tags, about line, thumbnail ink
   "title": "Claude Certified Architect Exam Prep",        each video: "<title> <k>/<n>: <part titles>"
   "about": "a study series for the Claude Certified Architect exam",
   "intro_end": "Each question is shown in full first: pause the video, ...",
   "note": "An independent study series, not made by or affiliated with ...",
   "tags": ["Claude", "exam prep"],
   "min_minutes": 10,                                       optional, default 10
   "groups": [[1, 2], [3, 4]],                              optional: parts per video; default the most videos of at
                                                            least min_minutes, each a run of 2 to 4 parts in order
   "words": [["MODELS AND", "WAITING"], ...],               thumbnail words per video, under a "PARTS a-b" line
   "playlist": "PL..."}                                     optional: its link goes at the end of every description
Each part needs its videos/<series>/parts/<id>.mp4 and .srt (build.sh), and a references.md whose "## <chapter>" headings
with "<!-- scenes: ... -->" give the chapters ("Intro" and "Recap" are renamed after the part) and whose "- " lines are
the sources. The thumbnail is the first part's title scene: its picture on the right of the frame, the words drawn on
the left.

Usage: .venv/bin/python scripts/join.py <series> [--no-video]     (--no-video: text, subtitles and thumbnails only)
"""
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
TITLE, DESCRIPTION, TAGS, CHAPTER = 100, 5000, 500, 10  # YouTube's limits: characters, characters, characters, seconds
SMALL = {"a", "an", "and", "or", "the", "to", "of", "in", "on", "for", "at", "by"}


def groups(durs: list[float], least: float) -> list[tuple[int, int]]:
    """The most runs of 2 to 4 parts in order, each at least `least` seconds long (1-based, inclusive)."""
    n, best = len(durs), {len(durs): (0, [])}
    for i in range(n - 1, -1, -1):
        options = [(best[j][0] + 1, [(i + 1, j)] + best[j][1]) for j in range(i + 2, min(n, i + 4) + 1)
                   if j in best and sum(durs[i:j]) >= least]
        if options:
            best[i] = max(options, key=lambda o: o[0])
    if 0 not in best:
        sys.exit(f"the parts cannot be joined into runs of 2 to 4 of at least {least / 60:g} minutes: set \"groups\"")
    return best[0][1]


def clock(s: float) -> str:
    ms = round(s * 1000)
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def seconds(t: str) -> float:
    h, m, rest = t.split(":")
    s, ms = rest.split(",")
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000


def subtitles(files: list[Path], offsets: list[float]) -> str:
    """One .srt from several, each moved by its part's start, numbered again."""
    out = []
    for f, off in zip(files, offsets):
        for block in re.split(r"\n\s*\n", f.read_text().strip()):
            lines = block.splitlines()
            a, b = re.match(r"(\S+) --> (\S+)", lines[1]).groups()
            out.append(f"{len(out) + 1}\n{clock(seconds(a) + off)} --> {clock(seconds(b) + off)}\n" + "\n".join(lines[2:]))
    return "\n\n".join(out) + "\n"


def nice(title: str) -> str:
    w = title.split()
    return " ".join(x if i and x.lower() in SMALL else x[:1].upper() + x[1:] for i, x in enumerate(w))


def listed(xs: list[str]) -> str:
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1]


def length(f: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)],
                       capture_output=True, text=True, check=True)
    return float(r.stdout)


def thumbnail(mp4: Path, at: float, words: list[str], look: dict, dest: Path) -> None:
    """The title scene's picture (the right part of the frame, cut to its drawing) on the right, the words on the left."""
    from PIL import Image, ImageChops
    from thumbnail import H, W, compose
    png = dest.with_suffix(".frame.png")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{at:.2f}", "-i", str(mp4), "-frames:v", "1", str(png)], check=True)
    frame = Image.open(png).convert("RGB")
    png.unlink()
    ground = frame.getpixel((20, 20))
    right = frame.crop((1100, 0, frame.width, frame.height))
    ink = ImageChops.difference(right, Image.new("RGB", right.size, ground)).convert("L").point(lambda v: 255 if v > 24 else 0)
    cols = [ink.crop((x, 0, x + 1, ink.height)).getbbox() for x in range(ink.width)]
    x = 0  # the end of the title card's text can reach past x 1100: skip a thin run of ink followed by a gap
    while x < len(cols) and not cols[x]:
        x += 1
    run = x
    while run < len(cols) and cols[run]:
        run += 1
    tall = max((c[3] - c[1] for c in cols[x:run] if c), default=0)
    if tall < 60 and run - x < 200 and not any(cols[run:run + 30]):
        right = right.crop((run, 0, right.width, right.height))
        ink = ink.crop((run, 0, ink.width, ink.height))
    box = ink.getbbox()
    pad = 24
    picture = right.crop((max(0, box[0] - pad), max(0, box[1] - pad), min(right.width, box[2] + pad), min(right.height, box[3] + pad)))
    s = min(700 / picture.width, 640 / picture.height, 1.6)
    picture = picture.resize((round(picture.width * s), round(picture.height * s)), Image.LANCZOS)
    canvas = Image.new("RGB", (W, H), ground)
    canvas.paste(picture, (W - 30 - picture.width, (H - picture.height) // 2))
    compose(canvas, words, 0, "left", look.get("ink", "#ffffff"), look.get("hot", "#ffd84d"), look.get("edge", "#000000")).save(dest, quality=92)


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) != 1 or "/" in args[0]:
        sys.exit(__doc__)
    series, video = args[0], "--no-video" not in sys.argv
    from publish import chapters, stamp
    plan = json.loads((ROOT / "src/videos" / series / "join.json").read_text())
    profile = json.loads((ROOT / "src/channels" / f"{plan['channel']}.json").read_text())
    dirs = sorted(d for d in (ROOT / "src/videos" / series).iterdir() if (d / "script.json").exists())
    parts = ROOT / "videos" / series / "parts"
    durs = [length(parts / f"{d.name}.mp4") for d in dirs]
    runs = [tuple(g) for g in plan["groups"]] if plan.get("groups") else groups(durs, 60 * plan.get("min_minutes", 10))
    out = ROOT / "videos" / series / "long"
    (out / "upload").mkdir(parents=True, exist_ok=True)
    bad = []
    for k, (a, b) in enumerate(runs, 1):
        members = dirs[a - 1:b]
        name = f"{k:02d}-parts-{a:02d}-{b:02d}"
        offsets = [sum(durs[a - 1:a - 1 + i]) for i in range(len(members))]
        total = sum(durs[a - 1:b])
        if video:
            lst = out / f"{name}.txt"
            lst.write_text("".join(f"file '{parts / (d.name + '.mp4')}'\n" for d in members))
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy",
                            "-movflags", "+faststart", str(out / f"{name}.mp4")], check=True)
            lst.unlink()
        (out / f"{name}.srt").write_text(subtitles([parts / f"{d.name}.srt" for d in members], offsets))
        marks, sources, titles, topics = [], [], [], []
        for d, off in zip(members, offsets):
            script = json.loads((d / "script.json").read_text())
            refs = (d / "references.md").read_text()
            num, title = dirs.index(d) + 1, nice(script["title"])
            titles.append(title)
            for s, chapter in chapters(refs, script, json.loads((d / "timing.json").read_text()), "Intro")[:-1]:
                marks.append((s + off, {"Intro": f"Part {num}: {title}", "Recap": f"Part {num} recap"}.get(chapter, chapter)))
            qs = re.findall(r"^## Question (\d+):", refs, re.M)
            topics.append(script["title"].lower() + (f" (question{'s' * (len(qs) > 1)} {listed(qs)})" if qs else ""))
            sources += [line for line in refs.splitlines() if line.startswith("- ") and line not in sources]
        which = f"parts {listed([str(i) for i in range(a, b + 1)])}"
        intro = f"Video {k} of {len(runs)} of {plan['about']}. It holds {which} of {len(dirs)}: {listed(topics)}. {plan.get('intro_end', '')}".strip()
        note = plan.get("note", "") + (f"\n\nAll {len(runs)} videos: https://www.youtube.com/playlist?list={plan['playlist']}" if plan.get("playlist") else "")
        text = "\n\n".join(p for p in [intro, "Chapters\n" + "\n".join(f"{stamp(s)} {c}" for s, c in marks),
                                        "Sources\n" + "\n".join(sources) if sources else "", note, profile.get("about", "")] if p)
        title = f"{plan['title']} {k}/{len(runs)}: " + (", ".join(titles) if len(titles) > 2 else listed(titles))
        tags = list(dict.fromkeys(profile.get("tags", []) + plan.get("tags", []) + [t.lower() for t in titles]))
        while len(", ".join(tags)) > TAGS:  # the channel's tags first; the last ones go when they do not fit
            tags.pop()
        meta = {"title": title, "description": text, "tags": tags, "category_id": profile.get("youtube_category", "27"),
                "made_for_kids": False, "privacy": "private", "video_type": "long", "thumbnail": str(out / f"{name}.jpg"),
                "notify_subscribers": False, "contains_synthetic_media": False}
        (out / "upload" / f"{name}.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n")
        first = json.loads((members[0] / "timing.json").read_text())
        intro_scene = first[json.loads((members[0] / "script.json").read_text())["scenes"][0]["id"]]
        at = 0.85 * (sum(x["dur"] for x in intro_scene) + 0.6 * len(intro_scene))
        words = [f"PARTS {a}-{b}"] + (plan["words"][k - 1] if len(plan.get("words", [])) >= k else [])
        thumbnail(parts / f"{members[0].name}.mp4", at, words, profile.get("thumbnail", {}), out / f"{name}.jpg")
        ends = marks[1:] + [(total, "")]
        bad += [f"{name}: the chapter \"{c}\" lasts {e - s:.0f} s; YouTube needs at least {CHAPTER}" for (s, c), (e, _) in zip(marks, ends) if e - s < CHAPTER]
        bad += [f"{name}: the title has {len(title)} characters; YouTube allows {TITLE}"] if len(title) > TITLE else []
        bad += [f"{name}: the description has {len(text)} characters; YouTube allows {DESCRIPTION}"] if len(text) > DESCRIPTION else []
        bad += [f"{name}: < or > in the title or description; the uploader refuses them"] if re.search("[<>]", title + text) else []
        print(f"{name}: {stamp(total)}, {len(marks)} chapters, title {len(title)}, description {len(text)}")
    print("\n".join(bad) + ("\n" if bad else "") + f"videos/{series}/long: {len(runs)} video(s), {len(bad)} problem(s)")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    assert groups([300, 300, 200, 200, 250], 600) == [(1, 2), (3, 5)]
    assert subtitles.__doc__ and clock(3725.5) == "01:02:05,500" and seconds("01:02:05,500") == 3725.5
    main()
