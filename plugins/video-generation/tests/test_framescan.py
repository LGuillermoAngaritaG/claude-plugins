"""Real-media parity tests. Run .venv/bin/python -B tests/test_framescan.py."""
import contextlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import zlib
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
WS = ROOT / "workspace" if (ROOT / "workspace/scripts").exists() else ROOT
sys.path.insert(0, str(WS / "scripts"))

import numpy as np

import framescan
import qc


class Guards(unittest.TestCase):
    def test_grid_stream_is_bounded_and_complete(self):
        for data in [b"z" * 9000, bytes(range(256)) * 60]:
            with patch.object(framescan, "CHUNK", 73):
                out = io.BytesIO()
                framescan.write_grids(out, data)
                encoded = out.getvalue()
                self.assertEqual(zlib.decompress(encoded), data)
                self.assertEqual(framescan.read_grids(io.BytesIO(encoded), len(data)), data)
                for bad, length in [(encoded[:-1], len(data)), (encoded, len(data) - 1),
                                    (encoded, len(data) + 1), (encoded + b"!", len(data))]:
                    with self.assertRaises(framescan.Incompatible):
                        framescan.read_grids(io.BytesIO(bad), length)

    def test_oversize_grid_uses_bounded_streaming_scan(self):
        stats = {}
        self.assertIsNone(framescan.Picture.prepare(Path("oversize"), None, 1920, 1080, 100000, 5184, [], stats))
        self.assertEqual(stats["reason"], "outside grid size limits")

    def test_weak_grid_motion_guides_the_search_but_cannot_certify_a_reset(self):
        grids = np.full((810, 100), 80, dtype=np.uint8)
        grids[421:, :10] += 1  # 0.10 average in the thumbnail
        self.assertEqual(framescan.shoulder(grids, 400, 810, False, False), 424)
        self.assertEqual(framescan.shoulder(grids, 0, 450, True, False), 418)
        self.assertFalse(framescan.reset([0, 0.10], [80, 80], False))
        grids[:, :] = 10
        grids[421:, :10] += 1
        self.assertEqual(framescan.shoulder(grids, 400, 810, False, True), 700)

    def test_reset_needs_adjacent_motion_and_a_nonblack_portrait_frame(self):
        # The first point may follow a gap in signalstats input.
        self.assertFalse(framescan.reset([20, 0.01], [40, 50], False))
        self.assertFalse(framescan.reset([0, 0.07], [40, 50], False))
        self.assertFalse(framescan.reset([0, 0.5], [45, 22], True))
        self.assertTrue(framescan.reset([0, 0.5], [45, 40], True))

    def test_prior_freeze_must_be_disjoint(self):
        closed = "freeze_start: 5\nfreeze_end: 11"
        self.assertFalse(framescan.outside(closed, 180, 200, 450))
        self.assertFalse(framescan.outside(closed, 20, 150, 450))
        self.assertTrue(framescan.outside(closed, 20, 100, 450))
        self.assertTrue(framescan.outside(closed, 350, 400, 450))
        self.assertFalse(framescan.outside("freeze_start: 5", 350, 400, 450))
        for bad in ("freeze_start: 11\nfreeze_end: 5", "black_end: 5\nblack_start: 7",
                    closed + "\nfreeze_start: 8", "freeze_start: 7\nfreeze_start: 8\nfreeze_end: 11",
                    "freeze_start: 7\nblack_end: 8", "freeze_start: -1", "freeze_start: 18"):
            self.assertFalse(framescan.outside(bad, 0, 20, 450), bad)

    def test_unsupported_scanner_explains_the_full_pass(self):
        stats = {}
        with patch.object(framescan, "stamp", return_value="master"), \
             patch.object(subprocess, "check_output", return_value=b"ffmpeg version 8.0.4\n"):
            self.assertIsNone(framescan.Picture.prepare(Path("master"), None, 96, 160, 390, 40, [], stats))
        self.assertEqual(stats.get("reason"), "unverified FFmpeg version")


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "needs FFmpeg")
class Parity(unittest.TestCase):
    video = "demo/01-test"
    motion = "80+mod(N,60)"

    def setUp(self):
        try:
            import av
        except ImportError:
            self.skipTest("needs PyAV")
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.object(qc, "ROOT", self.root))
        self.enterContext(contextlib.chdir(self.root))
        self.part = self.root / "videos/demo/parts/01-test.mp4"
        self.part.parent.mkdir(parents=True)
        self.db = self.root / "measurements.bin"
        directory = self.root / "src/videos" / self.video
        directory.mkdir(parents=True)
        script = dict(type="sketch", pace=[0, 0, 0], scenes=[dict(id="hook", hold=13)])
        (directory / "script.json").write_text(json.dumps(script))
        (directory / "timing.json").write_text('{"hook":[]}')
        self.generations = {}

    def make(self, expr, sound="", pix="tv", *, bframes=0, seconds=13):
        key = expr, sound, pix, bframes, seconds
        if key not in self.generations:
            dst = self.root / f"{len(self.generations)}.mp4"
            video = f"color=c=gray:s=96x160:r=30:d={seconds},geq=lum='{expr}':cb=128:cr=128"
            audio = f"sine=f=1000:r=48000:d={seconds},volume=5.1dB" + sound
            subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-f", "lavfi", "-i", video,
                            "-f", "lavfi", "-i", audio, "-c:v", "libx264", "-threads", "1",
                            "-g", "30", "-sc_threshold", "0", "-bf", str(bframes), "-b_strategy", "0", "-qp", "12",
                            "-pix_fmt", "yuv420p", "-color_range", pix, "-color_primaries", "bt709",
                            "-colorspace", "bt709", "-color_trc", "iec61966-2-1", "-c:a", "aac", dst], check=True)
            self.generations[key] = dst
        shutil.copyfile(self.generations[key], self.part)

    def result(self, keep=False, **options):
        figures = self.root / "out/flicker/demo"
        if not keep:
            for image in figures.glob("*.jpg"):
                image.unlink()
        with contextlib.redirect_stdout(io.StringIO()) as report:
            status = qc.qc(self.video, **options)
        return status, report.getvalue(), {p.name: p.read_bytes() for p in figures.glob("*.jpg")}

    def compare(self):
        self.stats = {}
        fast = self.result(cache=self.db, stats=self.stats)
        full = self.result()
        self.assertEqual(fast[:2], full[:2])
        self.assertEqual(fast[2].keys(), full[2].keys())
        for name, content in fast[2].items():
            self.assertTrue(content == full[2][name], name)
        return fast

    def decoded(self):
        with self.db.open("rb") as f:
            return json.loads(f.readline())["decoded"]

    def prime(self, original, **opts):
        self.make(original, **opts)
        self.result(cache=self.db, refresh=True)
        if not self.db.exists():
            if not subprocess.check_output(["ffmpeg", "-version"]).startswith(b"ffmpeg version 8.1"):
                self.skipTest("cache requires a supported FFmpeg build")
            self.fail("expected evidence for the valid master")
        self.assertEqual(self.decoded(), 390)

    def test_motion_and_flicker_carry_state_across_edits(self):
        self.prime(f"if(eq(N,119),200,{self.motion})")
        self.make(f"if(eq(N,119)+eq(N,121)+eq(N,123),200,{self.motion})")
        status, report, strips = self.compare()
        self.assertIn("flicker from", report)
        self.assertGreater(status, 0)
        self.assertTrue(strips)
        self.assertLess(self.decoded(), 100)
        # Slow span grows past three seconds only after the edited group.
        self.prime(f"if(between(N,68,149),125,{self.motion})")
        self.make(f"if(between(N,68,171),125,{self.motion})")
        _, report, _ = self.compare()
        self.assertIn("almost nothing moves", report)
        self.assertLess(self.decoded(), 390)

    def test_strips_require_the_same_packets_crop_and_intact_image(self):
        flashes = f"if(eq(N,119)+eq(N,121)+eq(N,123),200,{self.motion})"
        self.prime(flashes, bframes=2)
        stats = {}
        with patch.object(qc, "frames", wraps=qc.frames) as extract:
            result = self.result(cache=self.db, keep=True, stats=stats)
            self.assertTrue(result[2])
            self.assertEqual(stats["strips_reused"], len(result[2]))
            extract.assert_not_called()
            # Damage one JPEG. This must re-extract it, even on a hit for every frame.
            out = next((self.root / "out/flicker/demo").glob("*.jpg"))
            out.write_bytes(b"damaged")
            self.assertTrue(self.result(cache=self.db, keep=True) == result)
            self.assertEqual(extract.call_count, 1)
            # Same alert, same timestamp and crop, different source pixels.
            extract.reset_mock()
            self.make(flashes.replace(",200,", ",220,"), bframes=2)
            changed = self.result(cache=self.db, keep=True, stats=stats)
            self.assertTrue(extract.called)
            self.assertFalse(changed[2] == result[2])
            self.assertTrue(changed == self.result())
            self.assertLess(self.decoded(), 390)
            extract.reset_mock()
            refreshed = self.result(cache=self.db, keep=True, refresh=True)
            self.assertTrue(extract.called)
            self.assertTrue(refreshed == changed)
        with patch.object(qc.subprocess, "run"):
            before = out.read_bytes()
            with self.assertRaisesRegex(RuntimeError, "no evidence frames"):
                qc.frames(self.part, 121, (0, 0, 40, 40), out)
            self.assertTrue(out.read_bytes() == before)

    def test_freeze_and_black_cross_boundaries(self):
        for start, before, after, y, finding in [
            (72, 179, 244, 125, "picture frozen"), (110, 119, 132, 16, "black picture"),
        ]:
            with self.subTest(finding=finding):
                self.prime(f"if(between(N,{start},{before}),{y},{self.motion})")
                self.make(f"if(between(N,{start},{after}),{y},{self.motion})")
                _, report, _ = self.compare()
                self.assertIn(finding, report)
                self.assertEqual(self.decoded(), 390)

    def test_b_frames_preserve_prior_native_events_and_all_grid_bytes(self):
        # Both native findings lie outside the edit. Require partial reuse and
        # compare actual grid values as well as the user-visible warnings.
        expr = f"if(between(N,12,36),16,if(between(N,165,360),115,{self.motion}))"
        self.prime(expr, bframes=3)
        self.make(f"if(between(N,92,101),158,{expr})", bframes=3)
        import av
        with av.open(str(self.part)) as media:
            self.assertTrue(media.streams.video[0].codec_context.has_b_frames)
        status, report, _ = self.compare()
        self.assertGreaterEqual(status, 2)
        self.assertIn("black picture", report)
        self.assertIn("picture frozen", report)
        self.assertLess(self.decoded(), 120)
        self.assertEqual(self.stats, dict(frames=390, decoded=self.decoded(), sound_reused=True, reason="verified reuse"))
        clean = self.db.with_suffix(".full")
        self.result(cache=clean, refresh=True)
        def grid(path):
            return zlib.decompress(path.read_bytes().split(b"\n", 1)[1])
        self.assertTrue(grid(clean) == grid(self.db))

    def shifted(self, duration, expr, sound=""):
        script = self.root / "src/videos" / self.video / "script.json"
        body = json.loads(script.read_text())
        body["scenes"][0]["hold"] = duration
        script.write_text(json.dumps(body))
        self.make(expr, sound, bframes=3, seconds=duration)
        if duration != 13:
            saved = self.root / "saved.mp4"
            # Use the actual old packets, not a second encode of similar
            # frames. Timestamps move by two seconds in both clocks.
            import av
            from itertools import islice
            joined = self.root / "joined.mp4"
            with av.open(str(self.part)) as fresh, av.open(str(saved)) as base, av.open(str(joined), "w") as out:
                streams = {s.type: out.add_stream_from_template(s) for s in fresh.streams}
                suffix = islice(base.demux(video=0), 150, 390)
                index = 0
                for p in fresh.demux():
                    if not p.size:
                        continue
                    if p.stream.type == "video":
                        if index >= 150 + (duration - 13) * 30:
                            packet = next(suffix)
                            packet.pts += int((duration - 13) / packet.time_base)
                            packet.dts += int((duration - 13) / packet.time_base)
                            p = packet
                        index += 1
                    p.stream = streams[p.stream.type]
                    out.mux(p)
            joined.replace(self.part)
        status, report, _ = self.compare()
        clean = self.db.with_suffix(".full")
        self.result(cache=clean, refresh=True)
        def grid(path):
            return zlib.decompress(path.read_bytes().split(b"\n", 1)[1])
        self.assertTrue(grid(clean) == grid(self.db))
        return status, report

    def test_luma_guard_resets_the_installed_native_detector(self):
        import re
        import framescan
        # Each half of the clip is under five seconds. Only Y changes.
        # 25/192 lies just above the 0.12 guard. 7/192 is below the
        # detector's own 0.0001 * 256 * 1.5 threshold for 8-bit 4:2:0.
        for width, reset in ((25, True), (7, False)):
            source = (f"nullsrc=s=192x108:r=30:d=9,geq=lum='128+lt(X,{width})*gte(N,135)'"
                      ":cb=128:cr=128")
            filters = "freezedetect=n=0.0001:d=5,signalstats,metadata=print:key=lavfi.signalstats.YDIF"
            log = subprocess.run(["ffmpeg", "-nostdin", "-f", "lavfi", "-i", source, "-vf", filters,
                                  "-f", "null", "-"], capture_output=True, text=True, check=True).stderr
            diffs = [float(x) for x in re.findall(r"lavfi\.signalstats\.YDIF=([\d.]+)", log)]
            self.assertAlmostEqual(max(diffs), width / 192, places=5)
            self.assertEqual(framescan.reset(diffs, [128] * len(diffs), False), reset)
            self.assertEqual("freeze_start:" in log, not reset)

    def test_black_interval_across_shifted_suffix(self):
        script = self.root / "src/videos" / self.video / "script.json"
        original = script.read_bytes()
        for seconds in (11, 15):
            with self.subTest(seconds=seconds):
                script.write_bytes(original)
                # Neither side of this seam is black for the full 0.5s.
                self.prime(f"if(between(N,150,156),16,{self.motion})", bframes=3)
                shutil.copyfile(self.part, self.root / "saved.mp4")
                at = 150 + (seconds - 13) * 30
                expr = f"if(between(N,{at-8},{at-1}),16,{self.motion})"
                _, report = self.shifted(seconds, expr)
                self.assertIn("black picture", report)
                self.assertEqual(self.decoded(), seconds * 30)

    def test_retained_freeze_moves_with_shifted_suffix(self):
        # An existing finding cannot be dropped or keep its old timestamp.
        expr = f"if(between(N,186,360),115,{self.motion})"
        self.prime(expr, bframes=3)
        shutil.copyfile(self.part, self.root / "saved.mp4")
        for duration in (15, 13, 11):
            with self.subTest(duration=duration):
                change = expr if duration == 13 else f"if(between(N,68,160),158,{self.motion})"
                _, report = self.shifted(duration, change)
                self.assertIn(f"picture frozen from {6.2 + duration - 13:.1f} s", report)
                self.assertLess(self.decoded(), 200)
                self.assertFalse(self.stats["sound_reused"])

    def test_changed_duration_requires_identical_shifted_groups_and_new_sound(self):
        # Shift an unequal-period suffix so using a grid at its old offset
        # would be visible even if it looked like ordinary motion.
        original = "80+mod(N,59)"
        self.prime(original, bframes=3)
        saved = self.root / "saved.mp4"
        shutil.copyfile(self.part, saved)
        shifted = f"if(lt(N,120),{original},if(lt(N,210),200-mod(N,45),80+mod(N-60,59)))"
        status, report = self.shifted(15, shifted, ",volume=0:enable='between(t,6,8)'")
        self.assertTrue(status)
        self.assertIn("silence from", report)
        self.assertLess(self.decoded(), 160)
        self.assertFalse(self.stats["sound_reused"])
        self.shifted(13, original)
        self.assertLess(self.decoded(), 100)
        self.assertFalse(self.stats["sound_reused"])
        # A black interval touching the new join must still be measured.
        _, report = self.shifted(15, f"if(between(N,100,136),16,{shifted})")
        self.assertIn("black picture", report)
        self.assertEqual(self.decoded(), 450)
        self.shifted(13, original)
        self.assertEqual(self.decoded(), 390)
        self.assertIn("native", self.stats["reason"])

    def test_same_picture_changed_audio_and_cache_misses(self):
        self.prime(self.motion)
        self.make(self.motion, ",volume=0:enable='between(t,4,6)'")
        _, report, _ = self.compare()
        self.assertIn("silence from", report)
        self.assertEqual(self.decoded(), 0)
        self.assertFalse(self.stats["sound_reused"])
        # Replay the silent interval on a changed picture. A cached measurement
        # must never turn a failing soundtrack into a pass.
        self.make(f"if(between(N,120,123),210,{self.motion})", ",volume=0:enable='between(t,4,6)'")
        status, again, _ = self.compare()
        self.assertTrue(status)
        self.assertIn("silence from", again)
        self.assertTrue(self.stats["sound_reused"])
        with patch.object(framescan, "audio_key", return_value=None):
            self.compare()
            self.assertFalse(self.stats["sound_reused"])
        data = self.db.read_bytes()
        for broken in [data[:100], data[:-4], data[:300] + b"x" + data[301:], b"{}"]:
            self.db.write_bytes(broken)
            self.compare()
            self.assertEqual(self.decoded(), 390)
        self.make(self.motion, pix="pc")
        with patch.object(framescan.Picture, "_reuse", side_effect=AssertionError("unsupported color range")):
            self.compare()
        self.assertEqual(self.stats, dict(frames=390, decoded=390, reason="picture format"))

    def test_sound_reuse_checks_the_current_thresholds_and_metadata(self):
        self.prime(self.motion)
        self.make(f"if(between(N,120,123),210,{self.motion})")
        with patch.object(qc, "TARGET", -8.0):
            status, current, _ = self.compare()
            self.assertTrue(status)
            self.assertIn("loudness", current)
            self.assertTrue(self.stats["sound_reused"])
        self.make(self.motion, ",volume=-9dB")
        _, changed, _ = self.compare()
        self.assertIn("loudness", changed)
        self.assertFalse(self.stats["sound_reused"])

    def test_measure_while_mastering_checks_full_picture_and_new_audio(self):
        # The grayscale frames and native events may be prepared before
        # mastering finishes. The master itself still owns levels and strips.
        scratch = self.root / "provisional.bin"
        video = f"if(lt(N,163),16,if(eq(N,257),233,{self.motion}))"
        self.make(video, bframes=2)
        qc.measure(self.part, scratch)
        self.assertTrue(scratch.exists())
        with scratch.open("rb") as f:
            header = json.loads(f.readline())
        self.assertIsNone(header["audio"])
        self.assertFalse(header["levels"])
        self.assertFalse(header["strips"])
        self.make(video, ",volume=0:enable='between(t,4,6)'", bframes=2)
        stats = {}
        staged = self.result(cache=self.db, stats=stats, measured=scratch)
        self.assertTrue(stats.get("overlapped"), stats)
        self.assertEqual(stats["decoded"], 390)
        self.assertFalse(stats["sound_reused"])
        self.assertEqual(staged, self.result())
        self.assertIn("silence from", staged[1])
        self.assertIn("black picture", staged[1])
        self.assertIn("picture frozen", staged[1])
        committed = self.root / "master.bin"
        self.result(cache=committed, refresh=True)
        self.assertEqual(self.db.read_bytes(), committed.read_bytes())

    def test_measured_rejects_changed_groups_and_damaged_or_missing_data(self):
        scratch = self.root / "provisional.bin"
        self.make(self.motion, bframes=2)
        qc.measure(self.part, scratch)
        proof = scratch.read_bytes()

        def expect_full():
            stats = {}
            self.assertEqual(self.result(cache=self.db, measured=scratch, stats=stats), self.result())
            self.assertFalse(stats.get("overlapped"))
            self.assertEqual(stats["decoded"], 390)

        for data in (proof[-15:], proof[:-1], proof + b"x"):
            scratch.write_bytes(data)
            expect_full()
        scratch.unlink()
        expect_full()
        scratch.write_bytes(proof)
        # Even an edit tiny enough to splice is disallowed in a provisional scan.
        self.make(f"if(eq(N,129),230,{self.motion})", bframes=2)
        expect_full()
        self.make(self.motion, pix="pc")
        expect_full()
        scratch.unlink()
        qc.measure(self.part, scratch)
        self.assertFalse(scratch.exists())
    def test_multiple_groups_and_force(self):
        self.prime(self.motion)
        self.make(f"if(between(N,0,4)+between(N,384,389),180,{self.motion})")
        self.compare()
        self.assertLess(self.decoded(), 120)
        self.result(cache=self.db, refresh=True)
        self.assertEqual(self.decoded(), 390)
        self.assertTrue(qc.can_seek(self.part, dict(avg_frame_rate="30/1", r_frame_rate="30/1", start_time="0")))
        for rate, start in [("24/1", 0), ("30/1", 0.25)]:
            self.assertFalse(qc.can_seek(self.part, dict(avg_frame_rate=rate, r_frame_rate="30/1", start_time=start)))


if __name__ == "__main__":
    unittest.main()
