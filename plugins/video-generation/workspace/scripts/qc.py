#!/usr/bin/env python3
"""Checks the finished files: what the checks before the render cannot see (a lost sound track, a picture that failed
to load, a broken encode).

Each part, videos/<series>/parts/<id>.mp4, must have sound at the loudness that scripts/stitch.sh sets (-16 LUFS
within 1 LU, true peak at most -1 dBTP), no silence of 1.5 s or more, no picture frozen for 5 s or more (outside the
recap of a math video, which is a list by design), no flicker and, when it is upright, no black half second. A note
(not a problem) names each stretch of 3 s or more where almost nothing moves. Each
problem names its scene and its second in the part. For each flicker it writes the frames, out/flicker/<id>-<second>.jpg.
The checked part stays available for review. A failure stops replacement of the joined video.
Usage: .venv/bin/python scripts/qc.py <series | series/id> [...]
       --incremental can reuse verified picture measurements. --refresh replaces them after a complete scan.
       node scripts/render.mjs <series/id> --draft [--scene name] --qc  (early warning, before mastering)
"""
import json
import re
import subprocess
import sys
from tempfile import NamedTemporaryFile, TemporaryFile
from pathlib import Path

import numpy as np

import check  # scripts/check.py: expand(), cues()

ROOT = Path(__file__).resolve().parent.parent
TARGET, PEAK = -16.0, -1.0


def spans(log: str, start: str, end: str, length: float) -> list[tuple[float, float]]:
    """(from, to) of every stretch a detector reports. A stretch still open when the file ends runs to its end."""
    starts = [float(x) for x in re.findall(start + r"\s*(-?[\d.]+)", log)]
    ends = [float(x) for x in re.findall(end + r"\s*(-?[\d.]+)", log)]
    return [(max(0.0, a), ends[i] if i < len(ends) else length) for i, a in enumerate(starts)]


# Flicker: a patch that jumps and comes back (A, B, A) again and again. A cut, a move or a pop jumps once, so it does
# not count. Seen in 3D: striped or toothed parts turning too fast per frame (they strobe), ghosted layers and
# shadows that change from frame to frame. Calibrated 2026-11-02 on the 3D videos (real flicker 0.9 to 15 % of the
# picture) and a cutout Short (at most 0.5 %).
BLOCK, JUMP, TIMES, WINDOW, SHARE = 20, 10, 3, 8, 0.006


# Stillness: the viewer of a channel's video should always have something moving. A block counts as moving when it differs by
# STIR or more from half a second before; a stretch of CALM seconds where fewer than QUIET of the blocks move is reported.
# It sees what the dead-stretch check of stills.mjs cannot: inside 3D scenes and clips.
STIR, CALM, QUIET = 3, 3.0, 0.002


def watch(path: Path, w: int, h: int, fps: float):
    """Flicker and motion checks alone, also used by the synthetic test clips."""
    return scan(path, w, h, fps)[0]


def video_filters(w, h, detect):
    filters = []
    if detect:
        filters.append("freezedetect=n=0.0001:d=5")
        if h > w:
            filters.append("blackdetect=d=0.5:pix_th=0.03")
    filters.append(f"scale={max(1, w // BLOCK)}:{max(1, h // BLOCK)}:flags=area,format=gray")
    return filters


def measure(path, dest):
    """Make provisional picture measurements while the same picture is being remuxed.

    The scratch file has no audio levels or verdict. Only a master with
    matching H.264 configuration, timestamps and packets can consume it.
    """
    from framescan import FF, Picture
    data = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
        "stream=width,height,nb_frames", "-of", "json", path]))["streams"][0]
    w, h, n = data["width"], data["height"], int(data["nb_frames"])
    unit = max(1, w // BLOCK) * max(1, h // BLOCK)
    filters = video_filters(w, h, True)
    picture = Picture.prepare(path, dest, w, h, n, unit, filters)
    if not picture:
        return
    raw = bytearray(n * unit)
    cmd = [*FF, "-i", str(path), "-map", "0:v:0", "-an", "-vf", ",".join(filters),
           "-fps_mode", "passthrough", "-f", "rawvideo", "pipe:1"]
    with TemporaryFile() as log, subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=log, bufsize=1 << 20) as feed:
        with feed.stdout:
            if feed.stdout.readinto(raw) != len(raw) or feed.stdout.read(1):
                return
        if feed.wait():
            return
        log.seek(0)
        picture.audio = None
        picture.save(raw, log.read().decode(errors="replace"))


def scan(path: Path, w: int, h: int, fps: float, *, detect=False, sound=False, expected=None,
         cache=None, refresh=False, stats=None, on_flickers=None, measured=None):
    """Decode each frame once. Run detectors at original size, then send the same area averages to Python."""
    bw, bh = max(1, w // BLOCK), max(1, h // BLOCK)
    filters = video_filters(w, h, detect)
    audio = ["-map", "0:a:0", "-af", "ebur128=peak=true:framelog=quiet,silencedetect=n=-45dB:d=1.5", "-f", "null", "-"]
    evidence = None
    if stats is None:
        stats = {}
    stats.update(frames=expected, decoded=expected, reason="full scan requested" if refresh else "unsupported timeline")
    def complete(result, report, raw):
        if on_flickers and result[0]:
            on_flickers(result[0], evidence)
        if evidence:
            evidence.save(raw, report)
        return result, report

    if cache is not None and detect and sound and fps == 30 and expected:
        from framescan import Picture
        evidence = Picture.prepare(path, cache, w, h, expected, bw * bh, filters, stats)
        reused = evidence.reuse(audio, stats, measured) if evidence and not refresh else None
        if reused is not None:
            raw, report = reused
            result = blocks(memoryview(raw), bw, bh, fps, expected)
            stats.update(decoded=evidence.decoded, sound_reused=evidence.sound_reused, reason="verified reuse")
            if measured:
                stats.update(decoded=expected, overlapped=True, reason="verified parallel scan")
            return complete(result, report, raw)
    capture = bytearray() if evidence else None
    # Keep CPU headroom for the next part's render. Large decoder and filter
    # pools cost more than they save when every frame ends in a small grid.
    cmd = ["ffmpeg", "-nostdin", "-xerror", "-nostats", "-hide_banner", "-threads", "4", "-filter_threads", "2",
           "-i", str(path), "-map", "0:v:0",
           "-vf", ",".join(filters), "-fps_mode", "passthrough", "-f", "rawvideo", "pipe:1"]
    if sound:
        cmd += audio
    with TemporaryFile() as log, subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=log, bufsize=1 << 20) as feed:
        try:
            result = blocks(feed.stdout, bw, bh, fps, expected, capture=capture)
        finally:
            feed.stdout.close()
        code = feed.wait()
        log.seek(0)
        report = log.read().decode(errors="replace")
    if code:
        raise RuntimeError(f"{path}: incomplete picture scan. {report[-400:]}")
    return complete(result, report, capture)


def blocks(stream, bw: int, bh: int, fps: float, expected=None, *, capture=None):
    """Track alternating and quiet blocks in a rolling half-second window."""
    size = bw * bh
    past: list[np.ndarray] = []  # the last half second, oldest first
    back = max(2, round(fps / 2))
    n, hits, seen = 0, {}, np.zeros(size, np.uint8)  # seen: bit i set when the block jumped and came back i frames ago
    still, calm = [], None
    def read_frame():
        if isinstance(stream, memoryview):
            return stream[n * size:(n + 1) * size]
        return stream.read(size)

    while len(raw := read_frame()) == size:
        if capture is not None:
            capture.extend(raw)
        c = np.frombuffer(raw, np.uint8).astype(np.int16)
        if n >= 2:
            a, b = past[-2], past[-1]
            jump = (np.abs(c - a) < JUMP // 2) & (((b - a > JUMP) & (b - c > JUMP)) | ((a - b > JUMP) & (c - b > JUMP)))
            seen = (seen << 1) | jump
            bad = np.flatnonzero(np.bitwise_count(seen) >= TIMES)
            if len(bad) > SHARE * size:
                xs, ys = bad % bw, bad // bw
                hits[n - 1] = (len(bad) / size, (int(xs.min()) * BLOCK, int(ys.min()) * BLOCK, (int(xs.max()) + 1) * BLOCK, (int(ys.max()) + 1) * BLOCK))
        if len(past) == back:
            if np.count_nonzero(np.abs(c - past[0]) >= STIR) < QUIET * size:
                calm = n - back if calm is None else calm
            elif calm is not None:
                still.append((calm / fps, n / fps))
                calm = None
            past.pop(0)
        past.append(c)
        n += 1
    if expected is not None and n != expected:
        raise RuntimeError(f"decoded {n} frames, expected {expected} from the timeline")
    if n == 0 or raw:
        raise RuntimeError(f"incomplete picture scan after {n} frames")
    if calm is not None:
        still.append((calm / fps, n / fps))
    runs = []
    for f in sorted(hits):
        if runs and f - runs[-1][1] <= fps / 5:
            runs[-1][1] = f
        else:
            runs.append([f, f])
    worst = [max(range(f0, f1 + 1), key=lambda f: hits.get(f, (0,))[0]) for f0, f1 in runs]
    return [(f0, f1, m, *hits[m]) for (f0, f1), m in zip(runs, worst)], [(x, y) for x, y in still if y - x >= CALM]


def frames(path: Path, at: int, box: tuple[int, int, int, int], out: Path, *, seek=False) -> None:
    """Four frames side by side from frame `at` - 2, cut to the box that flickers: what to look at."""
    x0, y0, x1, y1 = box
    out.parent.mkdir(parents=True, exist_ok=True)
    # Seek to a whole second before the strip on our CFR renders. This avoids decoding the
    # entire prefix once per warning on long videos. Retain the full scan for other frame rates.
    start = max(0, (at - 2) // 30 - 1) if seek else 0
    at -= start * 30
    select = f"select='between(n,{at - 2},{at + 1})',crop={x1 - x0}:{y1 - y0}:{x0}:{y0}"
    tile = "scale=1600:480:force_original_aspect_ratio=decrease:force_divisible_by=2,tile=4x1"
    # FFmpeg can exit successfully with no output. Never leave an old image
    # under a new proof, or publish a partial strip after a failed decode.
    with NamedTemporaryFile(dir=out.parent, suffix=".jpg", delete=False) as handle:
        tmp = Path(handle.name)
    try:
        subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-xerror", "-y", *(["-ss", str(start)] if start else []),
                        "-i", str(path), "-an", "-vf", f"{select},{tile}", "-fps_mode", "passthrough",
                        "-frames:v", "1", str(tmp)], check=True)
        if not tmp.stat().st_size:
            raise RuntimeError(f"{path}: no evidence frames for {out.name}")
        tmp.replace(out)
    finally:
        tmp.unlink(missing_ok=True)


def can_seek(path, picture):
    """A nominal rate alone does not make FFmpeg timestamps reliable frame indices."""
    if (picture.get("avg_frame_rate") != "30/1" or picture.get("r_frame_rate") != "30/1"
            or float(picture.get("start_time", -1)) != 0):
        return False
    try:
        import av
        import splice
        with av.open(str(path)) as video:
            splice.timeline(video)
        return True
    except (ImportError, ValueError, OSError, IndexError, TypeError):
        return False


def qc(vid: str, draft: Path | None = None, offset: float = 0, *, cache=None, refresh=False, stats=None, measured=None) -> int:
    series, vid_id = vid.split("/")
    part = draft or ROOT / "videos" / series / "parts" / f"{vid_id}.mp4"
    if not part.exists():
        print(f"{vid}: qc: {part.relative_to(ROOT)} is missing: build the video first")
        return 1
    d = ROOT / "src/videos" / vid
    script = json.loads((d / "script.json").read_text())
    timing = json.loads((d / "timing.json").read_text())
    scenes, t = [], 0.0
    for s in script["scenes"]:
        dur = check.scene_time(script, timing, s)[1]
        scenes.append((s["id"], t))
        t += dur
    # Scene starts lie on frame boundaries. FFmpeg prints seconds rounded to
    # microseconds. Never move the preceding frame into the recap exemption.
    def scene(at):
        return next(name for name, start in reversed(scenes) if at + offset + 1e-6 >= start)

    def recap(at):
        return (script.get("type", "math") == "math" and scenes[-1][0] == "recap"
                and at + offset + 1e-6 >= scenes[-1][1])

    fields = "stream=codec_type,width,height,r_frame_rate,avg_frame_rate,start_time,duration:format=duration"
    probe = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", fields, "-of", "json", part]))
    length = float(probe["format"]["duration"])
    picture = next(s for s in probe["streams"] if s["codec_type"] == "video")
    audio = next((s for s in probe["streams"] if s["codec_type"] == "audio"), None)
    sound = audio is not None
    num, den = picture["r_frame_rate"].split("/")
    fps = int(num) / int(den)

    visual = []

    def strips(flickers, evidence):
        seek = can_seek(part, picture)
        reused = 0
        for f0, f1, m, share, box in flickers:
            a = f0 / fps
            out = ROOT / "out" / ("preview-flicker" if draft else "flicker") / series / f"{vid_id}-{a + offset:.1f}.jpg"
            def render():
                frames(part, m, box, out, seek=seek)
            if evidence and seek:
                reused += evidence.strip(m, box, out, render)
            else:
                render()
            visual.append(f"flicker from {a:.1f} s to {f1 / fps + 0.03:.1f} s ({share:.1%} of the picture), in scene {scene(a)}: see {out.relative_to(ROOT)}")
        if stats is not None:
            stats.update(strips=len(flickers), strips_reused=reused)

    (_, calm), log = scan(part, picture["width"], picture["height"], fps, detect=True, sound=sound,
                         expected=round(t * 30) if draft is None else None, cache=cache, refresh=refresh,
                         stats=stats, on_flickers=strips, measured=measured)
    problems, level = [], ""
    if draft is None:
        if fps != 30 or picture.get("avg_frame_rate") != "30/1":
            problems.append(f"expected constant 30 fps, got {picture['r_frame_rate']} with average {picture.get('avg_frame_rate')}")
        if abs(length - t) > 0.15:
            problems.append(f"file lasts {length:.2f} s, timeline lasts {t:.2f} s")
        for track in [picture, audio]:
            if track is None:
                continue
            start, dur = float(track.get("start_time", 0)), float(track.get("duration", 0))
            if abs(start) > 1/30 or abs(dur - t) > 0.15:
                problems.append(f"{track['codec_type']} starts at {start:.3f} s and lasts {dur:.2f} s, expected {t:.2f} s from zero")
    if not sound:
        problems.append("no sound track")
    else:
        loud = float(re.findall(r"I:\s+(-?(?:[\d.]+|inf)) LUFS", log)[-1])
        peak = float(re.findall(r"Peak:\s+(-?(?:[\d.]+|inf)) dBFS", log)[-1])
        level = f", {loud:.1f} LUFS, true peak {peak:.1f} dBTP"
        if draft is None and abs(loud - TARGET) > 1:
            problems.append(f"loudness {loud:.1f} LUFS, not {TARGET:.0f} within 1")
        if draft is None and peak > PEAK:
            problems.append(f"true peak {peak:.1f} dBTP, above {PEAK:.0f}")
        for a, b in spans(log, "silence_start:", "silence_end:", length):
            problems.append(f"silence from {a:.1f} s to {b:.1f} s, in scene {scene(a)}")
    for a, b in spans(log, "freeze_start:", "freeze_end:", length):
        if not recap(a):
            problems.append(f"picture frozen from {a:.1f} s to {b:.1f} s, in scene {scene(a)}")
    for a, b in spans(log, "black_start:", "black_end:", length):
        problems.append(f"black picture from {a:.1f} s to {b:.1f} s, in scene {scene(a)}")
    problems.extend(visual)

    print(f"{vid}: qc: {len(problems)} problem(s)  ({length:.1f} s{level})")
    for p in problems:
        print(f"  {p}")
    for a, b in calm:
        if not recap(a):
            print(f"  note: almost nothing moves from {a:.1f} s to {b:.1f} s, in scene {scene(a)}")
    return len(problems)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--draft"]:
        _, _, vid, path, first = sys.argv
        print(f"Draft from {int(first)/30:.2f} s. Times are clip-relative. Recheck flicker and levels on the full mastered part.")
        sys.exit(1 if qc(vid, Path(path).resolve(), int(first) / 30) else 0)
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    measured = None
    if mode == "--measured":
        if len(sys.argv) != 4 or "/" not in sys.argv[3]:
            sys.exit("Expected --measured <picture.bin> <series/id>")
        measured = Path(sys.argv.pop(2))
    cached = mode in ("--incremental", "--refresh", "--measured")
    videos = check.expand(sys.argv[2:] if cached else sys.argv[1:])
    if not videos:
        sys.exit("Usage: scripts/qc.py [--incremental | --refresh] <series | series/id> [...]")
    bad = 0
    for v in videos:
        stats = {}
        if cached:
            from inputs import safe_video, save
            safe_video(v)
        bad += qc(v, cache=ROOT / "out/build/grids" / f"{v}.bin" if cached else None,
                  refresh=mode == "--refresh", stats=stats, measured=measured)
        if cached and stats:
            # Separate diagnostics keep the findings and their review keys independent of reuse.
            try:
                save(ROOT / "out/build/logs" / v / "scan.json", stats)
            except OSError:
                pass  # Diagnostic only. It does not change the findings.
    if bad:
        print("The checked parts remain available for review. Resolve the findings before release.")
        print("Flicker: look at its frames; for the causes and fixes see 'Flicker' in the explainer-video media.md.")
    sys.exit(1 if bad else 0)
