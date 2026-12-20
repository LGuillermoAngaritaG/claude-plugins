#!/usr/bin/env python3
"""Subtitle files from the word times: videos/<series>/parts/<id>.srt beside each part, for the platforms that take one
(YouTube, LinkedIn: captions that viewers can turn on, and that search can read). The build writes them.

A cue is a sentence, or a part of a long one, in one or two lines of about 42 characters, shown while its words are said.
`"subs": {"eleven percent": "11%"}` in script.json writes what the voice says in words (numbers) as the viewer reads it.
Usage: python3 scripts/srt.py <series | series/id> [...]
"""
import json
import sys
from pathlib import Path

import check  # scripts/check.py: expand(), cues()

ROOT = Path(__file__).resolve().parent.parent
FPS, MAX, SHORT = 30, 42, 0.8


def cut(words: list, size) -> int:
    """Where to cut a text in two: near the middle, and after a comma when one is close."""
    total = size(words)
    return min(range(1, len(words)), key=lambda i: abs(size(words[:i]) - total / 2) - 15 * words[i - 1][0].endswith((",", ";", ":")))


def chunks(words: list[tuple[str, float, float]]) -> list[tuple[str, float, float]]:
    """One cue for each sentence, in one or two lines. A long sentence is cut in parts, and one too short to read joins the one before."""
    size = lambda ws: len(" ".join(w for w, _, _ in ws))
    split = lambda ws: [ws] if size(ws) <= 2 * MAX - 4 or len(ws) < 2 else [x for part in (ws[:cut(ws, size)], ws[cut(ws, size):]) for x in split(part)]
    sentences: list[list] = [[]]
    for w in words:
        sentences[-1].append(w)
        if w[0].endswith((".", "?", "!")):
            sentences.append([])
    cues: list[list] = []
    for ws in [c for s in sentences if s for c in split(s)]:
        if cues and ws[-1][2] - ws[0][1] < SHORT and size(cues[-1] + ws) <= 2 * MAX - 4:
            cues[-1] = cues[-1] + ws
        else:
            cues.append(ws)
    lines = lambda ws: [ws] if size(ws) <= MAX or len(ws) < 2 else [ws[:cut(ws, size)], ws[cut(ws, size):]]
    return [("\n".join(" ".join(w for w, _, _ in l) for l in lines(ws)), ws[0][1], ws[-1][2]) for ws in cues]


def written(words: list[tuple[str, float, float]], subs: dict[str, str]) -> list[tuple[str, float, float]]:
    """Words said one way and read another: {"eleven percent": "11%"}. Longer phrases first."""
    for said, text in sorted(subs.items(), key=lambda x: -len(x[0])):
        keys, i = said.lower().split(), 0
        n = len(keys)
        while i + n <= len(words):
            part = [w.lower() for w, _, _ in words[i:i + n]]
            if part[:-1] == keys[:-1] and part[-1].rstrip(".,;:?!") == keys[-1]:
                end = part[-1][len(keys[-1]):]
                words = words[:i] + [(text + end, words[i][1], words[i + n - 1][2])] + words[i + n:]
            i += 1
    return words


def stamp(s: float) -> str:
    ms = round(s * 1000)
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def srt(video: str) -> None:
    d = ROOT / "src/videos" / video
    script = json.loads((d / "script.json").read_text())
    timing = json.loads((d / "timing.json").read_text())
    words, start = [], 0.0
    for s in script["scenes"]:
        b, dur = check.scene_time(script, timing, s)
        for at, clip in zip(b, timing[s["id"]]):
            if "words" not in clip:
                sys.exit(f"{video}: no word times yet: run .venv/bin/python scripts/align.py {video}")
            words += [(str(w), start + at + float(x), start + at + float(y)) for w, x, y in clip["words"]]
        start += round(dur * FPS) / FPS  # scenes last a whole number of frames, as in src/engine.tsx
    cues = chunks(written(words, script.get("subs", {})))
    series, vid_id = video.split("/")
    out = ROOT / "videos" / series / "parts" / f"{vid_id}.srt"
    out.parent.mkdir(parents=True, exist_ok=True)
    # A cue stays until the next one starts, if that is soon, so the text does not blink between phrases.
    body = [f"{i}\n{stamp(a)} --> {stamp(min(cues[i][1], b + 0.6) if i < len(cues) else b + 0.6)}\n{text}\n" for i, (text, a, b) in enumerate(cues, 1)]
    text = "\n".join(body)
    if not out.is_file() or out.read_bytes() != text.encode():
        tmp = out.with_suffix(".srt.tmp")
        tmp.write_text(text)
        tmp.replace(out)
    print(f"{video}: {len(cues)} subtitles -> {out.relative_to(ROOT)}")


if __name__ == "__main__":
    assert chunks([("Nine", 0, 0.3), ("people", 0.3, 0.6), ("got", 0.6, 0.8), ("on.", 0.8, 1), ("Eight", 1.2, 1.5), ("left.", 1.5, 2.1)]) == [("Nine people got on.", 0, 1), ("Eight left.", 1.2, 2.1)]
    long = chunks([(w, i, i + 1) for i, w in enumerate("In this example, Maya earns three thousand one hundred dollars a month and pays half of the rent.".split())])
    assert len(long) == 2 and all(len(l) <= 44 for c in long for l in c[0].split("\n")), long
    assert written([("takes", 0, 1), ("eleven", 1, 2), ("percent.", 2, 3)], {"eleven percent": "11%"}) == [("takes", 0, 1), ("11%.", 1, 3)]
    for v in check.expand(sys.argv[1:]):
        srt(v)
