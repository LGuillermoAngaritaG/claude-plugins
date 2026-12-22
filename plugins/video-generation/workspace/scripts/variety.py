#!/usr/bin/env python3
"""Keeps the videos of a channel from becoming copies of each other, and remembers which ones were liked.

Usage: python3 scripts/variety.py <channel>                       the last ten long videos and the last ten Shorts:
                                                                  what each one did, what is used up, the free lane,
                                                                  the scores. Read it before you write directions.
       python3 scripts/variety.py check <series/id>               is this video too close to the last ten? (check.py runs it)
       python3 scripts/variety.py rate <series/id> <1-5> "<why>"  the user's score and their own words
       python3 scripts/variety.py stats <channel> <export.csv>    YouTube Studio's numbers (Analytics, Advanced mode,
                                                                  Export current view), matched by video id

A video is compared on five traits: how it opens, how it ends, its form, its look and its music. script.json names the
form in a few words ("form": "a race", "a letter", "one long shot"); a video that names none is a "plain explanation".
A free video that takes its look from an earlier one says so ("look_of": "<series/id>").
Only a channel's video with "made" in script.json (new.py writes it) is checked, so an older one can still be rebuilt.
"same_as": "<series/id>" in script.json skips the check: only when the user asked for the same treatment again.
"""
import csv
import datetime
import json
import re
import sys
from pathlib import Path

import check

LAST = 10  # how many earlier videos of the channel, of the same shape, a new one is compared with
SHARED, TOO_MANY = 4, 3  # too close: at least 4 of the 5 traits are the same as in at least 3 of them
PLAIN = "plain explanation"
FREE = 2  # videos of every ten that try something new


def folder(vid: str) -> Path:
    return check.ROOT / "src/videos" / vid


def load(vid: str) -> dict:
    return json.loads((folder(vid) / "script.json").read_text())


def spoken(script: dict) -> list[str]:
    return [check.plain(line) for scene in script.get("scenes", []) for line in scene.get("lines", [])]


def opening(script: dict) -> str:
    line = (spoken(script) or [""])[0]
    if "?" in line:
        return "question"
    if re.match(r"(you|your|you're|imagine|picture)\b", line.lower()):
        return "puts you in it"
    return "number" if check.numbers(" ".join(line.split()[:8])) else "statement"


def ending(script: dict) -> str:
    return "question" if any("?" in line for line in spoken(script)[-2:]) else "no question"


def music(vid: str) -> str:
    entry = folder(vid) / "index.tsx"
    m = re.search(r"\bbed:\s*(?:(null)|\{\s*name:\s*'([^']+)')", entry.read_text()) if entry.exists() else None
    return "the default" if not m else "none" if m[1] else m[2]


def traits(vid: str, script: dict) -> dict:
    kind = script.get("type", "math")
    return {"opening": opening(script), "ending": ending(script), "form": script.get("form") or PLAIN,
            "look": f"free, {script.get('look_of') or vid}" if kind == "free" else kind, "music": music(vid)}


def stock(vid: str, script: dict) -> set[str]:
    """Phrases and cards that wear out: three of the last ten is enough."""
    said, drawn = spoken(script), " ".join(f.read_text() for f in sorted(folder(vid).glob("*.tsx")))
    out = {f"the {name} card" for name in ("VideoMap", "Ask") if re.search(rf"<{name}[\s/>]", drawn)}
    if said and "?" in said[0]:
        out.add('opening on "' + " ".join(re.findall(r"[\w']+", said[0].lower())[:2]) + ' ..."')
    if "in the comments" in " ".join(said[-2:]).lower():
        out.add('ending on "... in the comments"')
    return out


def made(vid: str, script: dict) -> str:
    """The day a video was started. Before new.py wrote it: the week in its series name, else its finished file."""
    if script.get("made"):
        return script["made"]
    if week := re.search(r"-(\d{4})-w(\d\d)$", vid.split("/")[0]):
        return datetime.date.fromisocalendar(int(week[1]), int(week[2]), 1).isoformat()
    series, name = vid.split("/")
    part = check.ROOT / "videos" / series / "parts" / f"{name}.mp4"
    return datetime.date.fromtimestamp(part.stat().st_mtime).isoformat() if part.exists() else ""


def videos(channel: str) -> list[tuple[str, dict]]:
    """Every video made for the channel, oldest first. A cut from a long video and a 20-second test do not count."""
    rows = []
    for f in (check.ROOT / "src/videos").glob("*/*/script.json"):
        script = json.loads(f.read_text())
        if script.get("channel") == channel and not script.get("from") and script.get("lane") != "test":
            vid = f"{f.parent.parent.name}/{f.parent.name}"
            rows.append((made(vid, script), vid, script))
    return [(vid, script) for _, vid, script in sorted(rows, key=lambda r: r[:2])]


def before(vid: str, script: dict) -> list[tuple[str, dict]]:
    """The last ten videos of the same channel and shape, up to the day this one was started."""
    day = made(vid, script)
    return [(v, s) for v, s in videos(script["channel"])
            if v != vid and check.upright(s) == check.upright(script) and made(v, s) <= day][-LAST:]


def worn(rows: list[tuple[str, dict]]) -> list[str]:
    counts: dict[str, int] = {}
    for vid, script in rows:
        for name in stock(vid, script):
            counts[name] = counts.get(name, 0) + 1
    return sorted(name for name, n in counts.items() if n >= TOO_MANY)


def problems(vid: str, script: dict) -> list[str]:
    if not script.get("channel") or not script.get("made") or script.get("from") or script.get("lane") == "test" or script.get("same_as"):
        return []
    rows, mine = before(vid, script), traits(vid, script)
    out = [f"{name} is used up: {TOO_MANY} or more of the channel's last {len(rows)} did it" for name in worn(rows) if name in stock(vid, script)]
    if script.get("format") == "news":  # a briefing keeps its segments on purpose
        return out
    close = [(v, [k for k in mine if mine[k] == t[k]]) for v, t in ((v, traits(v, s)) for v, s in rows)]
    close = [(v, same) for v, same in close if len(same) >= SHARED]
    if len(close) >= TOO_MANY:
        same = [k for k in mine if all(k in keys for _, keys in close)]
        out.append(f"too close to {len(close)} of the channel's last {len(rows)} videos (such as {', '.join(v for v, _ in close[-2:])}): the same "
                   + ", ".join(f"{k} ({mine[k]})" for k in same) + ". Change at least two of them (references/directions.md)")
    return out


def scores(channel: str) -> Path:
    return check.ROOT / "src/channels" / f"{channel}.scores.json"


def read_scores(channel: str) -> dict:
    return json.loads(scores(channel).read_text()) if scores(channel).exists() else {}


def save_scores(channel: str, rows: dict) -> None:
    scores(channel).write_text(json.dumps(dict(sorted(rows.items())), indent=1, ensure_ascii=False) + "\n")


def rate(vid: str, score: str, why: str) -> None:
    channel = load(vid).get("channel")
    if not channel or score not in "12345" or len(score) != 1 or not why.strip():
        sys.exit('rate needs a video of a channel, a score from 1 to 5 and the reason in the user\'s words')
    rows = read_scores(channel)
    rows[vid] = rows.get(vid, {}) | {"score": int(score), "why": why.strip(), "rated": datetime.date.today().isoformat()}
    save_scores(channel, rows)
    print(f"{vid}: {score} of 5, {why.strip()}")


def stats(channel: str, export: Path) -> None:
    """Keep every column as Studio names it, in any language: a row is found by its video id alone."""
    ids = {}
    for f in (check.ROOT / "videos").glob("*/upload/ids.json"):
        for name, row in json.loads(f.read_text()).items():
            vid = f"{f.parent.parent.name}/{name}"
            if row.get("video_id") and (folder(vid) / "script.json").exists() and load(vid).get("channel") == channel:
                ids[row["video_id"]] = vid
    rows, n = read_scores(channel), 0
    with export.open(newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            vid = next((ids[v] for v in row.values() if isinstance(v, str) and v in ids), None)
            if vid:
                numbers = {k: v for k, v in row.items() if k and v and v not in ids}
                rows[vid] = rows.get(vid, {}) | {"youtube": numbers, "read": datetime.date.today().isoformat()}
                n += 1
    if not n:
        sys.exit(f"{export}: no row has the id of an uploaded {channel} video")
    save_scores(channel, rows)
    print(f"{channel}: YouTube numbers of {n} video(s) saved in {scores(channel).relative_to(check.ROOT)}")


def show(channel: str) -> None:
    if not (check.ROOT / "src/channels" / f"{channel}.json").exists():
        sys.exit(f"no channel named {channel} in src/channels")
    every, rated = videos(channel), read_scores(channel)
    for name, tall in (("long videos", False), ("Shorts", True)):
        rows = [(v, s) for v, s in every if check.upright(s) == tall][-LAST:]
        if not rows:
            continue
        print(f"\nThe last {len(rows)} {name} of {channel}, oldest first")
        for vid, script in rows:
            t, r = traits(vid, script), rated.get(vid, {})
            print(f"  {vid}: opens on a {t['opening']}, ends on {t['ending']} | {t['form']} | {t['look']} | music: {t['music']}"
                  + (" | free lane" if script.get("lane") == "free" else "") + (f" | {r['score']} of 5: {r['why']}" if "score" in r else "")
                  + (f" | {r['youtube']}" if "youtube" in r else ""))
        print(f"  Used up, do not use: {'; '.join(worn(rows)) or 'nothing'}")
        free = sum(s.get("lane") == "free" for _, s in rows)
        print(f"  Free lane: {free} of the last {len(rows)}" + (f". Mark the next {FREE - free} idea(s) for it." if free < FREE else "."))


def main() -> None:
    a = sys.argv[1:]
    if len(a) == 2 and a[0] == "check":
        found = problems(a[1], load(a[1]))
        print("\n".join(found) or f"{a[1]}: not too close to the channel's last videos")
        sys.exit(1 if found else 0)
    if len(a) == 4 and a[0] == "rate":
        return rate(*a[1:])
    if len(a) == 3 and a[0] == "stats":
        return stats(a[1], Path(a[2]))
    if len(a) != 1 or a[0].startswith("-"):
        sys.exit(__doc__)
    show(a[0])


if __name__ == "__main__":
    main()
