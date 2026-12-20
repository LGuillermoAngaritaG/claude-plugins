#!/usr/bin/env python3
"""How far the bed sits under the voice, measured on the files rather than guessed. Music belongs about 20 dB under the
voice: closer than 15 dB it fights the words, further than 26 dB it is lost on a phone speaker. An ambience of
public/sfx/ (the drone of the stories) has no melody to fight the words and may sit closer: 10 to 20 dB.

It reads the voice clips of the video, the bed and its `vol` from index.tsx, and prints the difference as the render
plays them: a mono file comes out 3 dB above its measured level, and the engine raises the bed by 3 dB (see the bed in
src/engine.tsx).
Usage: python3 scripts/mix.py <series | series/id> [...]
"""
import json
import math
import re
import subprocess
import sys
from pathlib import Path

from inputs import digest, read, save, stamp, tools
import check  # scripts/check.py: expand()

ROOT = Path(__file__).resolve().parent.parent
MUSIC, AMBIENCE = (15, 26), (10, 20)  # dB under the voice: (closest, furthest)


def measure(batch: list[Path]) -> list[float]:
    """One independent EBU filter per clip in a single ffmpeg process. Label each result, as they finish out of order."""
    cmd = ["ffmpeg", "-nostats", "-hide_banner"]
    for f in batch:
        cmd += ["-i", str(f)]
    graph = ";".join(f"[{i}:a:0]ebur128@c{i}=framelog=quiet[m{i}]" for i in range(len(batch)))
    cmd += ["-filter_complex", graph]
    for i in range(len(batch)):
        cmd += ["-map", f"[m{i}]"]
    proc = subprocess.run(cmd + ["-f", "null", "-"], capture_output=True, text=True)
    if proc.returncode:
        raise RuntimeError(proc.stderr.strip().splitlines()[-1])
    info = proc.stderr.split("Stream mapping:")[0]
    streams = {}
    for k, s in re.findall(r"Stream #(\d+):\d+[^\n]*?Audio: (.*)", info):
        streams.setdefault(int(k), s)  # same first audio stream as [i:a:0], even with cover art
    levels = {int(k): float(s) for k, s in re.findall(r"\[ebur128@c(\d+) [^\]]+\] Summary:\s*Integrated loudness:\s*I:\s+(-?[\d.]+) LUFS", proc.stderr)}
    if len(levels) != len(batch) or len(streams) != len(batch):
        raise RuntimeError("ffmpeg returned an incomplete loudness report")
    return [levels[i] + (3.01 if re.search(r"\b(mono|1 channels?)\b", streams[i]) else 0) for i in range(len(batch))]


def levels(video: str, files: list[Path]) -> list[float]:
    """Keep one measurement per file in this video. Only new or replaced takes need measuring."""
    cache = ROOT / "out/build/mix" / f"{video}.json"
    tool = tools("ffmpeg", __file__)
    keys = {f: digest(str(f), stamp(f), tool) for f in files}
    previous = read(cache, {})
    previous = previous if isinstance(previous, dict) else {}
    values = {k: previous[k] for k in keys.values() if isinstance(previous.get(k), (float, int))}
    todo = [f for f, k in keys.items() if k not in values]
    for start in range(0, len(todo), 48):
        batch = todo[start:start + 48]
        for f, level in zip(batch, measure(batch), strict=True):
            values[keys[f]] = level
    save(cache, values)
    return [values[keys[f]] for f in files]


def under(voice: float, bed: float, vol: float) -> float:
    """dB between the voice and the bed as the engine plays it: at `vol`, raised by the square root of two."""
    return voice - (bed + 20 * math.log10(vol * math.sqrt(2)))


def mix(video: str) -> int:
    d = ROOT / "src/videos" / video
    src = (d / "index.tsx").read_text()
    m = re.search(r"bed:\s*\{\s*name:\s*'([^']+)'(?:,\s*vol:\s*([\d.]+))?", src)
    if not m and re.search(r"bed:\s*null", src):
        print(f"{video}: mix: no bed")
        return 0
    # A video with no bed of its own gets the engine's default, BED in src/engine.tsx.
    m = m or re.search(r"BED = \{name:\s*'([^']+)'(?:,\s*vol:\s*([\d.]+))?", (ROOT / "src/engine.tsx").read_text())
    name, vol = m.group(1), float(m.group(2) or 0.12)
    bed = ROOT / "public" / (name if "." in name else f"sfx/{name}.wav")
    script = json.loads((d / "script.json").read_text())
    timing = json.loads((d / "timing.json").read_text())
    clips = [ROOT / "public/audio" / video / c["file"] for s in script["scenes"] for c in timing[s["id"]]]
    if not clips:
        print(f"{video}: mix: no narration")
        return 0
    try:
        *speech, music = levels(video, [*clips, bed])
    except RuntimeError as e:
        sys.exit(f"{video}: mix check failed: {e}")
    voice = sorted(speech)[len(clips) // 2]  # the median line
    gap = under(voice, music, vol)
    low, high = AMBIENCE if "." not in name else MUSIC
    aim = (low + high) / 2
    to = vol * 10 ** ((gap - aim) / 20)
    verdict = "fine" if low <= gap <= high else f"too loud: lower vol to about {to:.2f}" if gap < low else f"too quiet: raise vol to about {min(1, to):.2f}"
    print(f"{video}: mix: the bed {name} at vol {vol} sits {gap:.1f} dB under the voice ({verdict}; {low} to {high} dB fits)")
    return 0 if low <= gap <= high else 1


if __name__ == "__main__":
    assert abs(under(-17, -12.6, 0.1) - 12.6) < 0.05  # a Kokoro line (mono, -20 measured) over the Dictaria bed at 0.1: 12.6 dB, too loud
    sys.exit(1 if sum(mix(v) for v in check.expand(sys.argv[1:])) else 0)
