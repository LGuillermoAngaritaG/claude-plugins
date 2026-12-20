"""Offline proofs for uniform shifts and a newly mixed, complete soundtrack."""
import contextlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
WS = ROOT / "workspace" if (ROOT / "workspace/scripts").exists() else ROOT
sys.path.insert(0, str(WS / "scripts"))
import edits
import retime
import splice


class Narration(unittest.TestCase):
    def setUp(self):
        work = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(contextlib.chdir(work))
        self.enterContext(patch.dict(os.environ, VIDEO_SCORE="1", VIDEO_RETIME="1", VIDEO_ALL_AUDIO="0",
                                     VIDEO_SCENE_IDR="1"))
        self.video = "exam/01-one"
        self.folder = Path("src/videos", self.video)
        self.audio = Path("public/audio", self.video)
        self.folder.mkdir(parents=True)
        self.audio.mkdir(parents=True)
        self.ids = ["hook", "q1", "end"]
        self.script = dict(voice="libra:test", scenes=[dict(id=s, lines=[s]) for s in self.ids])
        self.data = {s: [dict(file=s + ".wav", dur=1)] for s in self.ids}
        for s in self.ids:
            (self.audio / (s + ".wav")).write_bytes(b"fixture")
        (self.folder / "index.tsx").write_text("")
        shutil.copyfile(WS / "src/kit.tsx", "src/kit.tsx")
        self.files = ["src/kit.tsx"] + [str(self.folder / f) for f in ("index.tsx", "script.json", "timing.json")]
        self.save()

    def save(self):
        (self.folder / "script.json").write_text(json.dumps(self.script))
        (self.folder / "timing.json").write_text(json.dumps(self.data))

    def manifest(self):
        self.save()
        start = 0
        timeline = []
        for s in self.ids:
            n = round((1.1 + self.data[s][0]["dur"]) * 30)
            timeline.append([s, start, start + n])
            start += n
        return dict(total=start, narration=retime.narration_inputs(self.video, self.files, timeline))

    def test_one_line_and_its_take_may_change(self):
        old = self.manifest()
        self.data["q1"][0]["dur"] = 1.4
        self.script["scenes"][1]["lines"][0] = "Longer."
        (self.audio / "q1.wav").write_bytes(b"regenerated")
        new = self.manifest()
        self.assertIsNone(retime.narration_change(old, new))  # no complete soundtrack proof
        old["narration"]["audited"] = True
        self.assertEqual(retime.narration_change(old, new), ("q1", 63, 126, 138))
        new["narration"]["audited"] = True
        self.assertEqual(retime.narration_change(new, old), ("q1", 63, 138, 126))
        new["narration"]["signatures"][-1][1] += 1
        self.assertIsNone(retime.narration_change(old, new))
        self.script["pace"] = [0, 0, 0]
        self.assertIsNone(retime.narration_change(old, self.manifest()))
        del self.script["pace"]
        (self.folder / "index.tsx").write_text("// code changed")
        self.assertIsNone(retime.narration_change(old, self.manifest()))
        (self.folder / "index.tsx").write_text("")
        self.assertIsNotNone(retime.narration_change(old, self.manifest()))
        (self.audio / "end.wav").write_bytes(b"other take")
        self.assertIsNone(retime.narration_change(old, self.manifest()))

    def test_narration_requires_scene_local_slot_only_imports(self):
        if not shutil.which("node") or subprocess.run(
                ["node", "-e", "require.resolve('@babel/traverse')"], cwd=WS / "scripts", capture_output=True).returncode:
            self.skipTest("install the workspace node dependencies")
        src = """import React from 'react';
import script from './script.json';
import timing from './timing.json';
const Hook = () => <div>Hello</div>;
const Q = () => <span>Question</span>;
const End = () => <div>Done</div>;
export const lesson = {id: '01-one', script, timing, scenes: {hook: Hook, q1: Q, end: End}};"""

        def eligible(code):
            (self.folder / "index.tsx").write_text(code)
            result = subprocess.run(["node", WS / "scripts/edits.mjs"], input=json.dumps(dict(video=self.video, files=self.files)),
                                    text=True, check=True, capture_output=True)
            return bool((json.loads(result.stdout) or {}).get("narration"))

        self.assertTrue(eligible(src))
        for bad in ("const t = timing.hook[0].dur;", "const n = script.scenes.length;",
                    "import {useVideoConfig} from 'remotion';", "import json from './timing.json';",
                    "import Audio from '@remotion/media';", "const x = React.useContext;",
                    "const a = <audio/>;", "const a = <img {...x}/>;", "const x = Math.random();",
                    "const x = 'url(/audio/a.wav)';", "const a = <div ref={x}/>;",
                    "const t = globalThis.location;", "const t = eval('timing');"):
            with self.subTest(bad=bad):
                self.assertFalse(eligible(bad + "\n" + src))
        Path("src/kit.tsx").write_text("// other kit")
        self.assertFalse(eligible(src))

    @staticmethod
    def movie(name, frames, total, hz, cuts=None, freeze=None):
        def ff(*args):
            subprocess.run(["ffmpeg", "-y", "-nostdin", "-loglevel", "error", *map(str, args)], check=True)
        # Same two packets of initial delay as the render adapter.
        ff("-f", "lavfi", "-i", f"sine=f={hz}:r=48000", "-af", f"atrim=end_sample={total*1600 + 1024}",
           "-ac", 2, "-c:a", "aac", "-f", "adts", "new.aac")
        options = ["-g", 30] if cuts is None else []
        if cuts:
            options = ["-force_key_frames", ",".join(str(n / 30) for n in cuts), "-forced-idr", 1]
        source = "testsrc2=s=192x108:r=30"
        if freeze:
            a, b = freeze
            source = (f"nullsrc=s=192x108:r=30,geq=lum='if(between(N,{a},{b}),128,100+mod(N,9)*5)'"
                      ":cb=128:cr=128")
            options.extend(["-qp", "4"])
        ff("-f", "lavfi", "-i", source, "-frames:v", frames, "-an", "-c:v", "libx264",
           "-pix_fmt", "yuv420p", "-color_range", "tv", "-color_primaries", "bt709", "-colorspace", "bt709",
           "-color_trc", "iec61966-2-1", "-threads", 1, "-bf", 3 if freeze else 2, *options, "-sc_threshold", 0,
           "-video_track_timescale", 90000, "picture.mp4")
        ff("-i", "picture.mp4", "-itsoffset", "-42667us", "-i", "new.aac", "-c", "copy",
           "-video_track_timescale", 90000, "-movie_timescale", 48000, name)
        return Path(name)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe") and importlib.util.find_spec("av"),
                         "requires FFmpeg and PyAV")
    def test_shifted_b_frames_and_entire_new_track(self):
        import av

        movie = self.movie
        def video(path):
            with av.open(str(path)) as c:
                return [(p.pts, p.dts, bytes(p)) for p in c.demux(video=0) if p.size]

        raw = movie("source.mp4", 120, 120, 300)
        src = video(raw)
        self.assertTrue(any(x != y for x, y, _ in src))
        for duration in (17, 30, 49):
            total = 90 + duration
            patch = movie("new.mp4", duration, total, 800)
            target = Path("done.mp4")
            target.unlink(missing_ok=True)
            with self.subTest(duration=duration):
                retime.shift_picture(raw, patch, target, 30, 60, 30 + duration, 120, total)
                change = (duration - 30) * 3000
                mid = [(t + 90000, d + 90000, p) for t, d, p in video(patch)]
                suffix = [(t + change, d + change, p) for t, d, p in src[60:]]
                self.assertEqual(video(target), src[:30] + mid + suffix)
                self.assertEqual(splice.audio_key(patch), splice.audio_key(target))
                self.assertNotEqual(splice.audio_key(raw), splice.audio_key(target))
        with self.assertRaisesRegex(splice.Incompatible, "boundary"):
            retime.shift_picture(raw, patch, target, 31, 61, 80, 120, 139)
        short = movie("short.mp4", 30, 30, 800)
        with self.assertRaisesRegex(splice.Incompatible, "incomplete new audio"):
            retime.shift_picture(raw, short, target, 30, 60, 60, 120, 120)


    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe") and importlib.util.find_spec("av"),
                         "requires FFmpeg and PyAV")
    def test_shifted_master_compare_grids(self):
        # Landscape, normal x264 keyframe interval, a 55-frame duration
        # change, and no common multiple between the cut and the GOP.
        import io
        import zlib
        import qc
        import stitch
        self.enterContext(patch.object(qc, "ROOT", Path.cwd()))
        part = Path("videos/exam/parts/01-one.mp4")
        part.parent.mkdir(parents=True)
        cache = Path("picture.bin")
        def check(size, path, refresh, recap=None):
            self.script = dict(pace=[0, 0, 0], scenes=[dict(id="hook", hold=(recap or size) / 30)])
            self.data = {"hook": []}
            if recap is not None:
                self.script["scenes"].append(dict(id="recap", hold=(size - recap) / 30))
                self.data["recap"] = []
            self.save()
            stats = {}
            with contextlib.redirect_stdout(io.StringIO()) as log:
                status = qc.qc(self.video, cache=path, refresh=refresh, stats=stats)
            if not path.is_file() and not subprocess.check_output(["ffmpeg", "-version"]).startswith(b"ffmpeg version 8.1"):
                self.skipTest("cache requires a supported FFmpeg build")
            grids = zlib.decompress(path.read_bytes().split(b"\n", 1)[1])
            return stats, (status, log.getvalue(), grids)
        for freeze in (False, True):
            with self.subTest(freeze=freeze):
                # A 4.5 s freeze at the start of the retained suffix
                # becomes 5.1 s with 18 still frames in the new scene.
                raw = self.movie("raw.mp4", 511, 511, 400, cuts=[137, 251],
                                 freeze=(251, 385) if freeze else None)
                scene = self.movie("segment.mp4", 59, 456, 800, cuts=[],
                                   freeze=(41, 58) if freeze else None)
                shifted = Path("shifted.mp4")
                retime.shift_picture(raw, scene, shifted, 137, 251, 196, 511, 456)
                stitch.normalize(raw, ["-c:v", "copy"], part)
                _, baseline = check(511, cache, True)
                self.assertNotIn("picture frozen", baseline[1])
                stitch.normalize(shifted, ["-c:v", "copy"], part)
                stats, current = check(456, cache, False)
                _, clean = check(456, Path("full.bin"), True)
                self.assertTrue(clean == current)
                if freeze:
                    self.assertIn("picture frozen", current[1])
                    self.assertEqual(stats["decoded"], 456)
                else:
                    self.assertLess(stats["decoded"], 456, stats)
                    self.assertFalse(stats["sound_reused"])

        # A retained freeze at EOF can begin on the recap boundary or
        # just one frame earlier. Check both alignments after a shift and undo.
        raw = self.movie("raw.mp4", 511, 511, 400, cuts=[137, 251], freeze=(332, 510))
        scene = self.movie("segment.mp4", 59, 456, 800, cuts=[], freeze=(60, 61))
        shifted = Path("shifted.mp4")
        retime.shift_picture(raw, scene, shifted, 137, 251, 196, 511, 456)
        for offset in (0, 1):
            with self.subTest(before_recap=offset):
                for index, (source, size) in enumerate(((raw, 511), (shifted, 456), (raw, 511))):
                    stitch.normalize(source, ["-c:v", "copy"], part)
                    recap = size - 179 + offset
                    stats, current = check(size, cache, index == 0, recap)
                    _, clean = check(size, Path("full.bin"), True, recap)
                    self.assertEqual("picture frozen" in current[1], bool(offset), current[1])
                    self.assertTrue(clean == current)
                    if index:
                        self.assertLess(stats["decoded"], size, stats)


if __name__ == "__main__":
    unittest.main()
