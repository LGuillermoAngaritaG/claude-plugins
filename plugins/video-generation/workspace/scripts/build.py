"""Produce checked MP4s, captions and chapter joins. Reuse verified stages under out/build.
scripts/build.sh series/id [...]                 # selected videos, update affected joins
scripts/build.sh series --offline                # all its entries, no cloud voices
scripts/build.sh series/id --voice-only          # narration, word times and speech flags, before coding scenes
scripts/build.sh series/id --force --parts-only  # regenerate the part, leave whole-series joins alone
"""
import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

import check
import edits
import splice
import stitch
from inputs import CACHE, ROOT, code, digest, locked, public_key, read, record, render_env, render_key, safe_video, save, source_key, stamp, tools, typecheck, voice_key

PY = sys.executable


def reviewed(video, key, report, path, accept):
    """A local join may include an intentional visual effect after explicit per-finding review.
    Any changed media, QC code, finding or count invalidates the explanations. No audio overrides.
    """
    rows = report.splitlines()
    header = re.fullmatch(re.escape(video) + r": qc: (\d+) problem\(s\)  \(.*\)", rows[0]) if rows else None
    issues = [line.strip() for line in rows[1:] if line.startswith("  ") and not line.startswith("  note:")]
    if (not header or int(header[1]) != len(issues) or not issues
            or not all(x.startswith(("flicker from ", "picture frozen from ", "black picture from ")) for x in issues)):
        return None
    token = digest(video, key, report)
    prior = record(path)
    items = prior.get("findings")
    if (prior.get("key") != token or not isinstance(items, list) or not all(isinstance(x, dict) for x in items)
            or [x.get("finding") for x in items] != issues):
        items = [{"finding": x, "reason": ""} for x in issues]
        save(path, dict(video=video, key=token, findings=items))
    if not accept or any(not isinstance(x.get("reason"), str) or not x["reason"].strip() for x in items):
        raise RuntimeError(f"{report}\n{video}: QC failed. Fix the picture. For intentional effects only, "
                           f"inspect each finding, enter its reason in {path} and rebuild with --review-qc.")
    return "\n".join([rows[0], "Reviewed visual findings for this local cut:"] +
                     [f"  {x['finding']}\n    Reviewed: {x['reason'].strip()}" for x in items])


class Build:
    def __init__(self, video, args):
        self.video, self.args = video, args
        self.path = CACHE / "receipts" / f"{video}.json"
        self.raw, self.part = Path(f"out/{video}.mp4"), stitch.part_path(video)
        self.script = Path("src/videos") / video / "script.json"
        self.state = {} if args.force else record(self.path)
        self.start = perf_counter()
        self.times = {}
        self.log = CACHE / "logs" / video
        self.reused = False
        self.last = False
        self.label_scenes = []
        self.label_request = None
        self.cutout = None
        self.trace = None
        self.complete_score = False

    @contextmanager
    def stage(self, name):
        started = perf_counter()
        try:
            yield
        finally:
            self.times[name] = round(perf_counter() - started, 3)
            save(self.log / "times.json", self.times)

    def visual_failures(self, key, path):
        """Only reuse a complete, failed visual scan. A hit must still fail or require an explicit review."""
        previous = record(path)
        log = previous.get("report")
        examples = previous.get("examples")
        if (self.args.force or not isinstance(log, str) or not isinstance(examples, dict)
                or previous.get("proof") != digest(key, log, examples)
                or any(not value or stamp(name) != value for name, value in examples.items())):
            return None
        return log

    def command(self, name, *cmd, warn=False, qc_key=None):
        """Full output stays on disk. Errors and review flags are also visible on the terminal."""
        with self.stage(name):
            self.log.mkdir(parents=True, exist_ok=True)
            path = self.log / (name + ".log")
            failure = self.log / "qc-findings.json"
            diagnostic = name == "qc" and qc_key
            text = self.visual_failures(qc_key, failure) if diagnostic else None
            if text:
                print(f"{self.video}: same QC findings. Use --force to rescan.", flush=True)
                status = 1
                path.write_text(text + "\n")
            else:
                if diagnostic:
                    (self.log / "scan.json").unlink(missing_ok=True)
                with path.open("wb") as f:
                    env = dict(render_env(self.video, self.state["files"]), VIDEO_PROFILE="1") if name == "render" else None
                    if env is not None:
                        env["VIDEO_CUTOUT"] = self.cutout or ""
                        env["VIDEO_LABELS"] = self.label_request or ""
                        env["VIDEO_LABEL_SCENES"] = json.dumps(self.label_scenes)
                    result = subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT, env=env)
                    status = result.returncode
                text = path.read_text(errors="replace").strip()
                if diagnostic:
                    scan = record(self.log / "scan.json")
                    # Timings also matter on rejected edits. Only the command
                    # status and findings below can authorize a QC receipt.
                    if isinstance(scan.get("decoded"), int) and isinstance(scan.get("frames"), int):
                        self.times.update(qc_frames_measured=scan["decoded"], qc_frames_total=scan["frames"])
                        self.times["qc_sound_reused"] = scan.get("sound_reused") is True
                        if scan.get("overlapped"):
                            self.times["qc_picture_during_master"] = True
                        if "strips" in scan:
                            self.times["qc_strips"] = scan["strips"]
                            self.times["qc_strips_reused"] = scan["strips_reused"]
                        reason = scan.get("reason")
                        if reason and reason not in ("no prior scan", "full scan requested", "verified reuse", "verified parallel scan"):
                            print(f"{self.video}: full picture scan ({reason}).", flush=True)
                    if not status:
                        failure.unlink(missing_ok=True)
            if self.args.verbose and text:
                print(text, flush=True)
            if status == 1 and diagnostic:
                try:
                    explained = reviewed(self.video, qc_key, text, self.log / "qc-review.json",
                                         getattr(self.args, "review_qc", False))
                except RuntimeError:
                    # Only reviewed()'s complete lists of visual effects can reach here.
                    examples = {p: stamp(p) for p in re.findall(r": see (out/flicker/.*\.jpg)$", text, re.M)}
                    save(failure, dict(report=text, examples=examples, proof=digest(qc_key, text, examples)))
                    raise
                if explained:
                    return explained
            if status and not (warn and status == 1 and "sits " in text):
                raise RuntimeError(f"{self.video}: {name} failed. See {path}\n" + "\n".join(text.splitlines()[-25:]))
            return text

    def voice_current(self):
        return self.state.get("voice") == voice_key(self.video) and isinstance(self.state.get("listen"), list)

    def speech_report(self):
        notes = self.state["listen"]
        if len(notes) > 6 and not self.args.verbose:
            path = self.log / "listen.log"
            self.log.mkdir(parents=True, exist_ok=True)
            path.write_text("\n".join(notes) + "\n")
            for line in notes:
                if " | public/audio/" not in line:
                    print(line, flush=True)
            print(f"All flagged lines and audio paths in {path}", flush=True)
        else:
            for line in notes:
                print(line, flush=True)
        if self.args.voice_only:
            status = "checked" if "align" in self.times else "unchanged"
            print(f"{self.video}: narration {status}. Cues: python3 scripts/brief.py {self.video}")

    def status(self, public):
        """Inspect receipts without taking a lock, writing files or starting any production tool."""
        voice = self.voice_current()
        files = self.state.get("files")
        checked = self.state.get("source") and self.state.get("source") == source_key(files)
        valid = (checked and voice and isinstance(self.state.get("warnings"), list)
                 and self.raw.is_file() and self.state.get("raw") == stamp(self.raw)
                 and self.state.get("render") == render_key(self.video, files, self.state["source"], public))
        qc = (valid and self.part.is_file() and not stitch.pending(self.video).exists()
              and stitch.current_master(self.video)
              and self.state.get("qc") == self.quality_key() and isinstance(self.state.get("report"), str))
        extra = (qc and isinstance(self.state.get("mix"), str) and self.part.with_suffix(".srt").is_file()
                 and self.state.get("captions") == code(self.part.with_suffix(".srt"))
                 and self.state.get("checks") == self.check_key())
        return [name for name, current in [("voice", voice), ("types", checked), ("render", valid), ("QC", qc),
                                          ("checks/captions", extra)] if not current]

    def check_key(self):
        """Inputs to script/SFX checks outside the TS graph, and the generated subtitle itself."""
        d = self.script.parent
        script = read(self.script)
        shots = read(d / "shots.json", {})
        assets = [stamp(Path("public") / shot["src"]) for shot in shots.values()
                  if isinstance(shot, dict) and isinstance(shot.get("src"), str)] if isinstance(shots, dict) else []
        return digest(code("scripts/build.py", "scripts/check.py", "scripts/variety.py", "scripts/srt.py", "scripts/mix.py", "scripts/sfx.py",
                           *sorted(d.glob("*.tsx")), *(d / name for name in ("script.json", "timing.json", "plan.json",
                           "facts.json", "shots.json", "footage.json", "sounds-wanted.json", "references.md")),
                           f"src/channels/{script.get('channel')}.json"), assets)

    def plan(self, public):
        tasks = self.status(public)
        print(self.video, "check " + ", ".join(tasks) if tasks else "render and QC match")

    def picture(self):
        files = self.state.get("files")
        if not self.state.get("source") or self.state.get("source") != source_key(files):
            with self.stage("types"):
                files = typecheck([self.video])
                self.state.update(files=files, source=source_key(files))
                save(self.path, self.state)
        return render_key(self.video, files, self.state["source"], public_key())

    def verify(self):
        files = self.state["files"]
        return (self.state["voice"] == voice_key(self.video) and self.state["source"] == source_key(files)
                and self.state["render"] == render_key(self.video, files, self.state["source"], public_key())
                and self.state["raw"] == stamp(self.raw))

    def render(self, *options):
        profile = self.log / "render.json"
        profile.unlink(missing_ok=True)
        output = self.command("render", "node", "scripts/render.mjs", self.video, *options)
        spans = len(options[1].split(",")) if options else 1
        report = record(profile)
        rows = report.get("profiles")
        self.trace = report.get("trace")
        shared = (isinstance(rows, list) and len(rows) == spans
                  and all(isinstance(row, dict) and row.get("capture") == "shared" for row in rows))
        self.complete_score = bool(not options and shared and rows[0].get("audio") == "overlap")
        if options and options[0] == "--narration-frames" and (
                not shared or rows[0].get("audio") != "overlap" or len(output.splitlines()) != 1):
            raise splice.Incompatible("could not verify the complete new soundtrack or picture")
        if options and not shared:
            raise splice.Incompatible("capture changed or could not be verified")
        self.state["sharedCapture"] = shared
        return output

    def prepare(self, *, voiced=False, finish_only=False):
        v = self.video
        if not voiced:
            narrate([self])
        elif not self.voice_current():
            raise RuntimeError(f"{v}: voice inputs changed after narration. Build again.")
        if not self.args.force and self.state.get("qc") and not self.status(public_key()):
            self.reused = True
            self.warnings()
            return
        self.checked = self.check_key()
        self.command("check", PY, "scripts/check.py", v)
        self.command("sfx", PY, "scripts/sfx.py", "missing", v)
        key = self.picture()
        self.state["mix"] = self.command("mix", PY, "scripts/mix.py", v, warn=True)
        if (self.state.get("render") != key or not self.raw.is_file() or self.state.get("raw") != stamp(self.raw)
                or not isinstance(self.state.get("warnings"), list)):
            if finish_only:
                raise RuntimeError(f"{v}: inputs changed while preparing the join. Run scripts/build.sh --offline {v}.")
            manifest = edits.manifest(v, self.state["files"])
            if os.getenv("VIDEO_OVERLAY_TRACE") != "0":
                self.label_scenes = [name for name, data in (manifest or {}).get("scenes", {}).items()
                                     if data.get("labels") and data["end"] - data["start"] > 180]
            previous = self.state.get("edit")
            usable = (manifest and previous and self.raw.is_file() and self.state.get("raw") == stamp(self.raw)
                      and self.state.get("warnings") == [] and self.state.get("sharedCapture") is True
                      and self.state.get("editProof") == digest(previous, self.state.get("render"), self.state.get("raw"), True))
            with locked("render"):
                result = edits.replacement(v, self.raw, self.state["raw"], previous, manifest, self.render, self.times) if usable else None
                if result is None:
                    if not usable and self.state.get("render"):
                        print(f"{v}: full render (no compatible previous picture or isolated scene map).", flush=True)
                    continuous = edits.continuous(manifest)
                    self.cutout = continuous["hash"] if continuous else None
                    if self.label_scenes:
                        request = json.dumps(edits.request(v, self.state["files"]))
                        if len(request) < 64000:
                            self.label_request = request
                    output = self.render()
                    if self.label_request and self.trace:
                        manifest["windows"] = self.trace
                    if continuous:
                        if self.trace:
                            manifest["trace"] = self.trace
                        else:
                            print(f"{v}: incomplete object trace. Future edits will use a full render.", flush=True)
                else:
                    output, self.times["frames_rendered"] = result
                    self.times["frames_total"] = manifest["total"]
            if manifest and manifest.get("narration") and (
                    self.complete_score or result is not None and (previous.get("narration") or {}).get("audited") is True):
                manifest["narration"]["audited"] = True
            self.state.update(render=key, raw=stamp(self.raw),
                              edit=manifest, editProof=digest(manifest, key, stamp(self.raw), self.state["sharedCapture"]),
                              warnings=[s for s in output.splitlines() if s != str(self.raw)])
            if not self.raw.is_file() or not self.verify():
                raise RuntimeError(f"{v}: inputs changed during rendering. Build again.")
            save(self.path, self.state)
        self.warnings()

    def warnings(self):
        mix = self.state["mix"]
        if "too loud" in mix or "too quiet" in mix:
            print(mix, flush=True)
        for line in self.state.get("warnings", []):
            print(line, flush=True)

    def quality_key(self):
        return digest(code(self.script, self.script.with_name("timing.json"), "scripts/check.py",
                           "scripts/qc.py", "scripts/framescan.py"),
                      tools("ffmpeg", "ffprobe", PY), stitch.version(), stamp(self.part))

    def overlap(self):
        # Earlier parts already overlap the next render. On patches the
        # incremental scan is usually much cheaper than decoding every frame.
        return (self.last and not self.args.force and "render" in self.times
                and "frames_rendered" not in self.times and os.environ.get("VIDEO_QC_OVERLAP") != "0")

    @staticmethod
    def measure(raw, dest):
        from qc import measure
        before = perf_counter()
        measure(raw, dest)
        return round(perf_counter() - before, 3)

    def master(self, stack):
        future = path = None

        def start(raw):
            nonlocal future, path
            try:
                if stitch.probe(raw)["counts"][0] < 600:
                    return
                path = Path(stack.enter_context(TemporaryDirectory(dir=self.log))) / "picture.bin"
                pool = stack.enter_context(ThreadPoolExecutor(max_workers=1))
                future = pool.submit(self.measure, raw, path)
            except (OSError, ValueError, KeyError, IndexError, RuntimeError, subprocess.SubprocessError) as e:
                print(f"{self.video}: picture check deferred until mastering finishes ({type(e).__name__}).", flush=True)

        with self.stage("master"):
            changed = stitch.master(self.video, self.args.force, on_copy=start if self.overlap() else None)
        self.command("captions", PY, "scripts/srt.py", self.video)
        if future is not None:
            try:
                self.times["picture_scan"] = future.result()
                if path.is_file():
                    return changed, ["--measured", str(path)]
            except Exception as e:
                # This job is optional. Never use partial measurements, and
                # never suppress failure of the mandatory mastered-file QC.
                print(f"{self.video}: repeating picture check after mastering ({type(e).__name__}).", flush=True)
        return changed, ["--refresh" if self.args.force else "--incremental"]

    def finish(self):
        v = self.video
        if self.reused:
            self.summary(False)
            return
        # Only finishing replaces a mastered part. A failed or interrupted check
        # must not leak that part into a later sibling's join.
        save(stitch.pending(v), {"part": str(self.part)})
        with ExitStack() as stack:
            changed, mode = self.master(stack)
            key = self.quality_key()
            if self.state.get("qc") != key or not isinstance(self.state.get("report"), str):
                # Only a pass or explicit, matching review can set the success receipt.
                report = self.command("qc", PY, "scripts/qc.py", *mode, v, qc_key=key)
                if key != self.quality_key():
                    raise RuntimeError(f"{v}: part changed during QC. Build again.")
                self.state.update(qc=key, report=report)
        if not self.verify() or self.checked != self.check_key():
            raise RuntimeError(f"{v}: source or media changed during finishing. Build again.")
        self.state.update(checks=self.checked, captions=code(self.part.with_suffix(".srt")))
        save(self.path, self.state)
        stitch.pending(v).unlink(missing_ok=True)
        self.summary(changed)

    def summary(self, changed):
        summary = "rendered" if "render" in self.times else "reused render"
        if changed:
            summary += ", mastered"
        if "qc" not in self.times:
            summary += ", reused QC"
        self.times["wall"] = round(perf_counter() - self.start, 3)
        save(self.log / "times.json", self.times)
        print(f"{self.part}  {summary}  {self.times['wall']:.1f}s\n{self.state['report']}", flush=True)


def narrate(jobs):
    """Start the local models once per batch, skipping videos with unchanged checked narration."""
    dirty = [job for job in jobs if not job.voice_current()]
    scripts = {job.video: read(job.script) for job in dirty}
    before = {job.video: code(job.script) for job in dirty}
    stages = [
        ("google", "voice", [j for j in dirty if scripts[j.video].get("google")]),
        ("tts", "tts", [j for j in dirty if not scripts[j.video].get("recording")]),
        ("align", "align", dirty),
    ]
    reports = {job.video: [] for job in dirty}
    for stage, script, group in stages:
        if not group:
            continue
        driver = group[0]
        output = driver.command(stage, PY, f"scripts/{script}.py", *(j.video for j in group))
        if not driver.args.verbose:
            for line in output.splitlines():
                if ": backed up narration in out/voice-backups/" in line:
                    print(line, flush=True)
        # A multi-video stage has one log and one elapsed time. Keep per-video speech flags separate.
        for job in group:
            if job is not driver:
                job.times[stage] = driver.times.get(stage, 0)
                job.log.mkdir(parents=True, exist_ok=True)
                (job.log / (stage + ".log")).write_text(f"Batch log: {driver.log / (stage + '.log')}\n")
            for line in output.splitlines():
                if (line.startswith(job.video + ":") and ("drifted" in line or "speech check: listen" in line)
                        or f"| public/audio/{job.video}/" in line):
                    reports[job.video].append(line)
    for job in dirty:
        if before[job.video] != code(job.script):
            raise RuntimeError(f"{job.video}: script changed during narration. Build again.")
        job.state.update(voice=voice_key(job.video), listen=reports[job.video])
        save(job.path, job.state)
        save(job.log / "times.json", job.times)
    for job in jobs:
        job.speech_report()


def run(args):
    videos = list(dict.fromkeys(check.expand(args.videos)))
    for video in videos:
        safe_video(video)
    if args.offline:
        os.environ.update(VIDEO_OFFLINE="1", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    if args.plan:
        public = public_key()
        for v in videos:
            Build(v, args).plan(public)
        return
    series = sorted({v.split("/")[0] for v in videos})
    with ExitStack() as stack:
        for name in series:
            stack.enter_context(locked("series:" + name))
        jobs = [Build(v, args) for v in videos]
        narrate(jobs)
        if args.voice_only:
            return
        # One CPU finishing job can run beside the next render. No second renderer competes for the GPU.
        pending, failures = [], []
        with ThreadPoolExecutor(max_workers=1) as pool:
            for job in jobs:
                try:
                    job.prepare(voiced=True)
                except (RuntimeError, ValueError, OSError, subprocess.CalledProcessError) as e:
                    failures.append(str(e))
                    # Drain the earlier jobs so a later type error cannot hide a QC failure.
                    break
                job.last = job is jobs[-1]
                pending.append(pool.submit(job.finish))
            for future in pending:
                try:
                    future.result()
                except (RuntimeError, ValueError, OSError, subprocess.CalledProcessError) as e:
                    failures.append(str(e))
        if failures:
            raise RuntimeError("\n".join(failures) + "\nWhole-series joins were left unchanged.")
        if not args.parts_only:
            public = public_key()
            def verified(video):
                job = Build(video, args)
                job.state = record(job.path)
                return not job.status(public)
            for name in series:
                # Re-rendering a part does not authorize removing chapters from
                # an existing cut. Only stitch.sh --force opts into that change.
                stitch.assemble(name, False, verified)


if __name__ == "__main__":
    os.chdir(ROOT)
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("videos", nargs="+", help="series or series/id")
    parser.add_argument("--offline", action="store_true", help="refuse cloud speech calls and use cached local models")
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument("--plan", action="store_true", help="inspect voice, type, render and QC receipts without running anything")
    scope.add_argument("--voice-only", action="store_true", help="prepare voice and word times for scene authors")
    parser.add_argument("--parts-only", action="store_true", help="skip whole-series and section joins")
    parser.add_argument("--force", action="store_true", help="rerun stages, preserving cached speech takes")
    parser.add_argument("--review-qc", action="store_true", help="use matching per-finding explanations for intentional visual effects in a local cut")
    parser.add_argument("--verbose", action="store_true", help="print stage logs as well as saving them")
    try:
        run(parser.parse_intermixed_args())
    except (RuntimeError, ValueError, subprocess.CalledProcessError) as e:
        sys.exit(str(e))
