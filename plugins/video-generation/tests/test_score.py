"""Exact PCM and fallback cases. Run .venv/bin/python -B tests/test_score.py."""
import contextlib
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[1]
WS = ROOT / "workspace" if (ROOT / "workspace/scripts").exists() else ROOT
sys.path.insert(0, str(WS / "scripts"))
import score


class Soundtrack(unittest.TestCase):
    def setUp(self):
        stack = self.enterContext(contextlib.ExitStack())
        self.dir = Path(stack.enter_context(tempfile.TemporaryDirectory())).resolve()
        stack.callback(os.chdir, Path.cwd())
        os.chdir(self.dir)
        self.assets = self.dir / "public"
        (self.assets / "sfx").mkdir(parents=True)

    def wav(self, name, x, rate=48000, kind="PCM_16"):
        f = "sfx/" + name + ".wav"
        sf.write(self.assets / f, np.asarray(x, dtype=np.int16), rate, subtype=kind)
        return f

    def tone(self, name, value=500, frames=1, **opts):
        return self.wav(name, np.full(frames * score.STEP, value), **opts)

    def track(self, clips, total=3, bed=None):
        plan = dict(clips=clips, total=total, bed=bed)
        out = Path("out.wav")
        score.write(plan, self.assets, out)
        a, rate = sf.read(out, dtype="int16", always_2d=True)
        self.assertEqual(rate, 48000)
        self.assertEqual(a.shape, (score.STEP * total, 2))
        return a.reshape(total, score.STEP, 2)

    def test_mono_on_both_channels_resampling_and_scene_end(self):
        data = np.array([0, 32767, 2, -32768, -42] * 201, dtype=np.int16)
        wav = self.wav("voice", data, rate=24000)
        out = self.track([dict(file=wav, at=1, stop=2)])
        self.assertFalse(out[0].any() or out[2].any())
        for c in (0, 1):
            np.testing.assert_array_equal(out[1, :, c], data.repeat(2)[:score.STEP])

    def test_fade_is_timed_from_untruncated_cue_and_skips_whole_frames(self):
        data = np.repeat(np.arange(1, 260) * 333 % 2013, score.STEP)
        wav = self.wav("swish", np.stack([data, -data], axis=1))
        # Straddle our chunk boundary. The last two intended frames are off the timeline.
        a = self.track([dict(file=wav, at=238, n=7, skip=2, volume=.39)], total=243)
        self.assertFalse(a[:238].any())
        for f in range(238, 243):
            v = int(data[(f - 238 + 2) * score.STEP] * (.39 * min(1, (245 - f) / 4)))
            self.assertTrue(np.all(a[f] == np.array([v, -v])))

    def test_loop_phase_and_global_fades_survive_chunk_boundary(self):
        wave = self.wav("bed", np.repeat(np.arange(1, 8) * 300, score.STEP))
        out = self.track([], total=496, bed=dict(file=wave, volume=.25))
        for i in range(len(out)):
            self.assertTrue(np.all(out[i] == int(300 * (1 + i % 7) * (.25 * min(1, i / 30, (496 - i) / 30)))))

    def test_hidden_group_clipping_falls_back_even_when_final_sum_is_safe(self):
        a = self.tone("a", 16500)
        b = self.tone("b", 16500)
        silence = self.tone("silence", 0)
        bed = dict(file=self.tone("under", -300), volume=1)
        clips = [dict(file=silence, at=i) for i in range(1, 10)]
        clips += [dict(file=x, at=45) for x in [a, b]]
        with self.assertRaisesRegex(ValueError, "clipping"):
            self.track(clips, total=100, bed=bed)
        self.assertTrue(np.all(self.track(clips, total=100)[45] == 32767))
        for name in ("a", "b"):
            self.tone(name, -16500)
        self.assertTrue(np.all(self.track(clips, total=100)[45] == -32768))
        bed["file"] = self.tone("opposite", 300)
        with self.assertRaisesRegex(ValueError, "clipping"):
            self.track(clips, total=100, bed=bed)

    def test_coincident_sources_and_unsupported_audio_decline(self):
        f = self.tone("same")
        with self.assertRaisesRegex(ValueError, "coincident"):
            self.track([dict(file=f, at=1), dict(file=f, at=1, volume=.25)])
        two = self.track([dict(file=f, at=0), dict(file=f, at=1)])
        self.assertTrue(np.all(two[:2] == 500))
        for kw in [dict(at=-1), dict(at=2, stop=2), dict(n=0), dict(at=1.5), dict(volume=-.1),
                   dict(volume=float("nan")), dict(volume=2), dict(skip=1),
                   dict(file=self.tone("rate", rate=44100)), dict(file=self.tone("bit", kind="PCM_24")),
                   dict(file="sfx/../" + f), dict(file="outside/tmp.wav")]:
            with self.subTest(kw=kw), self.assertRaises((ValueError, OSError, RuntimeError)):
                self.track([{**dict(file=f, at=1), **kw}])

    def test_concurrent_memory_limit_counts_retained_slices(self):
        a = self.tone("a", frames=481)
        b = self.tone("b")
        with patch.object(score, "MAX_ACTIVE", 481 * score.STEP * 2):
            with self.assertRaisesRegex(ValueError, "too many simultaneous samples"):
                self.track([dict(file=a, at=0), dict(file=b, at=240)], total=482)
            self.track([dict(file=a, at=0, stop=240), dict(file=b, at=240)], total=482)

    def test_big_endian_rifx_must_use_the_browser(self):
        pcm = np.repeat(np.array([16384, -16384], dtype=np.int16), 24)
        name = "sfx/rifx.wav"
        sf.write(self.assets / name, pcm, 48000, subtype="PCM_16", format="WAV", endian="BIG")
        self.assertEqual((self.assets / name).read_bytes()[:4], b"RIFX")
        with self.assertRaisesRegex(ValueError, "unverified format"):
            self.track([dict(file=name, at=0)])

    def test_unverified_music_staging_and_fractional_bed(self):
        self.wav("fraction", [0, 3, 7, 11])
        with self.assertRaisesRegex(ValueError, "fractional"):
            self.track([], bed=dict(file="sfx/fraction.wav", volume=1))
        music = self.assets / "music"
        music.mkdir()
        sf.write(music / "pluck.flac", np.arange(score.STEP, dtype=np.int16), 48000)
        with self.assertRaises(ValueError):
            self.track([], bed=dict(file="music/pluck.flac", volume=.3))
        f = self.tone("different")
        other = self.dir / "stage"
        shutil.copytree(self.assets, other)
        with self.assertRaisesRegex(ValueError, "unstaged"):
            score.samples(other, f)


if __name__ == "__main__":
    unittest.main()
