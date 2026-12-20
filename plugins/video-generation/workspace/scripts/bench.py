#!/usr/bin/env python3
"""Measure input to scene authors and optional local production runs.

.venv/bin/python scripts/bench.py --tokens --check --kit
.venv/bin/python scripts/bench.py cutout-lab --tokens --cue-lines
.venv/bin/python scripts/bench.py --coverage
.venv/bin/python scripts/bench.py series/id [series/id ...] --preview --sample 2:5 --rounds 3
.venv/bin/python scripts/bench.py series/id --sheets --picks @0 @1.6 @3.2 @4.9 --rounds 3
.venv/bin/python scripts/bench.py series/id --motion --picks @2 --rounds 3
.venv/bin/python scripts/bench.py series/id --build --rounds 3

Default: all scripts, middle scene, character counts. --tokens uses the optional
tiktoken o200k_base vocabulary (may download that vocabulary on first use).
A brief is only the script/timing input to one scene, not a provider bill.
--build explicitly writes normal part, timing and caption outputs. Use a scratch
copy for cold/edit experiments. No cloud voice calls or whole-series joins.
"""
import argparse
import contextlib
from datetime import datetime, timezone
import io
import json
import os
from pathlib import Path
import platform
import re
import statistics
import struct
import subprocess
import sys
from time import perf_counter

import brief
import check
import edits
from inputs import ROOT, locked, read, render_env, safe_video, save, stamp, typecheck


def capture(fn, *args, **kwargs):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        result = fn(*args, **kwargs)
    return buf.getvalue(), result


def profile(video, count, validate=False, cue_lines=False, kits=None):
    folder = Path("src/videos") / video
    data = (folder / "script.json").read_text()
    script = json.loads(data)
    scenes = script["scenes"]
    kind = ("podcast" if "/podcast-" in video else "derived" if script.get("from")
            else script.get("format") or script.get("type", "math"))
    timing = folder / "timing.json"
    chosen = scenes[len(scenes) // 2]["id"]
    index = brief.sources(folder.resolve(), script)
    short = capture(brief.brief, video, [chosen], index=index)[0]
    words = capture(brief.brief, video, [chosen], True, index=index)[0]
    lines = scenes[len(scenes) // 2]["lines"]
    i = len(lines) // 2
    focus = capture(brief.brief, video, [chosen], span=f"{i}-{i}", index=index)[0] if lines else short
    ref = index[0].get(chosen)
    excerpt = "\n".join(brief.excerpt(folder.resolve(), ref)[2]).rstrip() if ref else ""
    located = bool(excerpt)
    packet = capture(brief.brief, video, [chosen], source=True, index=index)[0] if located else None
    row = dict(video=video, kind=kind, scene=chosen, scenes=len(scenes),
               full=count(data) + (count(timing.read_text()) if timing.is_file() else 0),
               brief=count(short), words=count(words), focus=count(focus), stale="=?" in short or "+?s" in short,
               location=located, module=count(ref[0].read_text()) if located else None,
               excerpt=count(excerpt) if located else None, with_source=count(packet) if located else None)
    if kits is not None:
        files = tuple(brief.kit_files(index[1], script))
        if files not in kits:
            output = capture(brief.symbols, index[1], ["kit"], [], script)[0]
            available = bool(files) and "Signatures unavailable" not in output and "No local kit exports" not in output
            full = sum(count(Path(file).read_text()) for file in files)
            kits[files] = dict(files=len(files), full=full, signatures=count(output) if available else full,
                               unavailable=int(not available))
        row["kit"] = kits[files]
    if cue_lines:
        # Use the same line selector on both sides. Charge both responses
        # on a miss, but don't repeat a complete short declaration.
        totals = dict(lines=0, hits=0, inline=0, misses=0, whole_scene=0,
                      line_source=0, focused=0, follow_up=0, indexed=0, expansion=0)
        for scene in scenes:
            sid = scene["id"]
            n = len(scene["lines"])
            if not n:
                continue
            whole = count(capture(brief.brief, video, [sid], source=True, index=index)[0])
            totals["whole_scene"] += whole * n
            totals["lines"] += n
            for line in range(n):
                pick = [f"{sid}#{line}"]
                source = count(capture(brief.brief, video, pick, source=True, index=index)[0])
                result, status = capture(brief.brief, video, pick, cues=True, index=index)
                shorter, _ = capture(brief.brief, video, pick, cue_index=True, index=index)
                totals["indexed"] += count(shorter)
                if shorter != result:
                    # Additional cost if every indexed result is subsequently expanded.
                    totals["expansion"] += count(result)
                totals["line_source"] += source
                totals["hits"] += status == "references"
                totals["inline"] += status == "inline"
                totals["misses"] += status == "missing"
                totals["focused"] += count(result)
                if status == "missing":
                    totals["follow_up"] += source
                    totals["focused"] += source
                    totals["indexed"] += source
        row["cue_lines"] = totals
    if validate:
        log, problems = capture(check.check, video)
        row["check"] = problems
        if problems:
            row["findings"] = log.strip().splitlines()
    return row


def run(folder, op, args, env=None):
    start = perf_counter()
    path = folder / f"{op}.log"
    folder.mkdir(exist_ok=True, parents=True)
    with path.open("wb") as log:
        p = subprocess.run(args, stdout=log, stderr=subprocess.STDOUT, env=env)
    return dict(code=p.returncode, seconds=round(perf_counter() - start, 4), log=str(path), bytes=path.stat().st_size)


def media(result, path):
    result["media"] = str(path)
    result["file_bytes"] = path.stat().st_size
    fields = "stream=codec_type,codec_name,nb_frames,duration,width,height,r_frame_rate"
    result["streams"] = json.loads(subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", fields, "-of", "json", path]))["streams"]


def pixels(path):
    """Measure actual PNG dimensions, independently of compression or model billing."""
    with path.open("rb") as f:
        header = f.read(24)
    if len(header) != 24 or header[:16] != b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR":
        raise ValueError(f"Not a sheet PNG: {path}")
    w, h = struct.unpack(">II", header[16:])
    if not (w and h):
        raise ValueError(f"Invalid sheet size: {path}")
    return w * h


def preview_result(dest, video, picks, fresh, sheets, motion=False, since=None):
    op = "motion" if motion else "sheets" if sheets else "preview"
    cmd = ["scripts/scenes.sh", video, "index.tsx", *picks, "--strict"]
    if sheets:
        cmd += ["--compact", "--since", since] if since else ["--compact", "--changed"]
    else:
        cmd += ["--motion"] if motion else ["--check-only"]
    if fresh:
        cmd.append("--fresh")
    result = run(dest, op, cmd)
    report = Path(result["log"]).read_text(errors="replace")
    match = re.search(r"^(\d+) layout problem\(s\), (?:(\d+) dead stretch\(es\)|dead stretches are only checked)", report, re.M)
    if match:
        result.update(layout=int(match[1]), dead=int(match[2]) if match[2] else None)
    if sheets:
        paths = [Path(line) for line in report.splitlines()
                 if line.startswith("out/stills/") and line.endswith(("-small.png", "-changes.png"))]
        originals = [p.with_name(re.sub(r"-(?:[0-9a-f]{20}-small-)?(?:small|changes)\.png$", ".png", p.name)) for p in paths]
        if since:
            result.update(baseline=since, baseline_miss="Showing every sheet." in report)
        result.update(listed=len(paths), overview_bytes=sum(p.stat().st_size for p in paths),
                      original_bytes=sum(p.stat().st_size for p in originals),
                      listed_pixels=sum(map(pixels, paths)), original_pixels=sum(map(pixels, originals)))
    if motion:
        paths = [Path(line) for line in report.splitlines() if line.endswith(".mp4") and
                 (line.startswith(f"out/previews/{video}/") or line == f"out/{video}-draft.mp4")]
        if len(paths) == 1:
            media(result, paths[0])
        elif not result["code"]:
            raise RuntimeError(f"{video}: no motion draft was written")
    return dict(op=op, fresh=fresh, reused="Checked earlier, same inputs and " in report, **result)


def measure(video, folder, args):
    runs = []
    for i in range(args.rounds):
        dest = folder / video / str(i + 1)
        if args.preview or args.sheets or args.motion:
            fresh = args.fresh or (not i and not args.resume)
            result = preview_result(dest, video, args.picks, fresh, args.sheets, args.motion, getattr(args, "since", None))
            runs.append(dict(round=i + 1, **result))
        if args.sample:
            start = perf_counter()
            files = typecheck([video])
            types = round(perf_counter() - start, 4)
            result = run(dest, "sample", ["node", "scripts/render.mjs", video, "--sample", "--range", args.sample],
                         render_env(video, files))
            if result["code"] == 0:
                paths = [Path(s) for s in Path(result["log"]).read_text().splitlines()
                         if s.startswith(f"out/previews/{video}/sample-") and s.endswith(".mp4")]
                if len(paths) != 1 or not paths[0].is_file():
                    raise RuntimeError(f"{video}: no sample was written")
                media(result, paths[0])
            runs.append(dict(op="sample", round=i + 1, types=types, **result))
        if args.build:
            cmd = ["scripts/build.sh", "--offline", "--parts-only", video]
            if args.fresh:
                cmd.append("--force")
            stage_log = Path("out/build/logs") / video / "times.json"
            before = stamp(stage_log)
            result = run(dest, "build", cmd)
            if result["code"] == 0 or stamp(stage_log) != before:
                result["stages"] = read(stage_log)
            runs.append(dict(op="build", round=i + 1, **result))
    return runs


def coverage(video):
    """Eligibility is a static upper bound. A real edit must still pass media and packet checks."""
    start = perf_counter()
    files = typecheck([video])
    data = edits.manifest(video, files)
    return dict(local_scenes=sorted(data["scenes"]) if data else [], dependencies=len(files),
                analysis_seconds=round(perf_counter() - start, 4))


def summary(rows):
    totals = dict(videos=len(rows), **{k: sum(r[k] for r in rows) for k in ("full", "brief", "words", "focus", "scenes")},
                  stale=sum(r["stale"] for r in rows), missing_location=sum(not r["location"] for r in rows),
                  flagged=sum(bool(r.get("check")) for r in rows))
    checked = [r["local_scenes"] for r in rows if "local_scenes" in r]
    located = [r for r in rows if r.get("excerpt") is not None]
    totals.update(located=len(located), module=sum(r["module"] for r in located),
                  excerpt=sum(r["excerpt"] for r in located),
                  full_with_module=sum(r["full"] + r["module"] for r in located),
                  with_source=sum(r["with_source"] for r in located))
    cues = [r["cue_lines"] for r in rows if "cue_lines" in r]
    if cues:
        totals["cue_lines"] = {k: sum(row[k] for row in cues) for k in cues[0]}
    kits = [r["kit"] for r in rows if "kit" in r]
    if kits:
        totals["kit"] = {k: sum(row[k] for row in kits) for k in kits[0]}
    if checked:
        totals.update(analyzed=len(checked), local_scenes=sum(map(len, checked)), local_videos=sum(map(bool, checked)))
    return totals


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("videos", nargs="*", help="series or series/id (default all, read-only profile)")
    parser.add_argument("--tokens", action="store_true", help="count o200k_base text tokens instead of characters")
    parser.add_argument("--kit", action="store_true", help="compare active kit sources with --api kit signatures once per video")
    parser.add_argument("--cue-lines", action="store_true", help="count --cues vs --source for each individual narration line")
    parser.add_argument("--check", action="store_true", help="include script and source checks, return nonzero on findings")
    parser.add_argument("--coverage", action="store_true", help="type-check each video and report eligibility for local picture edits")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--preview", action="store_true", help="time fresh then cached layout checks without pictures")
    mode.add_argument("--sheets", action="store_true", help="time compact sheets, retaining strict checks and counting changed paths")
    mode.add_argument("--motion", action="store_true", help="time half-size motion drafts with sound and draft QC")
    parser.add_argument("--since", metavar="ID", help="compare --sheets to a fixed compact reference made using scenes.sh --baseline")
    parser.add_argument("--picks", nargs="+", default=[], help="select moments or lines for --preview, --sheets or --motion")
    parser.add_argument("--sample", help="time a full-quality isolated sample in seconds, e.g. 2:5")
    parser.add_argument("--build", action="store_true", help="run offline builds and update finished parts")
    cache = parser.add_mutually_exclusive_group()
    cache.add_argument("--fresh", action="store_true", help="bypass preview or build receipts each round, keep local speech takes")
    cache.add_argument("--resume", action="store_true", help="compare to existing preview receipts even on round one")
    parser.add_argument("--rounds", type=int, default=1)
    args = parser.parse_intermixed_args()
    os.chdir(ROOT)
    if args.rounds < 1:
        parser.error("rounds must be positive")
    if args.sample is not None and not re.fullmatch(r"\d+(?:\.\d+)?:\d+(?:\.\d+)?", args.sample):
        parser.error("sample is START:END in seconds")
    if args.motion and len(args.picks) > 1:
        parser.error("select one scene, line range or timestamp for --motion")
    if args.since is not None and (not args.sheets or len(args.videos) != 1 or "/" not in args.videos[0]
                                   or not re.fullmatch(r"[0-9a-f]{20}", args.since)):
        parser.error("--since needs one series/id, --sheets and a 20-character baseline ID")
    if args.picks and not (args.preview or args.sheets or args.motion):
        parser.error("--picks needs --preview, --sheets or --motion")
    if args.resume and not (args.preview or args.sheets or args.motion):
        parser.error("--resume needs --preview, --sheets or --motion")
    live = bool(args.sample or args.build or args.preview or args.sheets or args.motion)
    if live and not args.videos:
        parser.error("name at least one video or series for a production benchmark")
    if (args.rounds != 1 or args.fresh) and not live:
        parser.error("--rounds and --fresh need a production benchmark")
    videos = list(dict.fromkeys(check.expand(args.videos))) if args.videos else [
        str(p.parent.relative_to("src/videos")) for p in sorted(Path("src/videos").glob("*/*/script.json"))]
    if not videos:
        parser.error("no scripts found")
    count = len
    if args.tokens:
        try:
            import tiktoken
        except ImportError:
            parser.error("tiktoken unavailable. Run without --tokens for character counts.")
        encoding = tiktoken.get_encoding("o200k_base")
        count = lambda s: len(encoding.encode_ordinary(s))
    now = datetime.now(timezone.utc)
    folder = Path("out/bench") / f"{now:%Y%m%dT%H%M%S}-{os.getpid()}"
    rows, errors = [], {}
    kits = {} if args.kit else None
    unit = "o200k_base text tokens" if args.tokens else "characters"
    for video in videos:
        try:
            safe_video(video)
            row = profile(video, count, args.check, args.cue_lines, kits)
            rows.append(row)
            if args.coverage:
                row.update(coverage(video))
            if live:
                with locked("bench:" + video):
                    row["runs"] = measure(video, folder, args)
                for op in sorted({run["op"] for run in row["runs"]}):
                    group = [r for r in row["runs"] if r["op"] == op]
                    ok = [r["seconds"] for r in group if r["code"] == 0]
                    med = f"{statistics.median(ok):.2f}s median" if ok else "no successful run"
                    detail = ""
                    if op == "sheets":
                        detail = f', {sum(r["listed_pixels"] for r in group):,} pixels listed across all rounds'
                    print(f"{video} {op} {len(ok)}/{len(group)} OK, {med}{detail}", flush=True)
                save(folder / video / "result.json", row)
        except (OSError, ValueError, RuntimeError, IndexError, KeyError, SystemExit, subprocess.CalledProcessError) as e:
            errors[video] = str(e)
            print(f"{video}: {e}", file=sys.stderr)
    groups = {kind: summary([r for r in rows if r["kind"] == kind]) for kind in sorted({r["kind"] for r in rows})}
    total = summary(rows)
    dest = folder / "results.json"
    save(dest, dict(start=now.isoformat(), platform=platform.platform(), options=vars(args), units=unit,
                    total=total, by_kind=groups, videos=rows, errors=errors))
    print(f'{len(rows)} videos, {len(groups)} groups. Middle scene input in {unit}.\n'
          f'Full script + timing {total["full"]:,}   Brief {total["brief"]:,}   With word cues {total["words"]:,}'
          f'   One line {total["focus"]:,}')
    print(f'Located {total["located"]}/{len(rows)} source excerpts. '
          f'Defining modules {total["module"]:,}   Scene declarations {total["excerpt"]:,}')
    print(f'Script + timing + defining module {total["full_with_module"]:,}   Brief with --source {total["with_source"]:,}')
    if "kit" in total:
        kit = total["kit"]
        print(f'Kit source per video {kit["full"]:,}   --api kit {kit["signatures"]:,}   Full reads on {kit["unavailable"]} misses')
    if "cue_lines" in total:
        cues = total["cue_lines"]
        print(f'Line references {cues["hits"]}/{cues["lines"]}, {cues["inline"]} complete short scenes,'
              f' {cues["misses"]} misses. Same line with --source {cues["line_source"]:,}'
              f'   With --cues {cues["focused"]:,} (includes {cues["follow_up"]:,} for --source after misses)')
        print(f'With --cue-index {cues["indexed"]:,} including the same fallback.'
              f' Expanding all shortened results with --cues costs another {cues["expansion"]:,}.')
    if args.check:
        print(f'{total["flagged"]} scripts with findings')
    if args.coverage:
        print(f'Analyzed {total.get("analyzed", 0)}/{len(videos)} videos. Potential local picture edits in '
              f'{total.get("local_scenes", 0)}/{total["scenes"]} scenes across {total.get("local_videos", 0)} videos.')
    print(dest)
    return int(bool(errors or total["flagged"] or any(run["code"] for row in rows for run in row.get("runs", []))))


if __name__ == "__main__":
    sys.exit(main())
