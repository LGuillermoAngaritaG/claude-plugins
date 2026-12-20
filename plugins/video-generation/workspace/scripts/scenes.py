"""Check one video and its imports, then take only the requested pictures.
scripts/scenes.sh series/id file.tsx [scene | scene#2-4 | scene:seconds | @seconds ...]
scripts/scenes.sh series/id --focus @23.5 --motion --strict
scripts/scenes.sh series/id --native intro:2 @27.5
scripts/scenes.sh series/id --baseline  # later, use --since ID with the same selection
scripts/scenes.sh series/id --review questions.txt  # timestamp question, one per line
Use --check-only to find mechanical issues before reading images. A full call checks the entire timeline.
Use --motion with one scene, line range or timestamp to play a half-size draft with sound. --strict runs draft QC.
Use --session with just the video and file to check successive edits. Enter selectors and flags one line at a time.
"""
import argparse
from collections import Counter
import contextlib
import io
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys

import brief
import check
import edits
from inputs import CACHE, ROOT, code, digest, locked, public_key, read, record, render_env, render_key, safe_video, save, source_key, stamp, tools, typecheck


def key(video, files):
    return digest(render_key(video, files, source_key(files), public_key()),
                  code("scripts/scenes.py", "scripts/layout.mjs", "scripts/stills.mjs", f"src/videos/{video}/facts.json"))


def checked(video, file, force):
    name = CACHE / "checked" / video / (file + ".json")
    old = record(name) if not force else {}
    files = old.get("files")
    if old.get("source") and old.get("source") == source_key(files):
        return files
    extra = [] if file == "index.tsx" else [f"src/videos/{video}/{file}"]
    files = typecheck([video], extra)
    save(name, dict(files=files, source=source_key(files)))
    return files


def concise(log, path, limit=12):
    """One example of each kind before repeats. Never omit a sheet, total or exit status."""
    issues = []
    for line in log.splitlines():
        if line.startswith("out/stills/") or " layout problem(s)," in line:
            continue
        rule = re.sub(r"\b\d+(?:\.\d+)?\b", "#", line.strip().split(":", 1)[0])
        issues.append((rule, line))
    if len(issues) <= limit:
        return log
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(log)
    counts = Counter(rule for rule, _ in issues)
    examples = {}
    for rule, line in issues:
        examples.setdefault(rule, line)
    lines = [s for s in log.splitlines() if s.startswith("out/stills/")]
    lines.extend(f"  {examples[k].strip()}  [{n} occurrence(s)]" for k, n in counts.most_common(limit))
    lines.append(f"{len(issues)} occurrences in {len(counts)} groups. All locations in {path}")
    lines.extend(s for s in log.splitlines() if " layout problem(s)," in s)
    return "\n".join(lines)


def overview(path):
    return path.removesuffix(".png") + "-small.png"


def sheet_paths(log):
    paths = set(re.findall(r"^(out/stills/.+?\.png)(?::|$)", log, re.M))
    return paths | {overview(p) for p in paths if not re.match(r"out/stills/[^/]+/[^/]+/native/", p)}


def available(prev, probe):
    sheets, log = prev.get("sheets"), prev.get("report")
    return (isinstance(sheets, dict) and bool(sheets) != probe
            and isinstance(log, str) and " layout problem(s)," in log
            and sheets.keys() == sheet_paths(log)
            and prev.get("verified") == digest(prev.get("key"), sheets, log, prev.get("hashes"))
            and all(value and stamp(path) == value for path, value in sheets.items()))


def compare_sheets(args, folder, rules, log, rows, hashes):
    """An author's explicit reference never advances during later previews."""
    paths = sheet_paths(log)
    if (not isinstance(rows, list) or not rows or any(not isinstance(r, dict)
            or not isinstance(r.get("frame"), int) or not isinstance(r.get("label"), str)
            or r.get("cols") not in (2, 4) or not isinstance(r.get("image"), str)
            or not re.fullmatch(r"[a-f0-9]{64}", r["image"]) for r in rows)
            or len(paths) != 2 * ((len(rows) + 7) // 8) or not isinstance(hashes, dict) or paths != hashes.keys()):
        print("Incomplete tile data. Showing every sheet.")
        return paths, None
    tiles = [{k: r[k] for k in ("frame", "label", "cols", "image")} for r in rows]
    scope = digest(args.video, rules, args.compact)
    current = dict(scope=scope, tiles=tiles, hashes=hashes)
    directory = folder / "baselines"
    if args.baseline:
        key = digest(current)[:20]
        save(directory / (key + ".json"), current)
        print(f"Sheet baseline {key}. Use --since {key} with the same selection and scale.")
        return paths, None

    saved = record(directory / (args.since + ".json"))
    prior = saved.get("tiles")
    old = saved.get("hashes")
    if (digest(saved)[:20] != args.since or saved.get("scope") != scope
            or not isinstance(old, dict) or old.keys() != paths
            or not isinstance(prior, list) or len(prior) != len(tiles)
            or any(not isinstance(a, dict) or not a.get("image") or any(a.get(k) != b[k] for k in ("frame", "label", "cols"))
                   for a, b in zip(prior, tiles))):
        print("Missing or incompatible baseline. Showing every sheet.")
        return paths, None
    changed = {path for path in paths if hashes[path] != old[path]}
    return changed, prior


def changed_tiles(path, before, after, *, compact=True, reference=None):
    """A smaller agent overview of an existing sheet. Never change the original or its validation."""
    if not before or len(before) != len(after) or len(after) > 8:
        return None
    cols = after[0].get("cols")
    if cols not in (2, 4):
        return None
    positions = []
    for i, (a, b) in enumerate(zip(before, after)):
        if (not a.get("image") or not b.get("image") or a.get("frame") != b.get("frame")
                or a.get("label") != b.get("label") or a.get("cols") != cols or b.get("cols") != cols):
            return None
        if a["image"] != b["image"]:
            positions.append(i)
    if not positions or len(positions) > len(after) // 2:
        return None

    def shape(n):
        return f"{min(cols, n)}x{(n + cols - 1) // cols}"

    suffix = f"-{reference}-{'small' if compact else 'full'}" if reference else ""
    target = Path(path.removesuffix(".png") + suffix + "-changes.png")
    tmp = target.with_suffix(f".{os.getpid()}.tmp.png")
    select = "+".join(f"eq(n,{n})" for n in positions)
    filters = f"untile={shape(len(after))},select='{select}',tile={shape(len(positions))}:nb_frames={len(positions)}"
    try:
        subprocess.run(["ffmpeg", "-nostdin", "-y", "-v", "error", "-threads", "1", "-i", overview(path) if compact else path,
                        "-vf", filters, "-frames:v", "1", "-threads", "1", str(tmp)], check=True, capture_output=True)
        if not tmp.is_file() or not tmp.stat().st_size:
            return None
        tmp.replace(target)
    except (OSError, subprocess.CalledProcessError):
        return None  # An older FFmpeg can still show the complete overview.
    finally:
        tmp.unlink(missing_ok=True)
    labels = ", ".join(after[i]["label"] for i in positions)
    print(f"Changed {len(positions)}/{len(after)} tiles ({labels}). Full sheet {path}")
    return str(target)


def show(log, args, changed, before=None, after=None):
    since = getattr(args, "since", None)
    diff = args.changed or bool(since)
    start = 0
    for line in log.splitlines():
        if line.startswith("out/stills/"):
            path = line.split(":", 1)[0]
            first, start = start, start + 8
            if args.check_only or diff and path not in changed and overview(path) not in changed:
                continue
            if args.compact:
                line = overview(path)
            if (since or args.changed and args.compact) and isinstance(before, list) and isinstance(after, list) and len(before) == len(after):
                line = changed_tiles(path, before[first:start], after[first:start], compact=args.compact, reference=since) or line
        print(line)
    if diff and not changed and not args.check_only:
        print("No changed sheets.")


def show_boxes(rows, verbose=False):
    """One measured example per scene and finding. Never prescribe a source-space offset."""
    def coords(values):
        return "[" + ",".join(f"{x:g}" for x in values) + "]"

    examples = {}
    for row in rows or ():
        for item in row.get("measurements", ()):
            issue = " ".join(item["issue"].split())
            (l, t, r, b), *other = item["boxes"]
            if other:
                x, y, u, v = other[0]
                dx, dy = min(r, u) - max(l, x), min(b, v) - max(t, y)
                score = dx * dy
                detail = f"& {coords(other[0])} overlap {dx:g}×{dy:g} px"
            else:
                x, y, u, v = item["limit"]
                score = max(x - l, y - t, r - u, b - v)
                detail = "bounds " + coords(item["limit"])
            label = row["label"]
            group = label.partition(" ")[0], issue
            if group not in examples or score > examples[group][0]:
                line = f"  {label} f{row['frame']} {issue} {coords(item['boxes'][0])} {detail}"
                examples[group] = score, line
    if examples:
        print("Measured text boxes in frame pixels [left,top,right,bottom], before ink trimming")
        lines = list(examples.values())
        for _, line in lines if verbose else lines[:6]:
            print(line)
        if not verbose and len(lines) > 6:
            print(f"{len(lines) - 6} more measured examples with --verbose.")


def render(args, worker, files, token, options, reuse):
    env = render_env(args.video, files)
    if worker is not None:
        return worker.measure(args.video, env, options, reuse, token, args.fresh and not getattr(args, "continuing", False))
    env["VIDEO_SHEET_CHECKS"] = "1"
    return subprocess.run(["node", "scripts/stills.mjs", args.video, *options], text=True,
                          stdout=subprocess.PIPE, input=json.dumps(reuse), env=env)


def scene_map(args, worker, files, token):
    return (edits.manifest(args.video, files) if worker is None else
            worker.manifest(args.video, files, token, args.fresh and not getattr(args, "continuing", False)))


def focus_selector(video, pick):
    """Canonical scene or line selection shared by text, overview and motion."""
    if pick.startswith("@") or ":" in pick:
        d = Path("src/videos") / video
        scene, lines = brief.moment(read(d / "script.json"), read(d / "timing.json"), pick)
        return scene + ("#" + lines.split("-")[0] if lines else "")
    return re.sub(r"#(\d+)-\1$", r"#\1", pick)


def motion(args, worker, files, token):
    """Reuse only a verified draft. Unlike pictures, motion always includes the complete audio mix for the range."""
    v, selection = args.video, args.picks
    if len(selection) > 1 or args.compact:
        sys.exit("Use --motion with at most one selector and without --compact.")
    if selection:
        selection = [focus_selector(v, selection[0])]
    state = CACHE / "previews" / v / (digest(selection, "motion")[:24] + ".json")
    prev = record(state) if not args.fresh else {}
    data = prev.get("movie")
    def path_ok(movie):
        if not isinstance(movie, dict) or not isinstance(movie.get("first"), int) or not isinstance(movie.get("warnings"), list):
            return False
        first = movie["first"]
        path = movie.get("path")
        if not isinstance(path, str) or first < 0:
            return False
        if not selection:
            return first == 0 and path == f"out/{v}-draft.mp4"
        return bool(re.fullmatch(rf"out/previews/{re.escape(v)}/{first}-\d+\.mp4", path))

    ident = stamp(data["path"]) if path_ok(data) else None
    hit = ident and prev.get("proof") == digest(selection, token, data, ident)
    local = None
    if hit:
        print("Checked earlier, same inputs and draft.")
    elif selection:
        # The global fingerprint includes audio, timing, shared code and every
        # unproven edit. Include the chosen scene's private literals as well.
        plan = scene_map(args, worker, files, token)
        if plan:
            scene = selection[0].partition("#")[0]
            local = digest(selection, plan["base"], plan["total"], plan["scenes"].get(scene),
                           code("scripts/scenes.py", "scripts/stills.mjs"))
            if (ident and not data["warnings"] and prev.get("local") == digest(local, data, ident)
                    and token == key(v, files) and ident == stamp(data["path"])):
                hit = True
                prev["proof"] = digest(selection, token, data, ident)
                save(state, prev)
                print("Selected motion and sound unchanged.")
    if not hit:
        result = render(args, worker, files, token, ["--motion", *selection], {})
        if result.returncode:
            print(result.stdout.rstrip())
            return result.returncode
        data = json.loads(result.stdout)
        if not path_ok(data) or not (ident := stamp(data["path"])) or token != key(v, files):
            sys.exit("Missing draft or inputs changed during rendering. Run this check again.")
        prev = dict(movie=data, proof=digest(selection, token, data, ident))
        if local:
            prev["local"] = digest(local, data, ident)
        save(state, prev)
    if not hit or not args.changed:
        print(data["path"])
    for line in data["warnings"]:
        print(line)
    if not args.strict:
        return 0
    qc = digest(selection, data, ident, code("scripts/qc.py", "scripts/check.py", f"src/videos/{v}/script.json",
                f"src/videos/{v}/timing.json"), tools("ffmpeg", "ffprobe", ".venv/bin/python"))
    if isinstance(prev.get("report"), str) and prev.get("qc") == digest(qc, prev["report"]):
        print(prev["report"])
        return 0
    result = subprocess.run([".venv/bin/python", "scripts/qc.py", "--draft", v, data["path"], str(data["first"])],
                            stdout=subprocess.PIPE, text=True)
    print(result.stdout.rstrip())
    if not result.returncode:
        if stamp(data["path"]) != ident or token != key(v, files):
            sys.exit("Draft changed during QC. Repeat the check.")
        report = result.stdout.rstrip()
        save(state, {**prev, "report": report, "qc": digest(qc, report)})
    return result.returncode


def native_request(args):
    """Read questions as data. Keep their order even when two concern the same frame."""
    if not (getattr(args, "native", False) or getattr(args, "review", None) is not None):
        return args
    if args.all or args.compact or args.focus is not None:
        sys.exit("Use native review with explicit timestamps, without --compact, --all or --focus.")
    timestamp = re.compile(r"(?:@|[\w-]+:)(?:\d*\.)?\d+")
    picks, questions = list(args.picks), []
    file = args.file
    if args.review is not None:
        if picks or timestamp.fullmatch(file):
            sys.exit("Use --review with a question file and no additional timestamps.")
        try:
            lines = Path(args.review).read_text().splitlines()
        except (OSError, ValueError) as e:
            sys.exit(f"Cannot read review questions: {e}")
        for i, line in enumerate(lines, 1):
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            row = line.split(maxsplit=1)
            if len(row) != 2 or not timestamp.fullmatch(row[0]):
                sys.exit(f"{args.review}:{i}: expected scene:seconds or @seconds and a question.")
            picks.append(row[0])
            questions.append(row[1].strip())
    elif timestamp.fullmatch(file):
        picks.insert(0, file)
        file = "index.tsx"
    if not picks or not all(timestamp.fullmatch(p) for p in picks):
        sys.exit("Use at least one scene:seconds or @seconds timestamp for native review.")
    return argparse.Namespace(**{**vars(args), "file": file, "picks": picks, "native": True, "questions": questions})


def review_list(args, log, changed):
    """Hand the reviewer only the full-size images and questions. Always keep a complete list."""
    paths = [line.split(":", 1)[0] for line in log.splitlines() if line.startswith("out/stills/")]
    if len(paths) != len(args.picks) or not all("/native/" in path for path in paths):
        sys.exit("Missing native review frames.")
    if not args.questions:
        return
    target = Path("out/stills") / args.video / "native" / (digest(args.picks)[:16] + ".json")
    frames = [dict(at=at, png=png, question=q) for at, png, q in zip(args.picks, paths, args.questions)]
    prior = record(target).get("frames")
    for i, row in enumerate(frames):
        if not isinstance(prior, list) or i >= len(prior) or row != prior[i]:
            changed.add(row["png"])
    if frames != prior:
        save(target, dict(video=args.video, frames=frames))
    print(f"Review {len(frames)} question(s) in {target}")


def run(args, worker=None):
    video = args.video
    safe_video(video)
    if getattr(args, "baseline", False) or getattr(args, "since", None) is not None:
        if args.native or args.review is not None or args.motion or args.check_only or args.focus is not None:
            sys.exit("Use --baseline or --since on ordinary sheets only.")
        if args.since is not None and not re.fullmatch(r"[a-f0-9]{20}", args.since):
            sys.exit("Use the 20-character ID printed by --baseline.")
    args = native_request(args)
    focus = getattr(args, "focus", None)
    if getattr(args, "boxes", False) and args.motion and focus is None:
        sys.exit("Use --boxes with a still or layout check, or add --focus to measure the selected motion.")
    if focus is not None:
        if args.picks or args.all or not re.fullmatch(r"(?:@(?:\d*\.)?\d+|[\w-]+(?::(?:\d*\.)?\d+|#\d+(?:-\d+)?)?)", focus):
            sys.exit("Use --focus with one timestamp, scene or line range and no other selectors.")
        pick = focus_selector(video, focus)
        args = argparse.Namespace(**{**vars(args), "picks": [pick], "compact": True})
    if not re.fullmatch(r"[\w.-]+\.tsx?", args.file) or not (Path("src/videos") / video / args.file).is_file():
        sys.exit(f"Missing source file src/videos/{video}/{args.file}")
    files = checked(video, args.file, args.fresh)
    report = io.StringIO()
    with contextlib.redirect_stdout(report):
        errors, editorial = check.findings(video, preview=args.picks)
    if errors:
        sys.exit(report.getvalue().strip())
    if editorial:
        print(report.getvalue().strip())
        print("Script review failed. Preview available for revision only.")
    token = key(video, files)
    if focus is not None:
        brief.brief(video, [pick], cues="#" in pick)
        # Use one type check and browser for the pictures and, optionally,
        # the moving shot. A single-request caller owns no persistent worker.
        context = contextlib.closing(Session()) if worker is None and args.motion else contextlib.nullcontext(worker)
        with context as active:
            status = pictures(args, active, files, token)
            if args.motion:
                args.compact, args.continuing = False, True
                status = max(status, motion(args, active, files, token))
    elif getattr(args, "motion", False):
        status = motion(args, worker, files, token)
    else:
        status = pictures(args, worker, files, token)
    return status or int(bool(editorial))


def pictures(args, worker, files, token):
    video = args.video
    # Picture requests generate full sheets and small overviews in one FFmpeg pass.
    # A verified picture pass also contains all the diagnostics of a check-only pass.
    folder = CACHE / "previews" / video
    native = getattr(args, "native", False)
    selection = ["--native", *args.picks] if native else args.picks
    state = folder / (digest(selection, "pictures")[:24] + ".json")
    signature = digest(selection, token)
    prev = record(state)
    usable = not args.fresh and available(prev, False)
    if args.check_only and not (usable and prev.get("key") == signature):
        state = folder / (digest(args.picks, "probe")[:24] + ".json")
        prev = record(state)
        usable = not args.fresh and available(prev, True)
    boxes = getattr(args, "boxes", False)
    changed, before, rows = set(), None, prev.get("rows")
    rules = digest(selection, code("scripts/layout.mjs", "scripts/stills.mjs", "scripts/scenes.py", "scripts/check.py", f"src/videos/{video}/facts.json"))
    valid = usable and prev.get("proof") == digest(rules, prev.get("edit"), rows, prev.get("key"))
    compare = getattr(args, "baseline", False) or getattr(args, "since", None)
    if usable and signature == prev.get("key") and (not (boxes or compare) or valid):
        log, hashes = prev["report"], prev.get("hashes")
        print("Checked earlier, same inputs and sheets.")
    else:
        manifest = scene_map(args, worker, files, token)
        if valid:
            before = rows
        dirty = edits.changed(prev.get("edit"), manifest) if valid else []
        # A private edit in a sibling scene cannot change these targeted frames.
        # Full passes always repeat the dead-screen scan.
        if (args.picks and dirty and rows and isinstance(rows, list)
                and all(isinstance(r, dict) and isinstance(r.get("label"), str)
                        and r["label"].partition(" ")[0] not in dirty for r in rows)):
            log = prev["report"]
            print("Selected frames unchanged.")
        else:
            options = selection if native else args.picks + (["--check-only"] if args.check_only else ["--compact"])
            reuse = {"dirty": dirty, "rows": rows if dirty else None}
            result = render(args, worker, files, token, options, reuse)
            log, rows = result.stdout, None
            if result.returncode:
                if worker is not None and not args.verbose and len(log.splitlines()) > 4:
                    path = state.with_suffix(".error.log")
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(log)
                    print(log.splitlines()[0], "Details in", path)
                else:
                    print(log, end="" if log.endswith("\n") else "\n")
                if getattr(args, "focus", None):
                    sys.exit(result.returncode)
                return result.returncode
            lines = log.splitlines()
            if lines and lines[-1].startswith("SHEET_CHECKS "):
                rows = json.loads(lines.pop().removeprefix("SHEET_CHECKS "))
            log = "\n".join(lines)
        outputs = sheet_paths(log)
        if (not args.check_only and not outputs) or " layout problem(s)," not in log:
            sys.exit("Preview produced incomplete results.")
        current = {p: stamp(p) for p in outputs}
        if signature != digest(selection, key(video, files)) or not all(current.values()):
            sys.exit("Inputs changed during preview or a sheet went missing. Run this check again.")
        hashes = {p: code(p) for p in outputs}
        prior = prev.get("hashes") if valid else None
        changed = {p for p in outputs if not isinstance(prior, dict) or prior.get(p) != hashes[p]}
        save(state, dict(key=signature, sheets=current, hashes=hashes, report=log, edit=manifest, rows=rows,
                         verified=digest(signature, current, log, hashes),
                         proof=digest(rules, manifest, rows, signature)))
    if compare:
        changed, before = compare_sheets(args, folder, rules, log, rows, hashes)
    if native:
        review_list(args, log, changed)
    report = log if getattr(args, "verbose", False) else concise(log, state.with_suffix(".log"))
    show(report, args, changed, before, rows)
    if boxes:
        show_boxes(rows, getattr(args, "verbose", False))
    return int(args.strict and bool(re.search(r"\b[1-9]\d* (layout problem|dead stretch)", log)))


class Session:
    """Single foreground child, no sockets. Make a fresh one after a worker failure."""
    def __init__(self):
        self.child = None
        self.key = None

    def manifest(self, video, files, token, fresh):
        if self.key != token or fresh:
            self.scene_map = edits.manifest(video, files)
            self.key = token
        return self.scene_map

    def close(self):
        child, self.child = self.child, None
        if not child:
            return
        try:
            with contextlib.suppress(BrokenPipeError):
                child.stdin.close()
            child.wait(timeout=10)
        except subprocess.TimeoutExpired:
            child.terminate()
            child.wait()
        finally:
            child.stdout.close()

    def measure(self, video, env, options, reuse, token, fresh):
        cmd = ["node", "scripts/stills.mjs", video, "--pipe"]
        if not self.child or self.child.poll() is not None:
            self.close()
            self.child = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        request = dict(roots=env["VIDEO_ART_ROOTS"], options=options, reuse=reuse, key=token, fresh=fresh)
        try:
            print(json.dumps(request), file=self.child.stdin, flush=True)
            for line in self.child.stdout:
                if line.startswith("RESULT "):
                    result = json.loads(line[7:])
                    return subprocess.CompletedProcess(cmd, result["returncode"], result["stdout"])
                print(line, end="", file=sys.stderr)
        except BrokenPipeError:
            pass
        self.close()
        raise RuntimeError("Preview worker exited before returning results. Repeat the request.")


def session(parser, args):
    """One preview request per input line. No locks while the user edits."""
    safe_video(args.video)
    if args.picks or args.all or args.fresh or args.check_only or args.changed or args.strict or args.compact or args.verbose or args.motion or args.native or args.review is not None or args.focus or args.boxes or args.baseline or args.since is not None:
        parser.error("Start with VIDEO FILE --session only. Enter selectors and flags on each input line.")

    def tool_key():
        return (stamp("node_modules/.package-lock.json"),
                code("scripts/layout.mjs", "scripts/stills.mjs", "scripts/scenes.py", "scripts/lib.mjs", "scripts/check.py",
                     "scripts/edits.py", "scripts/edits.mjs", "scripts/display.mjs", "scripts/scene-state.mjs",
                     "scripts/cutout.mjs", "scripts/short.py", "scripts/inputs.py", "scripts/movie.mjs",
                     "scripts/pcm.mjs", "scripts/brief.py",
                     "package.json", "package-lock.json"))

    runtime = tool_key()
    result = 0
    print("Ready. Enter selectors and flags, --all for a full preview, or :quit.", flush=True)
    with contextlib.closing(Session()) as worker:
        for request in sys.stdin:
            if not request.strip():
                continue
            if request.strip() == ":quit":
                break
            if tool_key() != runtime:
                sys.exit("Preview tools changed. Start a new session.")
            try:
                current = parser.parse_intermixed_args([args.video, args.file, *shlex.split(request)])
                if current.session:
                    raise ValueError("The session is already running.")
                if current.all and current.picks:
                    raise ValueError("Use --all or select particular frames.")
                with locked("preview:" + current.video):
                    status = run(current, worker)
            except SystemExit as e:
                if not isinstance(e.code, int):
                    print(e.code, file=sys.stderr)
                status = int(bool(e.code))
            except (RuntimeError, OSError, ValueError) as e:
                print(e, file=sys.stderr)
                status = 1
            result = max(result, status)
            print(f"Preview status {status}", flush=True)
    return result


def options():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    parser.add_argument("video")
    parser.add_argument("file", nargs="?", default="index.tsx", help="source entry or chapter file (default index.tsx)")
    parser.add_argument("picks", nargs="*")
    parser.add_argument("--all", action="store_true", help="all sheets and the motion scan (default with no selectors)")
    parser.add_argument("--focus", metavar="CUE", help="brief and overview for a scene, line or timestamp. Add --motion to play the line")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check-only", action="store_true", help="check layout and dead stretches without saving images")
    mode.add_argument("--motion", action="store_true", help="half-size draft with audio. A timestamp selects its narration line")
    mode.add_argument("--native", action="store_true", help="unlabelled native-size PNGs for one or more timestamps")
    mode.add_argument("--review", metavar="FILE", help="one timestamp and question per line. Write native PNGs and a review list")
    parser.add_argument("--compact", action="store_true", help="print smaller overview paths, keep the full sheets")
    listing = parser.add_mutually_exclusive_group()
    listing.add_argument("--baseline", action="store_true", help="list all selected sheets and save a comparison ID for the author")
    listing.add_argument("--since", metavar="ID", help="show changes since a fixed sheet baseline, including intervening previews")
    listing.add_argument("--changed", action="store_true", help="list only sheets whose pixels changed, keep all warnings")
    parser.add_argument("--boxes", action="store_true", help="show measured screen coordinates for clipped, unsafe and overlapping text")
    parser.add_argument("--strict", action="store_true", help="exit nonzero on layout or dead-screen findings")
    parser.add_argument("--fresh", action="store_true", help="force a new type check and new previews")
    parser.add_argument("--verbose", action="store_true", help="print all findings instead of examples by category")
    parser.add_argument("--session", action="store_true", help="keep Chrome open for one preview request per line until EOF or :quit")
    return parser


if __name__ == "__main__":
    os.chdir(ROOT)
    parser = options()
    opts = parser.parse_intermixed_args()
    if opts.all and opts.picks:
        parser.error("Use --all or select particular frames.")
    if opts.session:
        sys.exit(session(parser, opts))
    try:
        with locked("preview:" + opts.video):
            sys.exit(run(opts))
    except (RuntimeError, ValueError) as e:
        sys.exit(str(e))
