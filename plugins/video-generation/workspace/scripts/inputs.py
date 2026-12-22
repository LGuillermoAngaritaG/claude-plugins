"""Local build fingerprints. Missing/invalid receipts are always misses. No cached media blobs."""
import hashlib
import atexit
import fcntl
import functools
import json
import os
import re
import shutil
import subprocess
import sys
from tempfile import NamedTemporaryFile
from time import perf_counter, time_ns
from pathlib import Path
from contextlib import ExitStack, contextmanager

ROOT = Path(__file__).resolve().parent.parent
CACHE = Path("out/build")


def digest(*values):
    return hashlib.sha256(json.dumps(values, separators=(",", ":"), sort_keys=True).encode()).hexdigest()


def read(path, default=None):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return default


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(value, sort_keys=True, ensure_ascii=False, indent=1) + "\n"
    if not path.is_file() or path.read_bytes() != data.encode():
        with NamedTemporaryFile(dir=path.parent, prefix=".write-", delete=False) as f:
            tmp = Path(f.name)
            try:
                f.write(data.encode())
                f.close()
                tmp.replace(path)
            finally:
                tmp.unlink(missing_ok=True)


def record(path):
    """Treat truncated, malformed and older non-object receipts as cache misses."""
    value = read(path)
    return value if isinstance(value, dict) else {}


@contextmanager
def locked(name):
    """Small process locks. They are released by the OS even if a render is killed."""
    path = CACHE / "locks" / (digest(name)[:24] + ".lock")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as f:
        report = os.environ.get("VIDEO_QUEUE_TIMES") == "1"
        if report:
            start = perf_counter()
        fcntl.flock(f, fcntl.LOCK_EX)
        if report:
            print(f"queue {name} waited {perf_counter() - start:.3f}s", file=sys.stderr, flush=True)
        yield


@functools.cache
def speech_slot():
    """Reserve the GPU on the first actual model load. A verified Short never waits for a podcast."""
    lock = ExitStack()
    lock.enter_context(locked("speech"))
    atexit.register(lock.close)
    return lock


@contextmanager
def voice_files(videos):
    """Serialize writes to the same timing and clip files independently of the model slot."""
    with ExitStack() as stack:
        for video in sorted(set(videos)):
            stack.enter_context(locked("voice-files:" + video))
        yield


def prune_clips(folder, keep, previous):
    """Remove only retired generated takes listed in the previous timing file."""
    for name in set(previous) - keep:
        if re.fullmatch(r"(?:[\w-]+-\d+-[0-9a-f]{8}|cut-\d+-[0-9a-f]{24})\.wav", name):
            (folder / name).unlink(missing_ok=True)


def stamp(path):
    """Local binary identity, including replacement or an in-place write with a restored mtime."""
    try:
        st = os.stat(path)
        return [st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns]
    except FileNotFoundError:
        return None


def content(path):
    path = Path(path)
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def tree(root, *, skip=()):
    """Hash the inventory, including missing/new files. Follow symlinked assets, never a directory cycle."""
    rows, visited = [], set()
    def walk(folder):
        st = os.stat(folder)
        key = (st.st_dev, st.st_ino)
        if key in visited:
            raise ValueError(f"recursive asset directory: {folder}")
        visited.add(key)
        for f in sorted(os.scandir(folder), key=lambda e: e.name):
            if f.name == ".DS_Store" or (folder == root and f.name in skip):
                continue
            if f.is_dir():
                walk(f.path)
            else:
                rows.append((f.path, stamp(f.path)))
        visited.remove(key)
    if os.path.isdir(root):
        walk(root)
    return digest(rows)


def tools(*names):
    return digest([(name, stamp(shutil.which(name) or name)) for name in names])


def code(*files):
    return digest([(str(f), content(f)) for f in files])


def safe_video(video):
    if not re.fullmatch(r"[\w-]+/[\w-]+", video):
        sys.exit(f"expected series/id, got {video!r}")
    if not (Path("src/videos") / video / "script.json").is_file():
        sys.exit(f"unknown video {video}")


def voice_key(video):
    d = Path("src/videos") / video
    script = read(d / "script.json", {})
    spec = {k: script[k] for k in ("voice", "lang", "speed", "recording", "google", "from") if k in script}
    spec["lines"] = [(s["id"], s["lines"], s.get("tone")) for s in script["scenes"]]
    if script.get("from"):
        spec.update(pace=script.get("pace"), scenes=script["scenes"])
    takes = []
    # Phonon can load a custom model by name. Unrelated speakers and recordings
    # cannot change this voice. Omitted voice names use the language default.
    speaker = None
    if not script.get("recording"):
        name = script.get("voice")
        if name and not name.startswith(("libra:", "speechify:")) and "/" not in name:
            speaker = stamp(f"voices/{name}.safetensors")
        elif not name:
            speaker = tree("voices")
    if script.get("recording"):
        takes.append(stamp(d / script["recording"]))
    if script.get("google"):
        takes += [tree(Path("out/voice") / video), content(f"out/voice/{video}.key")]
    return digest(spec, code("scripts/tts.py", "scripts/align.py", "scripts/voice.py", "scripts/short.py",
                       "scripts/check.py", "scripts/voice_http.py", d / "timing.json"),
                  tree(f"public/audio/{video}"), speaker, takes, tools(".venv/bin/python", "ffmpeg"))


def typecheck(videos, extra=()):
    """Only the selected entries and their imports. Include errors in shared code, never grep diagnostics."""
    paths = ["src/types.d.ts", "src/Root.tsx", *(f"src/videos/{v}/index.tsx" for v in videos), *extra]
    name = CACHE / "types" / digest(sorted(paths))[:20]
    config = name.with_suffix(".json")
    cmd = ["node_modules/.bin/tsc", "--project", str(config), "--noEmit", "--pretty", "false", "--listFiles"]
    with locked(config.as_posix()):
        save(config, {"extends": "../../../tsconfig.json", "include": [], "files": [f"../../../{p}" for p in paths],
                      "compilerOptions": {"tsBuildInfoFile": f"./{name.name}.tsbuildinfo"}})
        started = time_ns()
        result = subprocess.run(cmd, capture_output=True, text=True)
    files, errors = [], []
    for line in result.stdout.splitlines():
        if line.startswith("/") and ": error TS" not in line:
            if "/node_modules/" not in line:
                files.append(os.path.relpath(line, ROOT))
        else:
            errors.append(line)
    if result.returncode or not set(paths).issubset(files):
        raise RuntimeError("\n".join(errors + [result.stderr]).strip() or "TypeScript did not list the requested files")
    if any(not (s := stamp(f)) or s[-1] >= started for f in files + ["tsconfig.json"]):
        raise RuntimeError("A source file changed during type checking. Run the check again.")
    return sorted(set(files))


def source_key(files, *, neutral=None):
    """Transitive TS/TSX/JSON imports, ambient types and resolution changes beside any dependency."""
    if not isinstance(files, list) or not files or not all(isinstance(f, str) and f and "\0" not in f for f in files):
        return None
    paths = [Path(f) for f in files]
    dirs = {p.parent for p in paths}
    # If './part' resolves to part/index.tsx today, a new sibling part.ts tomorrow
    # may take precedence. An unrelated new video directory never shadows this import.
    shadow = {str(p.parent) for p in paths if p.stem == "index"}
    candidates = {str(p.with_suffix("")) for p in paths} | shadow
    dirs.update(Path(s).parent for s in shadow)
    # A new index.tsx, file with a higher priority extension or package can change import resolution.
    names = []
    for d in sorted(dirs):
        if not d.is_dir():
            return None
        # tsc does not list imported stylesheets, font files or JavaScript under allowJs=false.
        for x in sorted(d.iterdir()):
            if x.is_dir():
                continue
            if x.suffix in (".ts", ".tsx", ".json") and (str(x.with_suffix("")) in candidates or x.name == "package.json"):
                names.append(str(x))
            elif x.suffix in (".js", ".jsx", ".mjs", ".cjs", ".css", ".scss", ".svg", ".wasm", ".woff", ".woff2"):
                names.append((str(x), content(x)))
    if not all(Path(f).is_file() for f in files):
        return None
    neutral = neutral or {}
    hashes = [(f, neutral[f] if f in neutral else content(f)) for f in files]
    return digest(hashes, code("tsconfig.json", "remotion.config.ts", "package.json", "package-lock.json",
                              "scripts/inputs.py"), names, stamp("node_modules/.package-lock.json"),
                  stamp("node_modules/.bin/tsc"), tools("node"))


def public_key():
    return tree("public", skip=("audio", "art"))


def art_scope(video, files):
    """Mount the video series and literal art roots from its imports, including inherited Shorts.
    Full inventory readers and computed folder names need every series. A missing root also
    participates in the key so its first asset invalidates the corresponding previews.
    """
    if os.getenv("VIDEO_ALL_ART") == "1":
        return None
    folders = {video.split("/")[0]}
    for name in files:
        if m := re.match(r"src/videos/([\w-]+)/", name):
            folders.add(m[1])
        text = Path(name).read_text()
        if (re.search(r"\bgetStaticFiles\b|(?:['\x22\x60])art(?:['\x22\x60]|/(?![\w-]+/))", text)
                or re.search(r"\b(?:require\.context|import\.meta\.glob)\b", text)):
            return None
        folders.update(re.findall(r"\bart/([\w-]+)/", text))
    return sorted(folders)


def score_mode(files):
    """Avoid wasted retries on obvious scene audio. The stitcher checks the actual streams."""
    if os.getenv("VIDEO_SCORE", "1") != "1":
        return "0"
    for name in files:
        if name.startswith("src/videos/") and name.endswith((".tsx", ".ts")):
            if re.search(r"@remotion/media|<\s*(?:Audio|Video|OffthreadVideo|Html5Audio|Html5Video)\b|\bvol\s*=\s*\{",
                         Path(name).read_text()):
                return "0"
    return "1"


def render_env(video, files):
    """The browser sees exactly the same art inventory as the fingerprint."""
    return dict(os.environ, VIDEO_SCORE=score_mode(files), VIDEO_ART_ROOTS=json.dumps(art_scope(video, files)))


def render_key(video, files, source, public):
    return digest(picture_key(video, files, source, public),
                  tree("public/audio" if os.getenv("VIDEO_ALL_AUDIO") == "1" else f"public/audio/{video}"),
                  code(f"src/videos/{video}/script.json", f"src/videos/{video}/timing.json"))


def picture_key(video, files, source, public):
    # Match the scope of the public directory that scripts/lib.mjs exposes to the composition.
    if not source or not files:
        raise ValueError(f"{video}: missing source dependencies. Run the type check again.")
    folders = art_scope(video, files)
    art = tree("public/art") if folders is None else [(f, tree(f"public/art/{f}")) for f in folders]
    browser = Path("node_modules/.remotion/chrome-headless-shell")
    return digest(video, source, public, art, code("scripts/lib.mjs", "scripts/movie.mjs", "scripts/pcm.mjs", "scripts/render.mjs",
                  "scripts/score.py", "scripts/score.mjs", "scripts/edits.mjs", "scripts/scene-state.mjs", "scripts/display.mjs", "scripts/edits.py",
                  "scripts/splice.py", "scripts/retime.py", "scripts/framescan.py", "scripts/cutout.mjs", "scripts/trace-loader.cjs",
                  *(f"node_modules/{name}/package.json" for name in
                    ("mediabunny", "remotion", "@remotion/media", "@remotion/renderer", "@remotion/compositor-darwin-arm64")),
                  browser / "VERSION", *sorted(browser.glob("*/VERSION"))),
                  os.getenv("VIDEO_SCORE", "1"), stamp("node_modules/@remotion/compositor-darwin-arm64/ffmpeg"),
                  os.getenv("VIDEO_BUNDLER"), os.getenv("VIDEO_ALL_AUDIO"), os.getenv("VIDEO_SCENE_IDR"),
                  os.getenv("VIDEO_OVERLAY_TRACE"), os.getenv("REMOTION_SHARED_MEMORY_BACKEND"),
                  tools("ffmpeg", "ffprobe"), sys.platform)


if __name__ == "__main__":
    os.chdir(ROOT)
    for vid in sys.argv[1:]:
        safe_video(vid)
    if not sys.argv[1:]:
        sys.exit("usage: python3 scripts/inputs.py series/id [...]")
    try:
        print(f"{len(typecheck(sys.argv[1:]))} local inputs, type check passed")
    except RuntimeError as e:
        sys.exit(str(e))
