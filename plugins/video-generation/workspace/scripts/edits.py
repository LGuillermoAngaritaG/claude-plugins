"""Prove the scope of a visual change before reusing encoded pictures or narrowing a preview."""
import json
import re
from pathlib import Path
import subprocess

from inputs import public_key, render_key, source_key, stamp, read
import splice


def request(video, files):
    """Follow a derived Short only when its wrapper is exactly the one short.py would emit."""
    data = {"video": video, "files": files}
    d = Path("src/videos") / video
    script = read(d / "script.json", {})
    parent = script.get("from")
    if not parent:
        return data
    series, child = video.split("/")
    if (not isinstance(parent, str) or not re.fullmatch(re.escape(series) + r"/[\w-]+", parent)
            or parent == video or not (d / "index.tsx").is_file()):
        return None
    source = Path("src/videos") / parent / "index.tsx"
    if str(source) not in files or not source.is_file():
        return None
    name = re.search(r"export const (\w+): VideoDef", source.read_text())
    ids = [scene["id"] for scene in script["scenes"]]
    if not name or len(set(ids)) != len(ids) or any(not re.fullmatch(r"[\w-]+", sid) for sid in ids):
        return None
    from short import entry
    if entry(parent, name[1], child, ids) != (d / "index.tsx").read_text():
        return None
    return {**data, "parent": dict(video=parent, name=name[1])}


def manifest(video, files):
    """Optional. If a parser, map or dependency is unavailable the full path stays authoritative."""
    if not Path("scripts/edits.mjs").is_file() or not files:
        return None
    data = request(video, files)
    if not data:
        return None
    result = subprocess.run(["node", "scripts/edits.mjs"], input=json.dumps(data),
                            capture_output=True, text=True)
    if result.returncode:
        return None
    try:
        info = json.loads(result.stdout)
    except ValueError:
        return None
    if not info:
        return None
    neutral = source_key(files, neutral=info["neutral"])
    base = render_key(video, files, neutral, public_key())
    result = dict(base=base, scenes=info["scenes"], total=info["total"], parent=data.get("parent"))
    if info.get("narration"):
        from retime import narration_inputs
        result["narration"] = narration_inputs(video, files, info["narration"])
    return result


def changed(previous, current):
    """Only the contents of allowable literal nodes may have changed."""
    if not isinstance(previous, dict) or not current or previous.get("base") != current["base"]:
        return []
    was, now = previous.get("scenes"), current["scenes"]
    if not isinstance(was, dict) or was.keys() != now.keys() or previous.get("total") != current["total"]:
        return []
    result = []
    for name, data in now.items():
        row = was[name]
        if not isinstance(row, dict) or any(data[k] != row.get(k) for k in ("start", "end")):
            return []
        if data["hash"] != row.get("hash"):
            result.append(name)
    return result


def continuous(data):
    """One scene with observable cutout objects, never a chapter or a derived Short."""
    rows = data.get("scenes") if isinstance(data, dict) else None
    if isinstance(rows, dict) and len(rows) == 1:
        row = next(iter(rows.values()))
        if isinstance(row, dict) and isinstance(row.get("targets"), list) and row["targets"]:
            return row


def traced_intervals(old, now, trace, total, signature, offset=0):
    """A trace belongs to exactly one scene clock and one ordered list of sites."""
    if (not isinstance(old, list) or not old or not isinstance(now, list) or len(old) != len(now)
            or not signature or not isinstance(trace, dict) or trace.get("signature") != signature
            or trace.get("frames") != total or not isinstance(trace.get("spans"), list)
            or len(trace["spans"]) != len(now)):
        return []
    spans = []
    for before, after, span in zip(old, now, trace["spans"]):
        if before == after:
            continue
        if (not isinstance(span, list) or len(span) != 2 or any(type(x) is not int for x in span)
                or not 0 <= span[0] < span[1] <= total):
            return []
        spans.append((offset + max(0, span[0] - 1), offset + min(total, span[1] + 1)))
    return sorted(spans)


def label_evidence(previous, current):
    """Retain observed guards when only their independent text can have changed."""
    windows = previous.get("windows")
    if not isinstance(windows, dict):
        return {}
    keep = {}
    for name, row in current["scenes"].items():
        old = previous["scenes"][name]
        before, after = old.get("labels"), row.get("labels")
        if (name in windows and isinstance(before, dict) and isinstance(after, dict)
                and before.get("code") and before.get("code") == after.get("code")
                and old["start"] == row["start"] and old["end"] == row["end"]):
            keep[name] = windows[name]
    return keep


def intervals(previous, current, names):
    """An uncertain overlay requires the whole scene. A continuous cutout requires a trace."""
    now = continuous(current)
    if now:
        old = continuous(previous)
        if not old:
            return []
        return traced_intervals(old["targets"], now["targets"], previous.get("trace"),
                                current["total"], old["hash"])
    kept = label_evidence(previous, current)
    out = []
    for name in names:
        row = current["scenes"][name]
        start, end = row["start"], row["end"]
        spans = []
        if name in kept:
            labels = row["labels"]
            before = previous["scenes"][name]["labels"]
            spans = traced_intervals(before.get("targets"), labels.get("targets"), kept[name],
                                     end - start, labels["code"], start)
        out.extend(spans or [(start, end)])
    return sorted(out)


def capture_ranges(video, current, spans):
    """Render adjacent story shots to stabilize x264 rate control. Keep only the edited groups."""
    if read(Path("src/videos") / video / "script.json", {}).get("type") != "story":
        return spans
    cuts = sorted({0, current["total"]} | {s["start"] for s in current["scenes"].values()})
    return [(max((c for c in cuts if c < a), default=0),
             min((c for c in cuts if c > b), default=current["total"])) for a, b in spans]


def replacement(video, raw, expected, previous, current, render, stats=None):
    """Return the rendered frame count and log, or None for the ordinary full render.

    Probe the raw file before rendering. A long interval, uncertain GOP, new codec or
    missing PyAV is a normal miss. Never suppress an actual scene/render failure.
    """
    names = changed(previous, current)
    def full(reason):
        print(f"{video}: full render ({reason}).", flush=True)
        return None

    if not expected or stamp(raw) != expected:
        return full("original picture has changed")
    if not names:
        if current and current.get("narration") and isinstance(previous, dict) and previous.get("narration"):
            import retime
            change = retime.narration_change(previous, current)
            if change:
                try:
                    return retime.replace(video, raw, expected, previous, current, change, render, stats)
                except (ValueError, OSError, IndexError, TypeError, AttributeError, EOFError,
                        ImportError, KeyError, ArithmeticError, subprocess.SubprocessError) as e:
                    return full(f"could not verify narration edit: {e}")
        # The generated wrapper was verified, the global key includes both
        # clocks and all shared code, and each of this Short's scene hashes
        # matches. Only private literals outside its selection could differ.
        if (current and current.get("parent") and isinstance(previous, dict)
                and {k: v for k, v in previous.items() if k != "windows"} == current):
            if previous.get("windows"):
                current["windows"] = previous["windows"]
            print(f"{video}: only unused parent scenes changed. Reused the complete Short.", flush=True)
            return "", 0
        return full("change extends beyond private scene text or geometry")
    ranges = intervals(previous, current, names)
    if not ranges:
        return full("no complete frame trace for the changed objects")
    total = current["total"]
    try:
        spans = splice.windows(raw, ranges, total)
    except (ImportError, ValueError, OSError, IndexError, TypeError, AttributeError, EOFError) as e:
        return full(f"unverified keyframes: {e}")
    capture = capture_ranges(video, current, spans)
    count = sum(end - first for first, end in capture)
    if count > total * .75 or any(end - first < 4 for first, end in spans):
        return full(f"keyframe windows cover {count}/{total} frames")
    paths = [(a, b, Path(f"out/previews/{video}/replace-{lo}-{hi}.mp4"))
             for (a, b), (lo, hi) in zip(spans, capture)]
    output = raw.with_suffix(".joining.mp4")
    try:
        try:
            log = render("--patch-frames", ",".join(f"{a}:{b}" for a, b in capture))
        except splice.Incompatible as e:
            return full(str(e))
        try:
            splice.splice_many(raw, paths, output, rendered=capture)
        except (ValueError, OSError, IndexError, TypeError, AttributeError, StopIteration, EOFError) as e:
            return full(f"could not verify edited packets: {e}")
        if stamp(raw) != expected:
            raise RuntimeError(f"{video}: original render changed during a local edit. Build again.")
        output.replace(raw)
        kept = label_evidence(previous, current)
        if kept:
            current["windows"] = kept
        if continuous(current):
            # The guard, clock and helper code are all in the unchanged base.
            # Carry the original frame census through successive literal edits.
            current["trace"] = dict(previous["trace"], signature=continuous(current)["hash"])
        print(f"{video}: {', '.join(names)}. Rendered {count}/{total} frames, preserved the full audio track.", flush=True)
        if stats is not None and capture != spans:
            stats["frames_replaced"] = sum(b - a for a, b in spans)
            stats["replacement_ranges"] = spans
        generated = {str(p) for _, _, p in paths}
        return "\n".join(line for line in log.splitlines() if line not in generated), count
    finally:
        output.unlink(missing_ok=True)
        for _, _, patch in paths:
            patch.unlink(missing_ok=True)
