#!/usr/bin/env python3
"""Local narration: Phonon in English, Kokoro in Spanish.

For each src/videos/<series>/<id>/script.json, writes one wav per narration line to
public/audio/<series>/<id>/ and the line durations to timing.json beside the script.
English is read by Phonon 31M (Gradium, Apache 2.0), on the GPU of the Mac. A script.json with "lang": "es" is
read by Kokoro: the Spanish Phonon models may not be used commercially. "voice" picks another voice for one video:
a Phonon voice name ("Preston"), our own Phonon voice (voices/<Name>.safetensors, a Gradium Studio "Download for
Phonon" file, used as "<Name>"), a Kokoro voice ("am_fenrir"), which keeps that video on Kokoro, or a Speechify
voice ("speechify:<id>", English or Spanish, read by the Speechify API with the key in the env var SPEECHIFY_API_KEY;
the ids are listed by GET https://api.speechify.ai/v1/voices), or a Libra voice ("libra:bob", or "libra:bob:warm" with
a style; `libra-tts --list` names them), read on the Metal GPU, English or Spanish. "speed" sets the pace (0.95 is a little slower).
A script with "recording" is not spoken here: its voice is a recorded file, cut into lines by scripts/align.py.
Usage: tts.py <series | series/id> [...]   (a bare series means all its videos; one video also prints its timing)
       tts.py --hear "some text" [voice]   reads it with Phonon (or the voice) to out/voice/hear.wav and prints what Whisper heard
       tts.py --say "some text"         prints the Kokoro phonemes (the podcasts), to check how a name will be said
       tts.py --say-es "un texto"       the same for the Spanish voice
       tts.py --phonemes <series/id>    what the voice reads, line by line: the text Phonon reads (numbers as words),
                                        or the phonemes of a Kokoro video
       tts.py --phonemes <episode.md> [es]   the Kokoro phonemes of every turn of a podcast script
"""
import functools
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import soundfile as sf

import voice_http
import check  # scripts/check.py: the timing rules

ROOT = Path(__file__).resolve().parent.parent
# The Kokoro install of the two-host-podcast skill (its scripts/install.sh), shared by videos and podcasts.
MODELS = Path.home() / ".local/share/two-host-podcast/models"
PHONON = "hf://gradium/phonon-31m-en"  # downloaded on first use; its voices are listed at huggingface.co/gradium/phonon-voices
LIBRA = "git+https://github.com/ekambrar100/Libra-TTS@2642632179db91866041ba1a90d0988705217a09"  # the tested commit; Apache 2.0
SPEECHIFY = "https://api.speechify.ai/v1/audio/speech"
VOICE, SPEED = "Hadley", 1.0
# The "lang" of a script.json: its Kokoro phonemizer and its voice. Spanish is the preset of the podcasts.
LANGS = {"en": ("en-us", VOICE), "es": ("es-419", "ef_dora")}

# The phonemizer gets these names wrong, so the phonemes are patched before synthesis.
FIX = {
    "nˈeɪviɚ": "nˈævieɪ",  # Navier
    "bˈɜːnaʊli": "bɚnˈuːli",  # Bernoulli
    "ˈoʊliz": "ˈoʊlɪs",  # Coriolis
    "stɹˈaʊhəl": "stɹˈuːhɑːl",  # Strouhal
    "vˈɑːluːt": "vəlˈuːt",  # volute
    "ɹˈeɪŋɡənz": "ɹˈaɪnɡænz",  # Rheingans
}

# Libra gets no phonemes, so these names are respelled for it.
LIBRA_SAYS = {"Chord Changes": "Cord Changes", "JETBREAK": "Jet Break", "Typst": "Typsed"}


def load(vid: str) -> tuple[dict, str]:
    """A script and its language."""
    script = json.loads((ROOT / "src/videos" / vid / "script.json").read_text())
    lang = script.get("lang", "en")
    if lang not in LANGS:
        sys.exit(f'{vid}: "lang" is "{lang}", but the voice step only knows {", ".join(LANGS)}')
    return script, lang


@functools.cache
def kokoro():
    from kokoro_onnx import Kokoro

    return Kokoro(str(MODELS / "kokoro-v1.0.onnx"), str(MODELS / "voices-v1.0.bin"))


@functools.cache
def phonon():
    from inputs import speech_slot
    speech_slot()
    import ptts

    # The GPU (Metal) runs only the unquantized weights; a Mac without it runs them on the CPU.
    tts = ptts.TTS(PHONON, quant="f32", lang="en")
    for f in sorted((ROOT / "voices").glob("*.safetensors")):
        tts.add_voice(f.stem, str(f))
    return tts


@functools.cache
def libra():
    from inputs import speech_slot
    speech_slot()
    try:
        import mlx.core as mx
        from libra_tts import LibraTTS
    except ImportError:
        sys.exit(f'a libra: voice needs: uv pip install --python .venv/bin/python "libra-tts @ {LIBRA}"')
    # Metal or nothing: Libra alone would fall back to the CPU without a word.
    if not mx.metal.is_available() or mx.default_device().type != mx.DeviceType.gpu:
        sys.exit("a libra: voice runs on the Metal GPU, and MLX does not see it")
    return LibraTTS(backend="mlx")


def on_kokoro(voice: str, lang: str) -> bool:
    """Kokoro voices are named like af_heart; Phonon voice names have no underscore. Speechify and Libra read both languages."""
    return not voice.startswith(("speechify:", "libra:")) and (lang != "en" or "_" in voice)


def read(text: str, voice: str, speed: float, lang: str = "en", seed: int = 0) -> tuple[np.ndarray, int]:
    """One line by Phonon, Speechify or Libra, with the silence around it cut to Kokoro's (0.05 s before, 0.1 s after), so
    the pace of a video does not change with the voice. `seed` is another take of the same line, Libra only."""
    if voice.startswith("speechify:"):
        a, sr = speechify(text, voice.removeprefix("speechify:"), speed, lang)
        return trim(a, sr), sr
    if voice.startswith("libra:"):
        name, _, style = voice.removeprefix("libra:").partition(":")
        tts = libra()
        a = trim(unstray(trim(tts.synthesize(respell(text), voice=name, lang=lang, style=style or None, seed=seed), tts.sample_rate), tts.sample_rate), tts.sample_rate)
        return tempo(a, tts.sample_rate, speed), tts.sample_rate
    tts = phonon()
    # ponytail: "duration_delta" is the model's own pace condition, not documented; this mapping was fitted on three
    # lines (0.95 reads about 6% longer, 1.1 about 10% shorter, each line within 5%).
    tts.set_conditions({"duration_delta": round(1.3 * (1 / speed - 1), 3)})
    return trim(tts.synth(text, voice=voice), tts.sample_rate), tts.sample_rate


def speechify(text: str, voice: str, speed: float, lang: str) -> tuple[np.ndarray, int]:
    """One line by the Speechify API. It has no speed field, so the pace is an SSML prosody rate."""
    import base64
    import io
    import urllib.error
    import urllib.request
    from xml.sax.saxutils import escape

    if os.getenv("VIDEO_OFFLINE") == "1":
        sys.exit("Speechify: a take is missing. Offline mode prohibits cloud speech.")
    key = os.environ.get("SPEECHIFY_API_KEY") or sys.exit("a speechify: voice needs the env var SPEECHIFY_API_KEY")
    ssml = f'<speak><prosody rate="{round((speed - 1) * 100):+d}%">{escape(text)}</prosody></speak>'
    body = {"input": ssml, "voice_id": voice, "audio_format": "wav", "model": "simba-3.5"}
    if lang != "en":
        body["language"] = "es-MX"
    r = urllib.request.Request(
        SPEECHIFY, json.dumps(body).encode(), {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    )
    try:
        with voice_http.request(r, "Speechify", 120) as res:
            audio = base64.b64decode(json.load(res)["audio_data"])
    except urllib.error.HTTPError as e:
        sys.exit(f"Speechify said {e.code}: {e.read().decode()[:400]}")
    return sf.read(io.BytesIO(audio), dtype="float32")


def tempo(a: np.ndarray, sr: int, speed: float) -> np.ndarray:
    """The same voice at another pace, its pitch kept: Libra has no speed of its own."""
    if speed == 1:
        return a
    raw = ["-f", "f32le", "-ar", str(sr), "-ac", "1"]
    cmd = ["ffmpeg", "-v", "error", *raw, "-i", "-", "-af", f"atempo={speed}", *raw, "-"]
    return np.frombuffer(subprocess.run(cmd, input=a.astype("<f4").tobytes(), stdout=subprocess.PIPE, check=True).stdout, "<f4")


def respell(text: str) -> str:
    """What Libra reads: names it says wrong, spelled as they sound. The script keeps the real name for the subtitles."""
    for name, sound in LIBRA_SAYS.items():
        text = text.replace(name, sound)
    return text


def unstray(a: np.ndarray, sr: int) -> np.ndarray:
    """Libra sometimes starts one more sound after the last word and is cut off in it. That sound stands alone after
    a silence and has no quiet tail, as a real last word has; the speech check does not hear it."""
    h = sr // 100
    db = 20 * np.log10(np.sqrt((a[len(a) % h :].reshape(-1, h) ** 2).mean(1)) + 1e-9)
    quiet = db < np.percentile(db, 95) - 45
    if quiet[-3:].all():
        return a
    for i in range(len(quiet) - 12, max(0, len(quiet) - 60), -1):
        if quiet[i : i + 12].all():
            return a[: len(a) % h + (i + 1) * h]
    return a


def trim(a: np.ndarray, sr: int) -> np.ndarray:
    loud = np.flatnonzero(np.abs(a) > 0.005)
    return a[max(0, loud[0] - int(0.05 * sr)) : loud[-1] + int(0.1 * sr)] if len(loud) else a


def spoken(kokoro, line: str, lang: str) -> str:
    """The phonemes of a line. The fixes are English names, so they are for English only."""
    line = " ".join(__import__("re").sub(r"<[^<>]*>", " ", line).split())  # voice tags are for the Google voice only
    phonemes = kokoro.tokenizer.phonemize(line, LANGS[lang][0])
    for wrong, right in FIX.items() if lang == "en" else ():
        phonemes = phonemes.replace(wrong, right)
    return phonemes


def phonon_text(line: str) -> str:
    """What Phonon reads: the line without voice tags, numbers and abbreviations written out."""
    import ptts

    return ptts.normalize(check.plain(line), lang="en")


def keep_takes(video, audio, timing, previous):
    """A speaker migration can replace a hand-picked take under the same filename.
    Save the existing recording and word times before changing the first clip.
    """
    from inputs import content, digest
    clips = {name: content(audio / name) for name in previous
             if name.endswith(".wav") and Path(name).name == name and (audio / name).is_file()}
    if not clips:
        return
    version = content(timing)
    folder = ROOT / "out/voice-backups" / video / digest(version, clips)
    if not folder.is_dir():
        folder.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=folder.parent) as directory:
            staging = Path(directory)
            if version:
                shutil.copyfile(timing, staging / "timing.json")
            for name in clips:
                shutil.copyfile(audio / name, staging / name)
            staging.rename(folder)
    if content(folder / "timing.json") != version or any(content(folder / name) != key for name, key in clips.items()):
        raise RuntimeError(f"{video}: cannot verify the original voice files in {folder}. Leaving takes unchanged.")
    print(f"{video}: backed up narration in {folder.relative_to(ROOT)}")


def main() -> None:
    videos = ROOT / "src/videos"
    mode = sys.argv[1] if sys.argv[1:2] and sys.argv[1].startswith("--") else None
    if not sys.argv[2 if mode else 1 :] or mode not in (None, "--hear", "--say", "--say-es", "--phonemes"):
        sys.exit(__doc__)
    if mode == "--hear":
        import align  # scripts/align.py: Whisper

        dst = ROOT / "out/voice/hear.wav"
        dst.parent.mkdir(parents=True, exist_ok=True)
        sf.write(dst, *read(check.plain(sys.argv[2]), (sys.argv[3:4] or [VOICE])[0], SPEED))
        print(f"reads: {phonon_text(sys.argv[2])}\nheard: {' '.join(w for w, _, _ in align.heard(dst, 'en', big=True)).strip()}\n{dst}")
        return
    if mode in ("--say", "--say-es"):
        print(kokoro().tokenizer.phonemize(" ".join(sys.argv[2:]), "en-us" if mode == "--say" else "es-419"))
        return
    if mode == "--phonemes" and sys.argv[2].endswith(".md"):  # a podcast script: one `**HOST_A:** text` per line
        lang = "es-419" if sys.argv[3:4] == ["es"] else "en-us"
        for n, line in enumerate(Path(sys.argv[2]).read_text().splitlines(), 1):
            if line.startswith("**HOST_"):
                print(f"{n}: {line}\n    {kokoro().tokenizer.phonemize(line.split(':**', 1)[1], lang)}")
        return
    if mode == "--phonemes":
        script, lang = load(sys.argv[2])
        k = on_kokoro(script.get("voice", LANGS[lang][1]), lang)
        for scene in script["scenes"]:
            for i, line in enumerate(scene["lines"]):
                print(f"{scene['id']} {i}: {line}\n    {spoken(kokoro(), line, lang) if k else phonon_text(line)}")
        return
    ids = check.expand(sys.argv[1:])
    for vid in ids:
        script, lang = load(vid)
        if script.get("recording"):
            print(f"{vid}: voice from {script['recording']}, cut by scripts/align.py")
            continue
        out = ROOT / "public/audio" / vid
        out.mkdir(parents=True, exist_ok=True)
        timing, keep = {}, set()
        voice, speed = script.get("voice", LANGS[lang][1]), script.get("speed", SPEED)
        k = on_kokoro(voice, lang)
        old = videos / vid / "timing.json"
        # What scripts/align.py found in a clip (its word times, the speech check) belongs to the clip: a clip that is not spoken again keeps it.
        found = {c["file"]: {k: c[k] for k in ("words", "missed", "heard", "seed", "audioHash", "speechLang", "speakerHash") if k in c} for clips in (json.loads(old.read_text()) if old.exists() else {}).values() for c in clips}
        # Plan all names first. Moving a line must not consume a take still used at its old position.
        planned = []
        for scene in script["scenes"]:
            timing[scene["id"]] = []
            for i, line in enumerate(scene["lines"]):
                text = check.plain(line)
                said = spoken(kokoro(), line, lang) if k else PHONON + (respell(text) if voice.startswith("libra:") else text)
                digest = hashlib.sha1(f"{voice}{speed}{said}".encode()).hexdigest()[:8]
                dst = out / f"{scene['id']}-{i}-{digest}.wav"
                planned.append((scene["id"], text, said, digest, dst))
                keep.add(dst.name)

        # Older clip names include voice and speed but not the language or custom model bytes.
        # In an unmarked legacy timeline only English is implicit. Never infer
        # the old language from a new request, or reuse an unidentified custom voice.
        from inputs import content, digest as fingerprint, prune_clips, read as read_json, save
        mark = ROOT / "out/build/speakers" / f"{vid}.json"
        custom = ROOT / "voices" / f"{voice}.safetensors"
        speaker = [voice, lang, content(custom) if custom.parent == ROOT / "voices" else None]
        speaker_hash = fingerprint(speaker)
        # The timing travels with a take even when out/ is discarded. The separate marker
        # also protects an interrupted replacement where the timing was not written yet.
        recorded = read_json(mark)
        def wrong_speaker(c):
            if "speakerHash" in c:
                return c["speakerHash"] != speaker_hash
            return c.get("speechLang", "en") != lang or (speaker[2] is not None and recorded != speaker)
        changed = (mark.exists() and recorded != speaker) or any(map(wrong_speaker, found.values()))
        # A matching filename alone doesn't identify a language or a custom
        # speaker. This happens after an interrupted build or lost timing.json.
        orphans = {name for name in keep - found.keys() if (out / name).is_file()}
        if orphans or changed:
            keep_takes(vid, out, old, found.keys() | orphans)
        if changed:
            # Until all replacements succeed, neither the old nor the new speaker owns the directory.
            # On cancellation even switching back to the old language must regenerate mixed takes.
            save(mark, {"pending": speaker})
        free = {}
        for name, previous in found.items():
            if (name in keep or not name.endswith(".wav") or not (out / name).is_file() or "words" not in previous
                    or previous.get("audioHash") and previous["audioHash"] != content(out / name)):
                continue
            key = (name.rsplit("-", 1)[-1][:-4], tuple(w[0] for w in previous["words"]))
            free.setdefault(key, []).append(name)
        for sid, text, said, digest, dst in planned:
            previous = found.get(dst.name, {})
            # An explicitly deleted file is a request for a fresh take. Never satisfy it by moving another line.
            if changed or dst.name in orphans or not dst.exists():
                spare = free.get((digest, tuple(text.split())))
                tmp = dst.with_suffix(f".{os.getpid()}.tmp")
                try:
                    if not changed and dst.name not in found and spare:
                        source = spare.pop()
                        shutil.copyfile(out / source, tmp)
                        previous = found[source]
                    else:
                        # Same named Libra line, but a legacy timeline may not
                        # prove its language. Regenerate using the selected seed
                        # and verify the new audio independently.
                        legacy = voice.startswith("libra:") and "speakerHash" not in previous
                        seed = previous.get("seed", 0) if not changed or legacy else 0
                        data = (kokoro().create(said, voice=voice, speed=speed, is_phonemes=True) if k
                                else read(text, voice, speed, lang, seed))
                        sf.write(tmp, *data, format="WAV")
                        previous = {"seed": seed} if seed else {}
                    tmp.replace(dst)
                finally:
                    tmp.unlink(missing_ok=True)
            if "words" in previous and [w[0] for w in previous["words"]] != text.split():
                previous = {key: v for key, v in previous.items() if key == "seed"}
            timing[sid].append({"file": dst.name, "dur": round(sf.info(dst).duration, 3), **previous, "speakerHash": speaker_hash})
        check.write_timing(old, timing)
        save(mark, speaker)
        prune_clips(out, keep, found)
        if len(ids) == 1:
            check.table(vid)
        else:
            total = sum(c["dur"] for clips in timing.values() for c in clips)
            print(f"{vid}: {total:.0f}s of narration")


if __name__ == "__main__":
    from inputs import voice_files
    with voice_files(check.expand(sys.argv[1:]) if sys.argv[1:] and not sys.argv[1].startswith("--") else []):
        main()
    # The speech runtime sometimes aborts while Python shuts down, after all the work is done.
    # Leaving at once keeps that from failing the build.
    sys.stdout.flush()
    os._exit(0)
