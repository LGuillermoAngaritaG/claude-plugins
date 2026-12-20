"""Finish verified raw renders and join like-shaped parts with chapters. Usage: scripts/stitch.sh [series ...]"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

from inputs import CACHE, ROOT, code, digest, locked, read, record, safe_video, save, stamp, tools
from splice import audio_key


def part_path(video):
    series, name = video.split("/")
    return Path("videos") / series / "parts" / (name + ".mp4")


def receipt(path):
    return CACHE / "media" / path.with_suffix(".json")


def pending(video):
    return CACHE / "pending" / (video + ".json")


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", *args], check=True)


def ready(path, key):
    record = read(receipt(path), {})
    return (isinstance(record, dict) and record.get("key") == key
            and path.is_file() and record.get("output") == stamp(path))


def version():
    return digest(code(__file__, "scripts/inputs.py", "scripts/splice.py"), tools("ffmpeg", "ffprobe"))


def inspect_movie(path, *, count=False):
    fields = ("stream=codec_type,codec_name,width,height,pix_fmt,color_range,color_space,color_transfer,"
              "color_primaries,r_frame_rate,time_base,sample_rate,channels,channel_layout,profile,extradata_hash,"
              "nb_frames,nb_read_packets:format=duration:chapter=start_time,end_time:chapter_tags=title")
    data = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", *(["-count_packets"] if count else []), "-show_data_hash", "sha256",
        "-show_entries", fields, "-of", "json", path]))
    streams = data.get("streams", [])
    picture = [s for s in streams if s["codec_type"] == "video"]
    sound = [s for s in streams if s["codec_type"] == "audio"]
    if len(picture) != 1 or len(sound) > 1:
        raise ValueError(f"{path}: expected one video track and at most one audio track")
    c = picture[0]
    key = "nb_read_packets" if count else "nb_frames"
    counts = [int(track.get(key, 0)) for track in picture + sound]
    audio = [sound[0].get(k) for k in ("codec_name", "profile", "sample_rate", "channels", "channel_layout",
                                      "time_base", "extradata_hash")] if sound else None
    info = dict(ms=int(float(data["format"]["duration"]) * 1000), counts=counts, audio=audio, fps=c["r_frame_rate"],
                size=[c["width"], c["height"]], pixels=c["pix_fmt"],
                full=c["pix_fmt"] == "yuvj420p" or c.get("color_range") == "pc",
                format=[c.get(k) for k in ("codec_name", "pix_fmt", "color_range", "color_space",
                                            "color_transfer", "color_primaries", "time_base")])
    return info, data.get("chapters", [])


def probe(path, *, readonly=False):
    saved = CACHE / "probe" / path.with_suffix(".json")
    key = digest("tracks-v3", stamp(path), tools("ffprobe"))
    prior = record(saved)
    if (prior.get("key") == key and prior.get("ms") and prior.get("size") and prior.get("pixels")
            and prior.get("format") and isinstance(prior.get("full"), bool)
            and prior.get("verified") == digest({k: v for k, v in prior.items() if k != "verified"})):
        return prior
    info, _ = inspect_movie(path)
    info["key"] = key
    info["verified"] = digest(info)
    if not readonly:
        save(saved, info)
    return info


def full_range_series(video, *, readonly=False):
    """Legacy full-range pieces take priority only in their own aspect and chapter group."""
    raw = probe(Path(f"out/{video}.mp4"), readonly=readonly)
    if raw["full"]:
        return True
    part = part_path(video)
    for sibling in sorted(part.parent.glob("*.mp4")):
        if (sibling.stem[0].isdigit() != part.stem[0].isdigit() or sibling.name.startswith(".")
                or sibling.name.endswith("-draft.mp4")
                or not (Path("src/videos") / part.parent.parent.name / sibling.stem / "script.json").is_file()):
            continue
        try:
            other = probe(sibling, readonly=readonly)
        except (subprocess.CalledProcessError, KeyError, ValueError, FileNotFoundError):
            # A truncated previous master must not block an offline rebuild.
            # Its receipt will fail independently before any attempted join.
            continue
        if other["size"] == raw["size"] and other["full"]:
            return True
    return False


def current_master(video):
    """An unchanged raw file can need a new master if a matching full-range sibling arrived."""
    part, raw = part_path(video), stamp(Path(f"out/{video}.mp4"))
    if raw is None or not part.is_file() or record(receipt(part)).get("output") != stamp(part):
        return False
    key = digest(version(), raw, full_range_series(video, readonly=True))
    return ready(part, key)


def master(video, force=False, *, on_copy=None):
    """Two-pass EBU loudness, copy the picture unless matching an older full-range series."""
    safe_video(video)
    src, part = Path("out") / (video + ".mp4"), part_path(video)
    if not src.is_file():
        raise RuntimeError(f"Missing render {src}")
    part.parent.mkdir(parents=True, exist_ok=True)
    full_range = full_range_series(video)
    raw = stamp(src)
    key = digest(version(), raw, full_range)
    if not force and ready(part, key):
        return False
    pixels = ["-c:v", "copy"]
    if full_range and probe(src)["pixels"] == "yuv420p":
        pixels = ["-vf", "scale=in_range=tv:out_range=pc:in_color_matrix=bt709:out_color_matrix=bt601,format=yuvj420p,setparams=color_primaries=unknown:color_trc=unknown",
                  "-c:v", "libx264", "-crf", "18", "-color_range", "pc", "-colorspace", "bt470bg", "-video_track_timescale", "90000"]
    # A picture-only change often preserves the original mix byte for byte.
    # Reuse its mastered AAC only if both the input track and the previous
    # master can be verified. A missing receipt always runs both loudness passes.
    prior = record(receipt(part)) if not force else {}
    track = audio_key(src)
    sound = digest(version(), track) if track else None
    tmp = part.with_name(f".{part.stem}.{os.getpid()}.mp4")
    try:
        reused = False
        if sound and prior.get("sound") == sound and prior.get("output") == stamp(part) and part.is_file():
            previous = audio_key(part)
            if previous:
                try:
                    ffmpeg("-i", src, "-i", part, "-map", "0:v:0", "-map", "1:a:0", *pixels, "-c:a", "copy", tmp)
                    reused = audio_key(tmp) == previous and stamp(part) == prior["output"]
                except subprocess.CalledProcessError:
                    pass
        if not reused:
            if on_copy and pixels == ["-c:v", "copy"]:
                on_copy(src)
            normalize(src, pixels, tmp)
        if raw != stamp(src):
            raise RuntimeError(f"{src} changed during mastering. Rebuild it.")
        tmp.replace(part)
        probe(part)
        save(receipt(part), dict(key=key, output=stamp(part), sound=sound))
        if reused:
            print(f"{video}: reused verified mastered audio", flush=True)
        return True
    finally:
        tmp.unlink(missing_ok=True)


def normalize(src, pixels, tmp):
    norm = "loudnorm=I=-16:TP=-1.5:LRA=11"
    log = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-nostats", "-i", src, "-vn",
                          "-af", norm + ":print_format=json", "-f", "null", "-"], capture_output=True, text=True)
    report = re.search(r'\{\s*"input_i"[^{}]*\}', log.stderr)
    if log.returncode or not report:
        raise RuntimeError(f"{src}: cannot measure the audio track\n{log.stderr[-500:]}")
    data = json.loads(report[0])
    fields = ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset")
    measured = "measured_I=%s:measured_TP=%s:measured_LRA=%s:measured_thresh=%s:offset=%s" % tuple(data[k] for k in fields)
    ffmpeg("-i", src, *pixels, "-af", f"{norm}:{measured}:linear=true", "-ar", "48000", "-c:a", "aac", "-b:a", "192k", tmp)


def payloads(av, files):
    """A concat may insert SPS/PPS and retime AAC priming. Compare the picture slices and audio, in order."""
    picture = hashlib.sha256()
    sound = hashlib.sha256()
    for path in files:
        with av.open(str(path)) as movie:
            video, audio = movie.streams.video[0], movie.streams.audio[0]
            extra = video.codec_context.extradata
            if not extra or len(extra) < 5 or extra[0] != 1:
                raise RuntimeError(f"{path}: invalid AVC configuration")
            prefix = (extra[4] & 3) + 1
            for packet in movie.demux(video, audio):
                if not packet.size:
                    continue
                buf = memoryview(packet)
                if packet.stream == audio:
                    sound.update(len(buf).to_bytes(4, "big"))
                    sound.update(buf)
                    continue
                i = 0
                slices = 0
                while i + prefix < len(buf):
                    size = int.from_bytes(buf[i:i + prefix], "big")
                    i += prefix
                    if not size or i + size > len(buf):
                        break
                    if 1 <= (buf[i] & 31) <= 5:
                        picture.update(size.to_bytes(4, "big"))
                        picture.update(buf[i:i + size])
                        slices += 1
                    i += size
                if i != len(buf) or not slices:
                    raise RuntimeError(f"{path}: incomplete AVC picture packet")
                picture.update(b"\0\0\0\0")
    return picture.digest(), sound.digest()


def check_join(path, titles, expected_ms, parts, tracks):
    """Check the temporary container before it can replace a previously verified cut."""
    try:
        import av
    except ImportError:
        av = None
    detailed = bool(av and tracks[0]["format"][0] == "h264" and tracks[0]["audio"][0] == "aac")
    # The inputs must have the same frame rate. AAC padding at chapter
    # boundaries can change ffprobe's estimated r_frame_rate for the concat.
    # Check the actual frame counts, boundaries and time base on the output.
    joined, chapters = inspect_movie(path, count=not detailed)
    expected = [sum(track["counts"][i] for track in tracks) for i in (0, 1)]
    if (len(chapters) != len(titles) or joined["size"] != tracks[0]["size"]
            or joined["format"] != tracks[0]["format"] or joined["audio"] != tracks[0]["audio"]
            or not all(expected) or joined["counts"] != expected or abs(joined["ms"] - expected_ms) > 100 + len(titles)):
        raise RuntimeError(f"{path}: incomplete join or changed tracks. Previous cut retained.")
    start = 0
    for title, chapter, track in zip(titles, chapters, tracks):
        end = start + track["ms"]
        if (chapter.get("tags", {}).get("title", "") != title
                or abs(float(chapter["start_time"]) * 1000 - start) > 1
                or abs(float(chapter["end_time"]) * 1000 - end) > 1):
            raise RuntimeError(f"{path}: incorrect chapter timing or title. Previous cut retained.")
        start = end
    if detailed and payloads(av, parts) != payloads(av, [path]):
        raise RuntimeError(f"{path}: changed picture or sound packets. Previous cut retained.")


def join(series, dst, parts, force):
    tracks = [probe(p) for p in parts]
    if any(t["size"] != tracks[0]["size"] for t in tracks):
        raise RuntimeError(f"{dst}: cannot join parts with different dimensions")
    if any(t["format"] != tracks[0]["format"] or t["fps"] != tracks[0]["fps"] for t in tracks):
        raise RuntimeError(f"{dst}: mismatched picture format, range or time base. Remaster the affected parts before joining.")
    if any(not t["audio"] or t["audio"] != tracks[0]["audio"] or not all(t["counts"]) for t in tracks):
        raise RuntimeError(f"{dst}: missing or mismatched sound tracks. Remaster the affected parts before joining.")

    def inputs():
        return [(p.as_posix(), stamp(p), read(Path("src/videos") / series / p.stem / "script.json")["title"]) for p in parts]
    before = inputs()
    key = digest(version(), before)
    if not force and ready(dst, key):
        return False
    chapters, entries, start = [";FFMETADATA1"], [], 0
    for part, track, (_, _, title) in zip(parts, tracks, before):
        end = start + track["ms"]
        filename = str(part.resolve()).replace("'", "'\\''")
        entries.append(f"file '{filename}'")
        escaped = re.sub(r"([\\=;#])", r"\\\1", " ".join(title.splitlines()))
        chapters.extend(["[CHAPTER]", "TIMEBASE=1/1000", f"START={start}", f"END={end}", "title=" + escaped])
        start = end
    with TemporaryDirectory(dir=dst.parent, prefix=".joining-") as tmp:
        listing, meta, output = (Path(tmp) / name for name in ("list", "chapters", "video.mp4"))
        listing.write_text("\n".join(entries) + "\n")
        meta.write_text("\n".join(chapters) + "\n")
        ffmpeg("-f", "concat", "-safe", "0", "-i", listing, "-i", meta, "-map", "0", "-map_metadata", "1", "-c", "copy", output)
        check_join(output, [" ".join(title.splitlines()) for _, _, title in before], start, parts, tracks)
        if before != inputs():
            raise RuntimeError(f"{series}: parts or titles changed while joining. Run again.")
        output.replace(dst)
    names = [p.stem for p in parts]
    identity = stamp(dst)
    save(receipt(dst), dict(key=key, output=identity, parts=names, membership=digest(key, identity, names)))
    print(f"{dst}: {len(parts)} parts, {start // 60000} min {start // 1000 % 60} s")
    return True


def members(series):
    if not re.fullmatch(r"[\w-]+", series):
        raise ValueError(f"Invalid series {series!r}")
    return sorted(f"{series}/{p.parent.name}" for p in (Path("src/videos") / series).glob("*/script.json")
                  if not p.parent.name.endswith("-draft"))


def assemble(series, force, verified):
    """Join only complete groups. Never replace the last good cut with a subset of its chapters."""
    videos = members(series)
    numbered = [v for v in videos if v.split("/")[1][0].isdigit()]
    selected = numbered or videos
    if not selected:
        return 0
    dst = Path("videos") / series
    ready = {}

    def checked(vid):
        if vid not in ready:
            ready[vid] = part_path(vid).is_file() and not pending(vid).exists() and verified(vid)
        return ready[vid]

    def write(output, group):
        if output.is_file() and not force:
            previous = record(receipt(output))
            prior = previous.get("parts")
            identity = stamp(output)
            if (not isinstance(prior, list) or not prior or not all(isinstance(p, str) and p for p in prior)
                    or previous.get("output") != identity
                    or previous.get("membership") != digest(previous.get("key"), identity, prior)):
                reason = "The existing cut's chapter list could not be verified."
            else:
                removed = [name for name in prior if f"{series}/{name}" not in group]
                reason = f"Previously included {', '.join(removed)}." if removed else None
            if reason:
                print(f"Join skipped for {output.name}. {reason} Check the chapter list, then run "
                      f"scripts/stitch.sh {series} --force to intentionally replace the cut.")
                return 0
        missing = [v for v in group if not checked(v)]
        if missing:
            print(f"Join skipped for {output.name}. Rebuild {len(missing)} missing or unchecked part(s): "
                  + ", ".join(missing[:4]) + (" ..." if len(missing) > 4 else ""))
            return 0
        return join(series, output, [part_path(v) for v in group], force)

    joins = 0
    for overview in selected:
        prefix = re.match(r"^(\d\d)-", overview.split("/")[1])
        if prefix:
            dives = [v for v in selected if re.match(prefix[1] + r"[a-z]-", v.split("/")[1])]
            if dives:
                joins += write(dst / ("section-" + part_path(overview).name), [overview, *dives])

    # A series may also contain vertical Shorts. Exclude a different size only when
    # we can prove it. A stale differently sized file cannot exclude a chapter.
    def size(vid):
        return probe(part_path(vid))["size"] if checked(vid) else None

    shape = size(selected[0])
    same = [v for v in selected if not shape or size(v) in (shape, None)]
    if len(same) != len(selected):
        print(f"{series}: excluding {len(selected) - len(same)} differently sized part(s) from the full video")
    return joins + write(dst / (series + "-full.mp4"), same)


def finish_series(series, force=False, explicit=True):
    """Standalone joins use the same receipts as incremental builds.

    This command may master a verified render after an interruption. It never starts
    narration, trusts an unknown raw file, or silently substitutes an unchecked part.
    """
    from build import Build
    from inputs import public_key

    opts = argparse.Namespace(force=False, verbose=False, voice_only=False)
    jobs = [Build(v, opts) for v in members(series) if Path(f"out/{v}.mp4").is_file()]
    if not jobs:
        if explicit:
            raise RuntimeError(f"No rendered videos in out/{series}")
        return
    public = public_key()
    stale = []
    for job in jobs:
        needed = job.status(public)
        if "render" in needed:
            stale.append(job.video)
            continue
        if needed:
            job.prepare(voiced=True, finish_only=True)
            job.finish()
    if stale:
        msg = (f"{series}: {len(stale)} raw render(s) have missing or stale inputs. "
               f"Run scripts/build.sh --offline {series} to check and rebuild. Joins left unchanged.")
        if explicit:
            raise RuntimeError(msg)
        print(msg, file=sys.stderr)
        return
    public = public_key()
    return assemble(series, force, lambda v: not Build(v, opts).status(public))


if __name__ == "__main__":
    os.chdir(ROOT)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("series", nargs="*")
    parser.add_argument("--force", action="store_true", help="rewrite complete joins, including intentional chapter removals")
    args = parser.parse_args()
    try:
        for series in args.series or sorted({p.parent.name for p in Path("out").glob("*/*.mp4") if not p.name.endswith("-draft.mp4")}):
            with locked("series:" + series):
                finish_series(series, args.force, bool(args.series))
    except (ValueError, RuntimeError, subprocess.CalledProcessError) as e:
        sys.exit(str(e))
