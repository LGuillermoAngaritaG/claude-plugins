"""A single spoken-line change in a scene-local composition, with full new audio."""
from fractions import Fraction
import hashlib
import os
from pathlib import Path
import re

from inputs import digest, picture_key, public_key, read, score_mode, source_key, stamp
from splice import Incompatible, windows


def narration_inputs(video, files, timeline):
    """An independent proof for one changed spoken line. No visual code is masked."""
    if (not timeline or os.getenv("VIDEO_ALL_AUDIO") == "1" or os.getenv("VIDEO_SCENE_IDR") == "0"
            or os.getenv("VIDEO_RETIME", "1") != "1" or score_mode(files) != "1"):
        return None
    folder = f"src/videos/{video}"
    script, timing = (f"{folder}/{key}.json" for key in ("script", "timing"))
    if script not in files or timing not in files:
        return None
    config, clips = read(Path(script)), read(Path(timing))
    if (not isinstance(config, dict) or not isinstance(clips, dict) or config.get("type", "math") != "math"
            or any(key in config for key in ("from", "recording", "google"))):
        return None
    scenes = config.pop("scenes", [])
    if (not isinstance(scenes, list) or not all(isinstance(s, dict) for s in scenes)
            or len(scenes) != len(timeline) or set(clips) != {row[0] for row in timeline}):
        return None
    signatures = []
    for scene, (sid, start, end) in zip(scenes, timeline):
        lines = scene.pop("lines", [])
        takes = clips[sid]
        if (scene.get("id") != sid or not isinstance(lines, list) or not isinstance(takes, list)
                or len(lines) != len(takes) or end <= start):
            return None
        hashes = []
        for line, take in zip(lines, takes):
            name = take.get("file") if isinstance(take, dict) else None
            if not isinstance(name, str) or not re.fullmatch(r"[\w.-]+\.wav", name):
                return None
            wav = stamp(Path("public/audio") / video / name)
            if not wav:
                return None
            hashes.append(digest(line, take, wav))
        signatures.append([sid, start, end, hashes])
    source = source_key(files, neutral={script: None, timing: None})
    base = digest(picture_key(video, files, source, public_key()), config, scenes)
    return dict(base=base, signatures=signatures)


def narration_change(previous, current):
    """Prove an unchanged prefix and a uniformly shifted suffix."""
    old, new = previous.get("narration"), current.get("narration")
    if not old or not new or old.get("audited") is not True or old["base"] != new["base"] or len(old["signatures"]) != len(new["signatures"]):
        return None
    shift = 0
    changed_line = None
    for (sid, a, b, before), (name, start, end, after) in zip(old["signatures"], new["signatures"]):
        if sid != name or a + shift != start or len(before) != len(after):
            return None
        if before != after:
            if changed_line or sum(x != y for x, y in zip(before, after)) != 1:
                return None
            changed_line = (sid, a, b, end)
            shift = end - b
        elif b + shift != end:
            return None
    if previous["total"] + shift != current["total"]:
        return None
    return changed_line


def shift_picture(original, patch, dest, first, old_end, new_end, old_total, total):
    """Mux a new scene between complete IDRs and carry forward only the new soundtrack."""
    import av
    import heapq
    from framescan import groups
    from splice import audio_key, require, update
    with av.open(str(original)) as src, av.open(str(patch)) as scene:
        def dimensions(c):
            v = c.streams.video[0]
            return v.width, v.height
        size = dimensions(src)
        require(size == dimensions(scene), "picture dimensions changed")
        old_config, before, _ = groups(original, *size, old_total)
        new_config, _, _ = groups(patch, *size, new_end - first)
        require(old_config == new_config, "picture formats differ")
        cuts = {a for a, _, _ in before} | {old_total}
        require(first in cuts and old_end in cuts and old_total - old_end == total - new_end,
                "unverified scene boundary")
        audio = scene.streams.audio[0]
        require(audio.codec_context.sample_rate == 48000 and audio.start_time == 0
                and audio.frames == (total * 1600 + 1023) // 1024 + 2
                and 0 <= audio.duration * audio.time_base * 48000 - total * 1600 <= 1072,
                "incomplete new audio")
        sound = audio_key(patch)
        require(sound is not None, "invalid AAC")
        src_v = src.streams.video[0]
        tick = int(Fraction(1, 30) / src_v.time_base)
        # H.264 packets are in decode order. Do not split B frames on PTS.
        def pictures():
            for i, p in enumerate(src.demux(src_v)):
                if not p.size:
                    continue
                if i == first:
                    for q in scene.demux(scene.streams.video[0]):
                        if q.size:
                            q.pts += first * tick
                            q.dts += first * tick
                            yield q
                if i < first:
                    yield p
                elif i >= old_end:
                    p.pts += (new_end - old_end) * tick
                    p.dts += (new_end - old_end) * tick
                    yield p
        expected = hashlib.sha256()
        with av.open(str(patch)) as track, av.open(str(dest), "w", format="mp4") as out:
            v = out.add_stream_from_template(src_v)
            a = out.add_stream_from_template(track.streams.audio[0])
            sounds = (p for p in track.demux(track.streams.audio[0]) if p.size)
            for p in heapq.merge(pictures(), sounds, key=lambda p: p.dts * p.time_base):
                if p.stream.type == "video":
                    update(expected, p)
                    p.stream = v
                else:
                    p.stream = a
                out.mux(p)
    actual = hashlib.sha256()
    with av.open(str(dest)) as check:
        for p in check.demux(check.streams.video[0]):
            if p.size:
                update(actual, p)
    verified, after, _ = groups(dest, *size, total)
    boundaries = {a for a, _, _ in after} | {total}
    require(verified == old_config and expected.digest() == actual.digest()
            and first in boundaries and new_end in boundaries, "shifted packet verification failed")
    require(sound == audio_key(dest), "mux changed the new soundtrack")


def replace(video, raw, expected, previous, current, change, render, stats):
    sid, first, old_end, end = change
    count = end - first
    if count < 4 or count > current["total"] * .75:
        raise Incompatible("scene length outside patch limits")
    old_span = first, old_end
    if windows(raw, [old_span], previous["total"]) != [old_span]:
        raise Incompatible("scene does not start and end at closed keyframes")
    patch = Path(f"out/previews/{video}/replace-{first}-{end}.mp4")
    output = raw.with_suffix(".retiming.mp4")
    try:
        log = render("--narration-frames", f"{first}:{end}")
        if log.strip() != str(patch):
            raise Incompatible("unexpected partial render output")
        shift_picture(raw, patch, output, first, old_end, end, previous["total"], current["total"])
        if stamp(raw) != expected:
            raise RuntimeError(f"{video}: original changed during narration edit. Build again.")
        output.replace(raw)
        print(f"{video}: {sid}. Rendered {count}/{current['total']} frames and rebuilt the complete soundtrack.", flush=True)
        if stats is not None:
            stats.update(narration_scene=sid, shifted_frames=end - old_end)
        return "", count
    finally:
        patch.unlink(missing_ok=True)
        output.unlink(missing_ok=True)
