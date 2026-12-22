#!/usr/bin/env python3
"""Tests for the repeat check, the score log and the free lane: variety.py, and the parts of check.py and new.py they use.

  <workspace>/.venv/bin/python plugins/video-generation/tests/test_variety.py
"""
import contextlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

WS = Path(__file__).resolve().parent.parent / "workspace"
sys.dont_write_bytecode = True
sys.path.insert(0, str(WS / "scripts"))
import check  # noqa: E402
import variety  # noqa: E402

LOOK = "const LOOK: Look = {w: 1080, h: 1920, bg: '#fff', safe: [70, 220, 1010, 1520], minText: 44};\n"


class Variety(unittest.TestCase):
    def setUp(self):
        self.tmp, self.root = Path(tempfile.mkdtemp()), check.ROOT
        check.ROOT = self.tmp
        (self.tmp / "src/channels").mkdir(parents=True)
        (self.tmp / "src/channels/demo.json").write_text('{"name": "Demo", "voice": "Hadley", "closing": "Ask your doctor."}')

    def tearDown(self):
        check.ROOT = self.root
        shutil.rmtree(self.tmp)

    def video(self, vid, first="Why does it rain?", last="Do you like rain?", tsx="look: DIAGRAM(H),", **more):
        d = self.tmp / "src/videos" / vid
        d.mkdir(parents=True)
        script = {"title": "T", "channel": "demo", "type": "diagram", "scenes": [{"id": "a", "lines": [first]}, {"id": "b", "lines": ["So.", last]}]} | more
        (d / "script.json").write_text(json.dumps(script))
        (d / "index.tsx").write_text(tsx)
        return script

    def week(self, n=3, **more):
        for i in range(1, n + 1):
            self.video(f"demo-2026-w47/0{i}-old", **more)

    def test_a_copy_of_the_last_videos_is_stopped_and_two_changes_free_it(self):
        self.week(first="Clouds make rain.", last="And that is rain.")
        same = self.video("demo-2026-w51/01-new", "Clouds make snow.", "And that is snow.", made="2026-12-21")
        found = variety.problems("demo-2026-w51/01-new", same)
        self.assertEqual(len(found), 1, found)
        self.assertIn("too close to 3", found[0])
        one = self.video("demo-2026-w51/02-new", "Clouds make snow.", "And that is snow.", made="2026-12-21", form="a race")
        self.assertEqual(len(variety.problems("demo-2026-w51/02-new", one)), 1)  # one change is not enough
        two = self.video("demo-2026-w51/03-new", "Clouds make snow.", "And that is snow.", "look: DIAGRAM(H),\n  bed: {name: 'art/music/cello.flac', vol: 0.13},", made="2026-12-21", form="a race")
        self.assertEqual(variety.problems("demo-2026-w51/03-new", two), [])

    def test_a_phrase_or_card_wears_out_after_three(self):
        self.week(2, first="Did you know it rains?", last="Tell us in the comments.", tsx="<Ask at={1} />")
        new = self.video("demo-2026-w51/01-new", "Did you know it snows?", "Tell us in the comments.", "bed: null, <Ask at={2} />", made="2026-12-21", form="a letter")
        self.assertEqual(variety.problems("demo-2026-w51/01-new", new), [])  # two so far
        self.video("demo-2026-w48/01-old", "Did you see it rain?", "Tell me in the comments.", "<Ask at={1} />")
        self.assertEqual(len(variety.problems("demo-2026-w51/01-new", new)), 3)

    def test_who_is_left_out(self):
        self.week()
        for i, more in enumerate(({}, {"made": "2026-12-21", "lane": "test"}, {"made": "2026-12-21", "from": "a/01-b"}, {"made": "2026-12-21", "same_as": "demo-2026-w47/01-old"})):
            script = self.video(f"demo-2026-w51/0{i}-new", **more)
            self.assertEqual(variety.problems(f"demo-2026-w51/0{i}-new", script), [], more)
        long = self.video("demo-2026-w51/09-long", type="explainer", made="2026-12-21")
        self.assertEqual(variety.problems("demo-2026-w51/09-long", long), [])  # Shorts and long videos are compared apart
        news = self.video("demo-2026-w52/01-news", made="2026-12-22", format="news")
        self.assertFalse([p for p in variety.problems("demo-2026-w52/01-news", news) if "too close" in p])

    def test_traits(self):
        s = lambda first, last="End.": {"scenes": [{"id": "a", "lines": [first]}, {"id": "b", "lines": [last]}]}
        self.assertEqual([variety.opening(s(x)) for x in ("Why?", "You open the file.", "In 2024, it rained.", "Rain falls.")], ["question", "puts you in it", "number", "statement"])
        self.assertEqual([variety.ending(s("A.", x)) for x in ("Would you?", "Rest.")], ["question", "no question"])

    def test_scores_and_studio_numbers_in_any_language(self):
        self.video("demo-2026-w47/01-old")
        up = self.tmp / "videos/demo-2026-w47/upload"
        up.mkdir(parents=True)
        (up / "ids.json").write_text('{"01-old": {"video_id": "abc123"}}')
        export = self.tmp / "t.csv"
        export.write_text("\ufeffContenido,Vistas,Porcentaje medio visto (%)\nTotal,90,50\nabc123,42,61.5\nzzz,7,1\n")
        with contextlib.redirect_stdout(io.StringIO()):
            variety.rate("demo-2026-w47/01-old", "4", "the camera")
            variety.stats("demo", export)
        row = variety.read_scores("demo")["demo-2026-w47/01-old"]
        self.assertEqual((row["score"], row["why"], row["youtube"]), (4, "the camera", {"Vistas": "42", "Porcentaje medio visto (%)": "61.5"}))
        with self.assertRaises(SystemExit):
            variety.rate("demo-2026-w47/01-old", "9", "x")

    def test_free_look_keeps_text_readable(self):
        ok = self.video("demo-lab/01-a", type="free", shape="upright", tsx=LOOK + "look: LOOK,")
        low = self.video("demo-lab/02-b", type="free", shape="upright", tsx=LOOK.replace("1520", "1900").replace("44", "12") + "look: LOOK,")
        none = self.video("demo-lab/03-c", type="free", shape="upright", tsx="look: LOOK,")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual([check.free_look(v, s) for v, s in (("demo-lab/01-a", ok), ("demo-lab/02-b", low), ("demo-lab/03-c", none))], [0, 2, 1])

    def test_starters(self):
        (self.tmp / "scripts").mkdir()
        shutil.copy(WS / "scripts/new.py", self.tmp / "scripts/new.py")
        (self.tmp / "src/kits").mkdir()
        (self.tmp / "src/kits/news.tsx").write_text("")
        (self.tmp / "src/kits/papercraft.tsx").write_text("export const PAPERCRAFT: Look = {w: 1080, h: 1920};")
        new = lambda *a: subprocess.run([sys.executable, str(self.tmp / "scripts/new.py"), *a], capture_output=True, text=True)
        read = lambda v: json.loads((self.tmp / "src/videos" / v / "script.json").read_text())
        self.assertEqual(new("free-short", "lab/01-a", "A", "--channel", "demo").returncode, 0)
        s = read("lab/01-a")
        self.assertEqual((s["type"], s["shape"], s["lane"], s["channel"]), ("free", "upright", "test", "demo"))
        self.assertRegex(s["made"], r"^\d{4}-\d\d-\d\d$")
        self.assertTrue((self.tmp / "src/videos/lab/01-a/facts.json").exists())
        self.assertEqual(new("papercraft", "lab/02-b", "B").returncode, 0)  # a look that became a kit needs no other change
        self.assertEqual((read("lab/02-b")["type"], read("lab/02-b")["shape"]), ("papercraft", "upright"))
        self.assertIn("look: PAPERCRAFT,", (self.tmp / "src/videos/lab/02-b/index.tsx").read_text())
        self.assertNotEqual(new("nosuchkit", "lab/03-c", "C").returncode, 0)
        self.assertEqual(new("news", "lab/04-d", "D").returncode, 0)
        self.assertEqual(read("lab/04-d")["type"], "explainer")


if __name__ == "__main__":
    unittest.main()
