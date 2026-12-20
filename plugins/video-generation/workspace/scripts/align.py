#!/usr/bin/env python3
"""Word times for the narration, and a check that the voice said every word, from a local Whisper transcription.

For each video, adds to every clip of timing.json its "words": [word, start, end], in seconds
into the clip. The words are the ones of script.json; the transcription only gives their times.
Scenes read them as `words[i]`, captions follow them, and `said(words, i, 'word')` puts a cue on one.

A script.json with "recording": "voice.wav" (a file beside it: an ElevenLabs export, your own
voice, anything ffmpeg reads) takes its voice from that file instead of the voice step. The file is one
take of the whole script, read in order. It is cut into one clip per line, where each line starts.
Whisper's word times can be off by a few tenths of a second, so every cut is moved into the pause
next to it and never falls inside a word, and each line is brought to the level of the median line,
so a take that came out quieter than its neighbours does not show.

The speech check lists, per line, the words of the script that Whisper did not hear, and keeps them
in timing.json as "missed" (with what it did hear as "heard"). Nobody listens before a video is
published: a flagged line is one to listen to. Whisper also mishears correct words, mostly names it
does not know, so a flag is not proof. Numbers said as words but heard as digits, and spellings that
differ a little ("neighbour", "neighbor"), are not flagged. A flagged line of a Libra voice is read again, up to
three more takes; the first take with fewer words missed replaces the clip ("seed" in timing.json names it).

Usage: .venv/bin/python scripts/align.py <series | series/id> [...]
"""
import difflib
import hashlib
import json
import os
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

import numpy as np
import soundfile as sf

import check  # scripts/check.py: expand()

ROOT = Path(__file__).resolve().parent.parent
PAD = 0.06  # a clip of a recording starts this long before its first word
TAIL = 0.25  # the last line of a scene ends this long after its last sound
GAIN = 12  # dB a line may be raised or lowered to the level of the median line
SR = 48000
CUT = "6"  # how lines are cut: changing it cuts every recording again (Whisper's words of it are kept in out/align/)
_models: dict = {}


def samples(wav: Path) -> np.ndarray:
    """Whisper's mono float samples. Feed ordinary voice clips to libswresample in process."""
    if wav.stat().st_size < 16 * 1024 * 1024 and wav.suffix in (".wav", ".take"):
        try:
            with sf.SoundFile(wav) as f:
                if f.subtype == "PCM_16" and f.channels == 1 and f.frames:
                    import av
                    frame = av.AudioFrame.from_ndarray(f.read(dtype="int16")[None, :], format="s16", layout="mono")
                    frame.sample_rate = f.samplerate
                    resampler = av.AudioResampler(format="flt", layout="mono", rate=16000)
                    chunks = resampler.resample(frame) + resampler.resample(None)
                    return np.concatenate([chunk.to_ndarray().ravel() for chunk in chunks])
        except (ImportError, OSError, RuntimeError, ValueError):
            pass  # Old environments and nonstandard encodings use the same ffmpeg fallback as recordings.
    raw = subprocess.check_output(["ffmpeg", "-loglevel", "error", "-i", str(wav), "-f", "f32le", "-ar", "16000", "-ac", "1", "-"])
    return np.frombuffer(raw, np.float32)


def heard(wav: Path, lang: str, big: bool = False) -> list[tuple[str, float, float]]:
    """Every word Whisper hears in a file, with its start and end in seconds. `big` uses the larger model, for a second
    opinion on a line the small one flagged. It runs on the GPU when mlx-whisper is in the venv (an Apple Silicon Mac:
    workspace.sh installs it), on the CPU otherwise."""
    name = ("medium.en" if lang == "en" else "medium") if big else "small"
    # Only reusable recognition results, never a script's interpretation of them. A long
    # recording is cached separately by from_recording. Discarded retakes need no cache.
    if wav.suffix != ".wav" or wav.stat().st_size >= 16 * 1024 * 1024:
        return recognize(wav, lang, name)
    from inputs import content, digest, record, save
    key = digest(1, name, lang, content(wav))
    cache = ROOT / "out/align/clips" / key[:2] / (key + ".json")
    prev = record(cache)
    words = prev.get("words")
    if isinstance(words, list) and prev.get("proof") == digest(key, words):
        return [tuple(row) for row in words]
    words = recognize(wav, lang, name)
    save(cache, {"words": words, "proof": digest(key, words)})
    return words


def mlx_transcript(whisper, audio, lang, name):
    """MLX Whisper 0.4.3 re-encodes each window for word-level timestamps.
    Reuse one identical input in the large model, scoped to this one call.
    Keep Whisper's decoder, fallbacks and timestamp code intact.
    """
    repo = f"mlx-community/whisper-{name}-mlx"

    def run():
        return whisper.transcribe(audio, path_or_hf_repo=repo, language=lang, word_timestamps=True,
                                  condition_on_previous_text=False)

    if (name == "small" or getattr(whisper, "__version__", None) != "0.4.3"
            or os.getenv("VIDEO_WHISPER_REUSE", "1") == "0"):
        return run()

    import mlx.core as mx
    from mlx_whisper.transcribe import ModelHolder
    # The alignment command uses one model on one thread, under speech_slot.
    model = ModelHolder.get_model(repo, mx.float16)
    encoder = model.encoder
    previous = features = None

    def once(mel):
        nonlocal previous, features
        key = (mel.shape, mel.dtype, np.asarray(mel).tobytes())
        if key != previous:
            features = encoder(mel)
            previous = key
        return features

    try:
        model.encoder = once
        return run()
    finally:
        model.encoder = encoder


def recognize(wav: Path, lang: str, name: str) -> list[tuple[str, float, float]]:
    from inputs import speech_slot
    speech_slot()
    audio = samples(wav)
    try:
        import mlx_whisper  # Loading models on a warm alignment run used to dominate it.
    except ImportError:
        mlx_whisper = None
    if mlx_whisper:
        r = mlx_transcript(mlx_whisper, audio, lang, name)
        return [(w["word"], float(w["start"]), float(w["end"])) for s in r["segments"] for w in s.get("words", [])]
    if name not in _models:
        from faster_whisper import WhisperModel
        _models[name] = WhisperModel(name, device="cpu", compute_type="int8")
    segments, _ = _models[name].transcribe(audio, language=lang, word_timestamps=True, condition_on_previous_text=False)
    return [(w.word, float(w.start), float(w.end)) for s in segments for w in s.words]


def key(word: str) -> str:
    plain = unicodedata.normalize("NFD", word.lower())  # accents off: Whisper writes "como" for "cómo"
    return re.sub(r"[\W_]", "", "".join(c for c in plain if not unicodedata.combining(c)))


# Number words, English and Spanish. The voice says them; Whisper often writes digits instead.
NUMBERS = set(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen "
    "eighteen nineteen twenty thirty forty fifty sixty seventy eighty ninety hundred thousand million billion point half "
    "percent and a first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth fourteenth "
    "fifteenth sixteenth seventeenth eighteenth nineteenth twentieth thirtieth twenties thirties forties fifties sixties "
    "seventies eighties nineties hundreds "
    "cero uno una un dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince dieciseis "
    "diecisiete dieciocho diecinueve veinte veintiuno veintidos treinta cuarenta cincuenta sesenta setenta ochenta noventa "
    "cien ciento cientos doscientos trescientos cuatrocientos quinientos mil millon millones coma".split()
)


# Words Whisper writes as another word that sounds the same: hearing the second is hearing the first.
SOUNDALIKE = {"quire": {"choir"}, "sequel": {"sql"}, "pie": {"py", "pi"}, "cache": {"cash"}, "cached": {"cashed", "cash"}, "wait": {"weight"}, "waits": {"weights"}, "queue": {"q"}, "grey": {"gray"}, "clawd": {"claude"}, "site": {"sight", "cite"}, "route": {"root"}, "writes": {"rights"}, "warn": {"worn"}, "ex": {"x"}, "is": {"heres", "thats", "whats", "its", "theres"},  "vanes": {"veins"}, "vane": {"vein"}, "tonne": {"ton"}, "tonnes": {"tons"}, "mount": {"mt"}, "metres": {"meters"}, "metre": {"meter"}, "litres": {"liters"}, "litre": {"liter"}}


def missed(line: str, found: list[tuple[str, float, float]]) -> list[str]:
    """The words of a line that Whisper did not hear, written plain (lower case, no accents)."""
    split = lambda words: [k for w in words for k in map(key, re.split(r"[-\u2013]", w)) if k]
    said, got = split(check.plain(line).split()), split(w for w, _, _ in found)
    if said == got:
        return []
    raw = " ".join(w for w, _, _ in found)
    digits = any(c.isdigit() for c in raw)
    # A recognized word may satisfy one occurrence. Match runs before
    # individual words: "S P Y" and "US" may come back as "SPY" and "U .S.".
    def runs(words):
        for a in range(len(words)):
            for b in range(a + 1, min(a + 7, len(words) + 1)):
                yield "".join(words[a:b]), range(a, b)
    joins = {}
    for word, span in runs(got):
        joins.setdefault(word, []).append(span)
    matches = [(s, g) for word, s in runs(said) for g in joins.get(word, ())]
    # “Here is” can be one contraction, even when the next “is” is missing.
    for a, (left, right) in enumerate(zip(said, said[1:])):
        if right == "is" and left + "s" in SOUNDALIKE["is"]:
            matches.extend((range(a, a + 2), g) for g in joins.get(left + "s", ()))
    hit, used = set(), set()
    for s, g in sorted(matches, key=lambda pair: len(pair[0]) + len(pair[1]), reverse=True):
        if hit.isdisjoint(s) and used.isdisjoint(g):
            hit.update(s)
            used.update(g)
    signs = {w for sign, names in {"$": "dollar dollars us cent cents", "GB": "gigabyte gigabytes", "cm": "centimeter centimeters", "mm": "millimeter millimeters", "€": "euro euros", "£": "pound pounds", "%": "percent", "°": "degree degrees"}.items() if sign in raw for w in names.split()}
    missing = []
    for k, w in enumerate(said):
        if k in hit or w in signs or (digits and w in NUMBERS):
            continue
        for i, g in enumerate(got):
            if i not in used and (g in SOUNDALIKE.get(w, ()) or difflib.SequenceMatcher(None, w, g).ratio() >= 0.8):
                used.add(i)
                break
        else:
            missing.append(w)
    return missing


def report(vid: str, script: dict, timing: dict) -> None:
    """Prints the lines to listen to."""
    for s in script["scenes"]:
        for line, c in zip(s["lines"], timing[s["id"]]):
            if c.get("missed") and c.get("heard"):  # flagged by an older, stricter check: look again
                c["missed"] = missed(line, [(w, 0, 0) for w in c["heard"].split()])
    flags = [(s["id"], i, c) for s in script["scenes"] for i, c in enumerate(timing[s["id"]]) if c.get("missed")]
    lines = sum(len(s["lines"]) for s in script["scenes"])
    if not flags:
        print(f"{vid}: speech check: Whisper heard every word of the {lines} lines")
        return
    print(f"{vid}: speech check: listen to {len(flags)} of {lines} lines; Whisper did not hear the words on the left")
    for scene, i, c in flags:
        print(f"  {scene} {i}: {', '.join(c['missed'])}  | heard: {c.get('heard', '')[:90]}  | public/audio/{vid}/{c['file']}")


def place(tokens: list[str], found: list[tuple[str, float, float]], end: float) -> list[list]:
    """Gives every script word a start and an end. A word Whisper heard gets its time; the others share the time between their neighbours."""
    times: list = [None] * len(tokens)
    match = difflib.SequenceMatcher(None, [key(t) for t in tokens], [key(w) for w, _, _ in found], autojunk=False)
    for a, b, n in match.get_matching_blocks():
        for k in range(n):
            times[a + k] = found[b + k][1:]
    i = 0
    while i < len(tokens):
        if times[i] is not None:
            i += 1
            continue
        j = i
        while j < len(tokens) and times[j] is None:
            j += 1
        t0 = times[i - 1][1] if i else 0.0
        t1 = times[j][0] if j < len(tokens) else end
        sizes = [len(t) + 1 for t in tokens[i:j]]
        at = t0
        for k, size in enumerate(sizes):
            step = (t1 - t0) * size / sum(sizes)
            times[i + k] = (at, at + step)
            at += step
        i = j
    return [[tok, round(a, 2), round(max(a, b), 2)] for tok, (a, b) in zip(tokens, times)]


def levels(a: np.ndarray) -> tuple[np.ndarray, float]:
    """The level of every 10 ms of a recording in dB, and the level under which it is a pause: 25 dB under its typical
    10 ms, and never above -45 dBFS."""
    n = SR // 100
    level = 10 * np.log10(np.mean(a[: len(a) // n * n].reshape(-1, n) ** 2, axis=1) + 1e-12)
    sound = level[level > -60]
    return level, min(-45.0, float(np.median(sound)) - 25) if len(sound) else -45.0


def pauses(level: np.ndarray, floor: float) -> list[tuple[float, float]]:
    """Every pause of a recording, (start, end) in seconds."""
    edges = np.flatnonzero(np.diff(np.concatenate([[0], (level < floor).astype(np.int8), [0]])))
    return [(s / 100, e / 100) for s, e in zip(edges[::2], edges[1::2])]


def cut(ps: list[tuple[float, float]], end: float, start: float, first: float) -> float:
    """Where a line starts: Whisper says the line before ends at `end` and this line's first word runs from `start` to
    `first`. Whisper ends words where they end, but starts the first word after a pause too early, by up to 1.5 s: it
    gives the pause to the word. So the pause between the lines ends between `end` and `first`, and the cut goes PAD
    before the end of the longest pause there. Not a pause after `first`: the voice often pauses after a short first
    word ("So. ... our example"). The first line of a recording (`end` 0) starts where its first silence ends: a Short's
    recording opens with only PAD of it, shorter than the gaps inside a word."""
    if not end:
        return max(0.0, ps[0][1] - PAD) if ps and ps[0][0] == 0 else 0.0
    near = [(s, e) for s, e in ps if e <= first - 0.05 and e > min(end, start) - 0.3]
    if not near:
        return max(0.0, start - PAD)
    s, e = max(near, key=lambda p: p[1] - p[0])
    return max(s, e - PAD)


def stop(ps: list[tuple[float, float]], first: float, end: float, total: float) -> float:
    """Where the last line of a scene ends: TAIL into the first pause of 0.25 s or more after its last word (Whisper
    says it runs from `first` to `end`), and never past that pause, so the next sound is not let in. Whisper puts the
    end early as often as late: the pause is looked for from 0.3 s before it, but not before the word starts."""
    at = max(end - 0.3, first + 0.05)
    for s, e in ps:
        if e > at and e - max(s, first + 0.05) >= 0.25:
            return min(max(s, first + 0.05) + TAIL, e)
    return min(total, end + TAIL)


def even(clips: list[np.ndarray], floor: float) -> list[np.ndarray]:
    """Every clip at the speech level of the median clip, by at most GAIN dB and with peaks under -1 dBFS, and with a
    fade of 5 ms at both ends, against a click."""
    speech = []
    for c in clips:
        level, _ = levels(c)
        loud = level > floor
        speech.append(10 * np.log10(np.mean(10 ** (level[loud] / 10))) if loud.any() else None)
    aim = float(np.median([v for v in speech if v is not None]))
    fade = np.linspace(0, 1, SR // 200, dtype=np.float32)
    out = []
    for c, v in zip(clips, speech):
        gain = 0.0 if v is None else min(float(np.clip(aim - v, -GAIN, GAIN)), -1 - 20 * np.log10(np.max(np.abs(c)) + 1e-9))
        c = c * np.float32(10 ** (gain / 20))
        if len(c) > 2 * len(fade):
            c[: len(fade)] *= fade
            c[-len(fade) :] *= fade[::-1]
        out.append(c)
    return out


def same_cut(was: dict, clip: dict, path: Path, lang: str) -> bool:
    """For legacy recordings, prove the old cut by reproducing it from the whole take.

    Unlike a TTS filename, this name includes the recording bytes, script and cut
    version. Require both the reproduced file and all reconstructed word offsets
    to agree before preserving an earlier check. Equal duration alone proves nothing.
    """
    if not isinstance(was.get("missed"), list) or was.get("speechLang", "en") != lang:
        return False
    if "audioHash" in was:
        return (was["audioHash"] == clip["audioHash"]
                and [w[0] for w in was.get("words", [])] == [w[0] for w in clip["words"]])
    return (all(was.get(k) == clip[k] for k in ("file", "dur", "gap", "words"))
            and path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == clip["audioHash"])


def from_recording(vid: str, script: dict, lang: str) -> dict:
    """Cuts the recording into one clip per line and returns the timing of the video."""
    d = ROOT / "src/videos" / vid
    src = d / script["recording"]
    lines = [(s["id"], i, line) for s in script["scenes"] for i, line in enumerate(s["lines"])]
    audio = src.read_bytes()
    source = hashlib.sha1(audio)
    cut_id = source.copy()
    # Preserve the names of existing English recordings, including long podcast episodes.
    cut_id.update(json.dumps(lines).encode() + CUT.encode() + (lang.encode() if lang != "en" else b""))
    digest = cut_id.hexdigest()[:8]
    out = ROOT / "public/audio" / vid
    out.mkdir(parents=True, exist_ok=True)
    old = json.loads((d / "timing.json").read_text()) if (d / "timing.json").exists() else {}
    if script.get("from") and old and any(c["file"].startswith("cut-") for row in old.values() for c in row):
        import short
        if short.intact(script, old, audio, out):
            return old
    if (old and set(old) == {s["id"] for s in script["scenes"]}
            and all(len(old[s["id"]]) == len(s["lines"]) for s in script["scenes"])
            and all(c["file"] == f"{sid}-{i}-{digest}.wav" and (out / c["file"]).is_file()
                    and c.get("audioHash") == hashlib.sha256((out / c["file"]).read_bytes()).hexdigest()
                    for sid, clips in old.items() for i, c in enumerate(clips))):
        return old  # the same recording and the same script as last time
    source.update(lang.encode())
    del audio
    total = sf.info(src).duration
    tokens = [(n, tok) for n, (_, _, line) in enumerate(lines) for tok in check.plain(line).split()]
    kept = ROOT / "out/align" / f"{source.hexdigest()[:12]}.json"
    if not kept.exists():
        kept.parent.mkdir(parents=True, exist_ok=True)
        tmp = kept.with_suffix(f".{os.getpid()}.tmp")
        tmp.write_text(json.dumps(heard(src, lang)))
        tmp.replace(kept)
    words = place([tok for _, tok in tokens], [tuple(w) for w in json.loads(kept.read_text())], total)
    per = [[] for _ in lines]
    for (n, _), word in zip(tokens, words, strict=True):
        per[n].append(word)
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(src), "-f", "f32le", "-ar", str(SR), "-ac", "1", "-"], check=True, capture_output=True).stdout
    a = np.frombuffer(raw, np.float32)
    level, floor = levels(a)
    ps = pauses(level, floor)
    starts = [cut(ps, per[k - 1][-1][2] if k else 0.0, per[k][0][1], per[k][0][2]) for k in range(len(lines))]
    # Inside a scene the take plays on to the next line, with its own pauses. The last line of a scene ends after its last sound.
    stops = [starts[k + 1] if k + 1 < len(lines) and lines[k + 1][0] == scene else stop(ps, per[k][-1][1], per[k][-1][2], total) for k, (scene, _, _) in enumerate(lines)]
    for k, (scene, i, _) in enumerate(lines):
        if stops[k] - starts[k] < 0.2:
            sys.exit(f"{vid}: {scene} {i}: the cut lands at {starts[k]:.2f} to {stops[k]:.2f} s of {script['recording']}; Whisper lost this line, listen to the take")
    clips = even([a[round(s * SR) : round(e * SR)].copy() for s, e in zip(starts, stops)], floor)
    timing: dict = {s["id"]: [] for s in script["scenes"]}
    for k, (scene, i, _) in enumerate(lines):
        name = f"{scene}-{i}-{digest}.wav"
        tmp = (out / name).with_suffix(f".{os.getpid()}.tmp")
        sf.write(tmp, clips[k], SR, format="WAV", subtype="PCM_16")
        clip = {"file": name, "dur": round(len(clips[k]) / SR, 3), "gap": 0, "words": [[w, round(max(0, b - starts[k]), 2), round(max(0, e - starts[k]), 2)] for w, b, e in per[k]]}
        # A clip that sounds exactly as before keeps its speech check, so cutting again does not transcribe it again.
        was = old.get(scene, [])[i] if i < len(old.get(scene, [])) else {}
        clip["audioHash"] = hashlib.sha256(tmp.read_bytes()).hexdigest()
        # The offsets above were calculated from the recording in this language.
        # Keep them when transcribe() checks the newly cut individual WAV.
        if lang != "en":
            clip["speechLang"] = lang
        if same_cut(was, clip, out / name, lang):
            clip.update({key: was[key] for key in ("missed", "heard") if key in was})
        if (out / name).is_file() and hashlib.sha256((out / name).read_bytes()).hexdigest() == clip["audioHash"]:
            tmp.unlink()
        else:
            tmp.replace(out / name)
        timing.setdefault(scene, []).append(clip)
    # Prune replaced cuts only after the completed timeline is published.
    return timing


def retake(wav: Path, clip: dict, line: str, script: dict, lang: str) -> list[tuple[str, float, float]] | None:
    """Reads a flagged line again with another seed and keeps the better takes; returns what Whisper hears in the last one kept."""
    import tts  # scripts/tts.py: read()

    best, trial = None, wav.with_suffix(".take")
    for seed in (1, 2, 3):
        a, sr = tts.read(check.plain(line), script["voice"], script.get("speed", tts.SPEED), lang, seed)
        sf.write(trial, a, sr, format="WAV")
        found = heard(trial, lang, big=True)
        if len(missed(line, found)) < len(clip["missed"]):
            trial.replace(wav)
            best = found
            clip.update(dur=round(len(a) / sr, 3), missed=missed(line, found), seed=seed)
        if not clip["missed"]:
            break
    trial.unlink(missing_ok=True)
    return best


def first_pass(vid: str, script: dict, timing: dict, lang: str) -> tuple[int, list]:
    """Run the small model, saving uncertain clips for a second opinion."""
    todo = []
    new = 0
    for scene in script["scenes"]:
        for line, clip in zip(scene["lines"], timing[scene["id"]], strict=True):
            path = ROOT / "public/audio" / vid / clip["file"]
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            text_changed = "words" in clip and [w[0] for w in clip["words"]] != check.plain(line).split()
            # Only a migration of a legacy take suppresses automatic local retakes.
            # A known WAV replacement needs the same checks as a newly generated line.
            legacy = "audioHash" not in clip and "words" in clip and "missed" in clip and not text_changed
            if clip.get("audioHash") != digest or clip.get("speechLang", "en") != lang or text_changed:
                # Old timings lack provenance. Check them once locally instead of certifying
                # a replacement take just because it has the same name and duration.
                for k in ("words", "missed", "heard"):
                    clip.pop(k, None)
                clip["dur"] = round(sf.info(path).duration, 3)
            clip["audioHash"] = digest
            if lang != "en" or "speechLang" in clip:
                clip["speechLang"] = lang
            if "words" in clip and "missed" in clip:
                continue
            found = heard(path, lang)
            clip.setdefault("words", place(check.plain(line).split(), found, clip["dur"]))
            clip["missed"] = missed(line, found)
            clip.pop("heard", None)
            if clip["missed"]:
                todo.append((path, clip, line, found, legacy))
            new += 1
    return new, todo


def second_pass(script: dict, lang: str, todo: list) -> None:
    for path, clip, line, found, legacy in todo:
        again = heard(path, lang, big=True)
        missing = missed(line, again)
        if len(missing) < len(clip["missed"]):
            found, clip["missed"] = again, missing
        if not legacy and clip["missed"] and str(script.get("voice", "")).startswith("libra:") and not script.get("recording"):
            better = retake(path, clip, line, script, lang)
            if better:
                found = better
                clip["words"] = place(check.plain(line).split(), found, clip["dur"])
                clip["audioHash"] = hashlib.sha256(path.read_bytes()).hexdigest()
        if clip["missed"]:
            clip["heard"] = " ".join(w.strip() for w, _, _ in found)


def transcribe(vid: str, script: dict, timing: dict, lang: str) -> int:
    new, todo = first_pass(vid, script, timing, lang)
    second_pass(script, lang, todo)
    return new


def main() -> None:
    from inputs import prune_clips, read
    if not sys.argv[1:]:
        sys.exit(__doc__)
    # MLX keeps only its last model. Bound the number of in-flight timelines,
    # complete each video in input order and never persist half-checked flags.
    videos = list(dict.fromkeys(check.expand(sys.argv[1:])))
    for start in range(0, len(videos), 8):
        batch = []
        for vid in videos[start : start + 8]:
            d = ROOT / "src/videos" / vid
            script = json.loads((d / "script.json").read_text())
            lang = script.get("lang", "en")
            path = d / "timing.json"
            old = read(path, {}) if script.get("recording") else {}
            timing = from_recording(vid, script, lang) if script.get("recording") else json.loads(path.read_text())
            new, todo = first_pass(vid, script, timing, lang)
            batch.append((vid, script, timing, lang, new, todo, old))
        for vid, script, timing, lang, new, todo, old in batch:
            d = ROOT / "src/videos" / vid
            if read(d / "script.json") != script:
                raise RuntimeError(f"{vid}: script changed during alignment. Run the voice step again.")
            second_pass(script, lang, todo)
            check.write_timing(d / "timing.json", timing)
            if old:
                prune_clips(ROOT / "public/audio" / vid, {c["file"] for row in timing.values() for c in row},
                            (c["file"] for row in old.values() for c in row))
            print(f"{vid}: {new} line(s) transcribed")
            if script.get("recording"):
                check.table(vid)
            report(vid, script, timing)


if __name__ == "__main__":
    from inputs import voice_files
    with voice_files(check.expand(sys.argv[1:]) if sys.argv[1:] else []):
        main()
