"""Reconstruct the pinned renderer's inline audio, or decline before encoding.

The renderer mixes signed 16-bit tracks ten at a time. Positive and negative
sums bound *every* intermediate group. If a clipped sum could change sign
or amplitude depending on grouping, use the browser. Audio in authored scenes is checked separately by the stitcher.
"""
import hashlib
import json
import math
from pathlib import Path
import re
import sys
import wave

import numpy as np
import soundfile as sf

STEP = 48000 // 30
MAX_ACTIVE = 256 * 1024 * 1024
# In this build Chromium decodes this specific 48 kHz loop via float PCM.
# Never extrapolate this conversion to a replacement bed or another codec.
PLUCK = "294efe1dc5be726c69b8c56118a00050e4ff2b05c4b10b77485a9b3d1f828306"


def samples(assets, name):
    if not re.fullmatch(r"[\w.-]+(?:/[\w.-]+)*", name) or any(k in (".", "..") for k in name.split("/")):
        raise ValueError("ambiguous asset path")
    path = assets / name
    if path.resolve() != (Path("public") / name).resolve() or not path.resolve().is_relative_to(Path("public").resolve()):
        raise ValueError("unstaged asset")
    info = sf.info(path)
    if (info.subtype != "PCM_16" or info.channels not in (1, 2) or info.samplerate not in (24000, 48000)
            or not 0 < info.frames <= 240 * info.samplerate):
        raise ValueError("unsupported PCM format or length")
    if name == "music/pluck.flac":
        if hashlib.sha256(path.read_bytes()).hexdigest() != PLUCK:
            raise ValueError("unverified loop")
    elif info.format != "WAV" or info.endian == "BIG" or not name.endswith(".wav"):
        raise ValueError("unverified format")
    data, rate = sf.read(path, dtype="int16", always_2d=True)
    if len(data) != info.frames:
        raise ValueError("truncated PCM")
    if name == "music/pluck.flac":
        data -= (data > 0)
    return data if rate == 48000 else data.repeat(2, axis=0)


def positive(value):
    return isinstance(value, (float, int)) and math.isfinite(value) and 0 < value <= 1


def mix(plan, assets):
    total = plan["total"]
    bed = plan["bed"]
    clips = sorted(plan["clips"], key=lambda c: c["at"])
    if not isinstance(total, int) or not 0 < total <= 30 * 3600 or len(clips) > 5000:
        raise ValueError("unsupported duration or track count")
    seen = set()
    if bed:
        loop = samples(assets, bed["file"])
        if len(loop) % STEP or not positive(bed["volume"]):
            raise ValueError("fractional loop or gain")
        seen.add((bed["file"], 0))
    for cue in clips:
        at, stop = cue["at"], cue.get("stop", total)
        skip, n = cue.get("skip", 0), cue.get("n", total)
        if (any(type(v) is not int for v in (at, stop, skip, n)) or not 0 <= at < stop <= total
                or not 0 <= skip <= total * 100 or not 0 < n <= total * 100 or not positive(cue.get("volume", 1))):
            raise ValueError("unsupported cue")
        key = cue["file"], at
        if key in seen:
            raise ValueError("coincident cues")
        seen.add(key)
    if not seen:
        raise ValueError("silent")
    active = {}
    active_bytes = loop.nbytes if bed else 0
    heard = False
    for first in range(0, total, 240):
        end = min(total, first + 240)
        hi = np.zeros(((end - first) * STEP, 2), dtype=np.int32)
        lo = np.zeros_like(hi)

        def add(start, data):
            hi[start:start + len(data)] += np.maximum(data, 0)
            lo[start:start + len(data)] += np.minimum(data, 0)

        if bed:
            pos = first * STEP % len(loop)
            for start in range(first, end):
                gain = bed["volume"] * min(1, start / 30, (total - start) / 30)
                add((start - first) * STEP, (loop[pos:pos + STEP] * gain).astype(np.int16))
                pos = (pos + STEP) % len(loop)
        for i, cue in enumerate(clips):
            at = cue["at"]
            if at >= end:
                break
            if at >= first:
                data = samples(assets, cue["file"])
                skip = cue.get("skip", 0) * STEP
                if skip >= len(data):
                    raise ValueError("empty clip")
                # A slice retains its complete array, even near the end of a take.
                active_bytes += data.nbytes
                if active_bytes > MAX_ACTIVE:
                    raise ValueError("too many simultaneous samples")
                active[i] = data[skip:], data.nbytes
            if i not in active:
                continue
            start = max(first, at)
            stop = min(cue.get("stop", total), at + cue.get("n", total))
            data, size = active[i]
            n = min(len(data), (min(stop, end) - start) * STEP)
            block = data[:n]
            if "volume" in cue:
                # Trailing fades count to the *cue's* end even past the film.
                gain = cue["volume"]
                if "n" in cue:
                    ticks = at + cue["n"] - start - np.arange(math.ceil(n / STEP))
                    gain = (gain * np.minimum(1, ticks / 4)).repeat(STEP)[:n, None]
                block = (block * gain).astype(np.int16)
            add((start - first) * STEP, block)
            if n == len(data) or stop <= end:
                del active[i]
                active_bytes -= size
            else:
                active[i] = data[n:], size
        # Saturation is order-independent if every contribution to that
        # particular sample has the same sign. Otherwise reject any unsafe
        # subtotal, even if the *final* sum would be within range.
        result = hi + lo
        if hi.max() > 32767 or lo.min() < -32768:
            if ((hi > 32767) & (lo < 0)).any() or ((lo < -32768) & (hi > 0)).any():
                raise ValueError("possible intermediate clipping")
            np.clip(result, -32768, 32767, out=result)
        result = result.astype("<i2")
        heard = heard or result.any()
        yield result
    if not heard:
        raise ValueError("no audible samples")


def write(plan, assets, file):
    with wave.open(str(file), "wb") as out:
        out.setparams((2, 2, 48000, 0, "NONE", ""))
        for block in mix(plan, assets):
            out.writeframesraw(block)


if __name__ == "__main__":
    try:
        write(json.load(sys.stdin), Path(sys.argv[1]), sys.argv[2])
    except (ValueError, OSError, RuntimeError) as exc:
        sys.exit(str(exc)[:128])
