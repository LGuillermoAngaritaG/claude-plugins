"""Offline checks for spoken anchors and opt-in chapter authoring."""
import contextlib
import io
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
import brief
import chapters
import check
import inputs
import scene_plan
import short


class ScenePlans(unittest.TestCase):
    def setUp(self):
        stack = self.enterContext(contextlib.ExitStack())
        self.root = Path(stack.enter_context(tempfile.TemporaryDirectory())).resolve()
        stack.callback(os.chdir, Path.cwd())
        os.chdir(self.root)
        for module in (check, brief, inputs):
            stack.enter_context(patch.object(module, "ROOT", self.root))
        self.log = stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        self.video = "sample/01-words"
        self.d = Path("src/videos") / self.video
        self.d.mkdir(parents=True)
        (self.root / "public/sfx").mkdir(parents=True)
        (self.root / "public/sfx/tick.wav").touch()
        self.scene = {"id": "two-words", "lines": ["Features, feature <pause> feature.", "After that."]}
        self.script = {"title": "Example", "scenes": [self.scene]}
        self.clips = [
            {"dur": 5, "words": [["Features,", 0.64, 1], ["feature", 3.06, 4], ["feature.", 4.36, 5]]},
            {"dur": 3.477, "words": [["After", 0, 1], ["that.", 3.0, 3.48]]},
        ]
        self.timing = {"two-words": self.clips}
        self.cue = [0, "feature", 1]
        self.row = {"label": "A", "at": self.cue, "value": 75}
        self.shot = {"kind": "divide", "at": 1, "result": "Price ratio",
                     "rows": [self.row, {"label": "B", "at": [0, "features"], "value": 50}]}
        self.visual = {"head": "One ratio", "shots": [self.shot], "sound": ["tick", self.cue]}
        self.plan = {"two-words": self.visual}
        self.save()

    def save(self):
        inputs.save(self.d / "script.json", self.script)
        inputs.save(self.d / "timing.json", self.timing)

    def compile(self, exam=False):
        _, cards = chapters.split(self.script, (), exam)
        return scene_plan.compile_plan(self.plan, self.script, self.timing, self.d, cards, exam)

    def install(self, exam=False):
        _, files = chapters.generate(self.video, self.script, exam=exam, planned=self.compile(exam))
        chapters.write(self.video, files)
        return files["a.tsx"]

    def test_exact_whole_words_and_occurrences(self):
        def time(cue):
            return check.exact_cue(self.scene, self.clips, cue)[0]
        self.assertEqual(time([0, "Features"]), 0.64)
        self.assertEqual(time([0, "feature", 0]), 3.06)
        self.assertEqual(time(self.cue), 4.36)
        self.assertEqual(time([1, "that"]), 3)
        with self.assertRaisesRegex(ValueError, "3.06s, 4.36s"):
            time([0, "feature"])
        for cue in ([0, "feat"], [0, "feature", 2], [0, "feature", False], [0, "feature", -1],
                    [-1, "that"], [2, "that"], [1, "!!!"], [0, "two words"], ["0", "features"]):
            with self.subTest(cue=cue), self.assertRaises(ValueError):
                time(cue)
        self.scene["lines"][1] = "¿Cómo estás? Muy bien."
        self.clips[1]["words"] = [["¿Cómo", 0, 0.2], ["estás?", 0.2, 0.4], ["Muy", 1, 1.2], ["bien.", 2, 2.5]]
        self.assertEqual(time([1, "CÓMO"]), 0)
        with self.assertRaises(ValueError):
            time([1, "como"])

    def test_revoice_moves_visual_and_audio_but_a_rewrite_needs_review(self):
        code = self.install()
        call = 'cueAt(words, 0, "feature", 1, "features feature feature")'
        self.assertEqual(code.count(call), 2)
        self.assertNotIn("4.36", code)
        self.assertEqual(check.check(self.video), 0)
        self.clips[0]["words"][-1][1] += 0.3
        self.save()
        self.assertEqual(check.check(self.video), 0)
        self.assertEqual(code, chapters.chapter(["two-words"], set(), self.compile()))
        self.scene["lines"][0] = "These feature feature."
        self.clips[0]["words"][0][0] = "These"
        self.save()
        self.assertGreater(check.check(self.video), 0)
        self.assertIn("Recheck the occurrence", self.log.getvalue())

    def test_numbers_in_cues_and_pinned_lines_keep_signs_units_and_decimal_points(self):
        for word, other in (("1.5", "15"), (".5", "5"), ("-5", "5"), ("−5", "+5"),
                            ("1,5", "15"), ("5%", "5"), ("1/5", "15"), ("$5", "5"),
                            ("(cache)", "cache"), ("−1.5", "-1.5")):
            with self.subTest(word=word):
                scene = {"lines": ["Ratio " + word + "."]}
                clips = [{"dur": 2, "words": [["Ratio", 0, .4], [word + ".", .5, 1]]}]
                self.assertEqual(check.exact_cue(scene, clips, [0, word]), (.5, "ratio " + word))
                with self.assertRaisesRegex(ValueError, "exact match"):
                    check.exact_cue(scene, clips, [0, other])
                call = f'cueAt(words, 0, "Ratio", 0, "ratio {other}")'
                self.assertTrue(check.check_exact(scene, clips, call))

    def test_count_up_needs_room_to_finish_on_first_write_and_later_retakes(self):
        self.script.update(type="explainer")
        inputs.save(self.d / "art.json", {})
        inputs.save(self.d / "facts.json", {"claims": [{"says": "Total.", "source": "Fictional example"}]})
        (self.d / "references.md").write_text("Original fictional example for the timing tests.")
        self.scene["lines"] = ["Total."]
        self.clips[:] = [{"dur": 2, "words": [["Total.", 1.9, 2]]}]
        self.plan["two-words"] = {"kind": "BigNumber", "show": "$10,000", "label": "Cost", "at": [0, "total"]}
        self.save()
        with self.assertRaisesRegex(ValueError, "1.7 seconds"):
            self.install()
        self.assertFalse(list(self.d.glob("*.tsx")))
        self.clips[0]["dur"] = 3
        self.save()
        code = self.install()
        self.assertIn("cueHold(beat1, dur, 1.7)", code)
        self.assertEqual(check.check(self.video), 0, self.log.getvalue())
        self.clips[0]["dur"] = 2
        self.save()
        self.assertGreater(check.check(self.video), 0)
        self.assertIn("1.7 seconds", self.log.getvalue())

    def test_word_moving_onto_a_line_start_invalidates_a_meter(self):
        self.visual.pop("sound")
        self.visual["shots"] = [{"kind": "flow", "columns": [
            [{"label": "Bill", "at": 0, "meterTo": [0, "features"]}],
            [{"label": "Cost", "at": 1}]]}]
        self.clips[0]["words"][0][1] = .04
        self.save()
        self.assertIn("cueOrder(b[0], beat1)", self.install())
        self.assertEqual(check.check(self.video), 0)
        self.clips[0]["words"][0][1] = 0
        self.save()
        self.assertGreater(check.check(self.video), 0)
        self.assertIn("reveal order", self.log.getvalue())
        with self.assertRaisesRegex(ValueError, "must come after"):
            self.compile()

    def test_flow_state_has_time_to_be_read_after_retake(self):
        self.visual["shots"] = [{"kind": "flow", "columns": [
            [{"label": "Server", "at": 0,
              "states": [[[0, "feature", 0], "Testing"], [self.cue, "Live"]]}],
            [{"label": "Model", "at": 0}]]}]
        self.assertIn("cueHold(beat1, beat2, 0.8)", self.install())
        self.assertEqual(check.check(self.video), 0)
        self.clips[0]["words"][1][1] = 3.9
        self.save()
        self.assertGreater(check.check(self.video), 0)
        self.assertIn("0.8 seconds", self.log.getvalue())
        with self.assertRaisesRegex(ValueError, "0.8 seconds"):
            self.compile()

    def test_flow_label_requires_a_ready_source_and_operation(self):
        flow = {"kind": "flow", "columns": [
            [{"label": "Order", "at": 0}],
            [{"label": "Key", "at": 0}, {"label": "Value", "at": [0, "features"]}],
            [{"label": "Output", "at": 1}]],
            "feedLabel": [self.cue, "Lookup"]}
        self.visual["shots"] = [flow]
        with self.assertRaisesRegex(ValueError, "feedLabel needs a feed"):
            self.compile()
        flow["feed"] = 1
        flow["feedLabel"][0] = 0
        with self.assertRaisesRegex(ValueError, "before both connected"):
            self.compile()
        flow["feedLabel"][0] = self.cue
        self.assertIn('text: "Lookup"', self.install())
        self.assertEqual(check.check(self.video), 0, self.log.getvalue())

    def test_rule_clears_previous_notes_without_cutting_them_short(self):
        self.visual.update(rule="One function", notes=[[[0, "features"], "Find the key"]])
        code = self.install()
        self.assertIn("until={b[1]}", code)
        self.assertEqual(check.check(self.video), 0, self.log.getvalue())
        self.visual["notes"][0][0] = self.cue
        with self.assertRaisesRegex(ValueError, "1.15 seconds"):
            self.compile()
        self.visual["notes"][0][0] = 1
        self.assertNotIn("until={b[1]}", self.compile()["two-words"].body)

    def test_bar_lengths_and_values_always_use_the_same_scale(self):
        self.visual.pop("sound")
        rows = [{"label": "Cache", "value": 5, "show": "50 ms", "at": 0},
                {"label": "Database", "value": 20, "show": "20 ms", "at": 1}]
        chart = {"kind": "bars", "rows": rows}
        self.visual["shots"] = [chart]
        with self.assertRaisesRegex(ValueError, "disagrees"):
            self.compile()
        chart["illustration"] = "Illustration"
        with self.assertRaisesRegex(ValueError, "disagrees"):
            self.compile()
        rows[0]["show"] = "5 s"
        with self.assertRaisesRegex(ValueError, "same unit"):
            self.compile()
        rows[0]["show"] = "5 ms"
        self.assertIn("5 ms vs 20 ms", self.compile()["two-words"].questions[0])
        for value, show in ((1200, "$1,200 per month"), (1e12, "1000000000000")):
            rows[0].update(value=value, show=show)
            with self.assertRaisesRegex(ValueError, "10 characters"):
                self.compile()
        for row in rows:
            row.update(value=1, show="Total cost")
        self.compile()
        del chart["illustration"]
        with self.assertRaisesRegex(ValueError, "one number"):
            self.compile()
        self.script["type"] = "explainer"
        self.plan["two-words"] = {"kind": "Compare", "items": rows}
        rows[0].update(value=5, show="5 ms", prop="Clock")
        rows[1].update(value=20, show="20 ms", prop="Phone")
        self.assertIn('value: 0.25, show: "5 ms"', self.compile()["two-words"].body)
        rows[0]["show"] = "50 ms"
        with self.assertRaisesRegex(ValueError, "disagrees"):
            self.compile()

    def test_unaligned_stale_or_malformed_words_never_generate(self):
        for words in (None, [], [["feature", 0, 0.5]], [["Features,", 0, 6]], "boom",
                      [["Features,", 0, 2], ["feature", 1, 2], ["feature.", 0, 1]],
                      [["Features,", 0, 0.1], ["feature", 1, 3], ["feature.", 4.36, 5.01]]):
            self.clips[0]["words"] = words
            with self.assertRaisesRegex(ValueError, "align"):
                self.compile()
        self.clips[0].pop("words")
        with self.assertRaises(ValueError):
            self.compile()
        self.timing.clear()
        with self.assertRaisesRegex(ValueError, "voice"):
            self.compile()

    def test_edited_sound_and_single_unique_word_are_rechecked(self):
        code = self.install()
        tag = 'cueAt(words, 0, "feature", 1,'
        head, tail = code.rsplit(tag, 1)
        for changed in ('cueAt(words, 0, "feature", 2,', 'cueAt(words, 0, "feature",',
                        'cueAt(words, 0, "feature", n,', 'cueAt(words, 1, "that", 0,'):
            (self.d / "a.tsx").write_text(head + changed + tail)
            self.assertGreater(check.check(self.video), 0)
        (self.d / "a.tsx").write_text(code)
        self.clips[0].pop("words")
        self.save()
        self.assertGreater(check.check(self.video), 0)
        self.assertTrue(check.check_exact(self.scene, self.clips, 'cueAt(words, 0, "features")'))

    def test_reordered_unique_cues_and_cues_collapsed_onto_one_word_fail(self):
        self.scene["lines"][0] = "First, then last."
        self.clips[0]["words"] = [["First,", 0.2, 1], ["then", 2, 3], ["last.", 4, 4.5]]
        self.row.update(at=[0, "last"], labelAt=[0, "then"])
        self.shot["rows"][1]["at"] = [0, "first"]
        self.visual["sound"] = ["tick", [0, "last"]]
        self.save()
        code = self.install()
        self.assertIn("cueOrder(beat3, beat1, beat2)", code)
        self.assertIn("<Head t={t}>One ratio</Head>", code)
        self.assertEqual(check.check(self.video), 0)
        self.scene["lines"][0] = "Last, then first."
        self.clips[0]["words"] = [["Last,", 0.2, 1], ["then", 2, 3], ["first.", 4, 4.5]]
        self.save()
        self.assertGreater(check.check(self.video), 0)
        self.assertIn("reveal order", self.log.getvalue())
        self.clips[0]["words"][1][1] = .2
        with self.assertRaisesRegex(ValueError, "must come after"):
            self.compile()

    def test_timing_and_counts_in_generated_review_questions(self):
        self.visual["shots"] = [{"kind": "flow", "columns": [
            [{"label": "Customer", "at": 0}],
            [{"label": "Blue", "at": 0}, {"label": "Green", "at": 0}]],
            "routes": [[self.cue, 0], [1, 1]]}]
        self.clips[0]["dur"] = 5.0
        self.clips[0]["gap"] = 0.05
        output = self.compile()["two-words"]
        self.assertGreaterEqual(len(output.questions), 3)
        probe = float(output.questions[0].split()[0].split(":")[1])
        self.assertTrue(0.4 + 4.36 <= probe < 0.4 + 5.05)
        self.assertIn("upper", output.questions[0])
        self.assertIn("lower", output.questions[1])
        self.visual["shots"][0]["routes"].reverse()
        with self.assertRaisesRegex(ValueError, "must come after"):
            self.compile()

    def test_unfinished_scenes_block_full_build_but_allow_focused_preview(self):
        self.script["scenes"].append({"id": "special", "lines": ["Hand drawn."]})
        self.timing["special"] = [{"dur": 2}]
        self.save()
        code = self.install()
        self.assertIn("UNFINISHED_SCENE special", code)
        self.assertEqual(check.check(self.video, preview=["two-words#0"]), 0)
        self.assertGreater(check.check(self.video), 0)
        self.assertGreater(check.check(self.video, preview=["special"]), 0)
        ref = brief.source_map(self.d)["two-words"]
        for compact in (True, False):
            kind, out = brief.cue_text(self.d, ref, "two-words", 0, 0, compact=compact)
            self.assertEqual(kind, "references")
            self.assertIn('cueAt(words, 0, "feature", 1', out)
            self.assertIn("name: 'tick'", out)
        with self.assertRaisesRegex(ValueError, "existing work"):
            self.install()

    def test_preflight_distinguishes_calls_from_display_text_and_comments(self):
        bad = 'cueAt(words, 1, "missing")'
        self.assertTrue(check.check_exact(self.scene, self.clips, bad))
        self.assertTrue(check.check_exact(self.scene, self.clips, 'cueAt(other, 1, "that")'))
        self.assertEqual(check.check_exact(self.scene, self.clips,
                                          f"// {bad}\n/* {bad} */\nconst text = {json.dumps(bad)};"), [])
        code = self.install()
        (self.d / "a.tsx").write_text(code.replace("name: 'tick'", "name: 'chime'"))
        self.assertGreater(check.check(self.video), 0)
        self.assertIn("no sound named chime", self.log.getvalue())

    def test_short_with_inherited_words_uses_the_short_clock(self):
        self.script["type"] = "explainer"
        self.plan["two-words"] = {"kind": "Ask", "at": self.cue, "question": "Which feature?"}
        inputs.save(self.d / "art.json", {})
        self.save()
        self.install()
        new = "sample/02-short"
        dest = Path("src/videos") / new
        dest.mkdir()
        (dest / "index.tsx").write_text(short.entry(self.video, "lesson", "02-short", ["two-words"]))
        inputs.save(dest / "script.json", {**self.script, "from": self.video, "shape": "upright"})
        inputs.save(dest / "timing.json", self.timing)
        inputs.save(dest / "facts.json", {"claims": []})
        (dest / "references.md").touch()
        self.assertEqual(check.check(new), 0)
        self.clips[0].pop("words")
        inputs.save(dest / "timing.json", self.timing)
        self.assertGreater(check.check(new), 0)
        self.assertIn("aligned words", self.log.getvalue())

    def test_plans_are_data_and_invalid_scenes_do_not_erase_work(self):
        self.visual["head"] = 'The <Rule/> for {"quotes"} & $' + '{run()}'
        self.assertIn(json.dumps(self.visual["head"]), self.compile()["two-words"].body)
        for raw in ('{"a": {}, "a": {}}', '{"a":{"head":"first","head":"second"}}', '[]', '{}', 'null'):
            with self.assertRaises(ValueError):
                scene_plan.loads(raw)
        self.visual["unsupported"] = "bad"
        with self.assertRaisesRegex(ValueError, "unknown"):
            self.compile()
        self.visual.pop("unsupported")
        self.plan["many"] = self.visual
        with self.assertRaisesRegex(ValueError, "unknown scenes"):
            self.compile()
        self.plan.pop("many")
        (self.d / "a.tsx").write_text("manual work")
        with self.assertRaisesRegex(ValueError, "already exists"):
            self.install()
        self.assertEqual((self.d / "a.tsx").read_text(), "manual work")
        self.assertFalse((self.d / "index.tsx").exists())

    def test_math_and_visual_contracts(self):
        for value in (True, float("nan"), float("inf"), -1, 0, 1e-320):
            self.row["value"] = value
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.compile()
        self.row["value"] = 75
        self.visual["sound"] = ["tick", [0, "feature", 0]]
        with self.assertRaisesRegex(ValueError, "visual cue"):
            self.compile()
        self.visual.pop("sound")
        self.shot["at"] = [1, "that"]
        with self.assertRaisesRegex(ValueError, "1.4 seconds"):
            self.compile()
        self.shot["at"] = 1
        self.visual["shots"].append({"kind": "sets", "cut": 1, "rows": []})
        with self.assertRaisesRegex(ValueError, "outside its shot"):
            self.compile()
        rows = [{"label": "First", "part": 2, "whole": 5, "at": 0},
                {"label": "Second", "part": 3, "whole": 10, "at": 0}]
        self.visual["shots"] = [{"kind": "sets", "rows": rows, "pick": [0, 1]}]
        self.assertIn("part: 2, at: b[0], whole: 5", self.compile()["two-words"].body)
        rows[0]["whole"] = 1
        with self.assertRaisesRegex(ValueError, "whole"):
            self.compile()
        rows[0]["whole"] = 6
        rows[0]["twice"] = self.cue
        with self.assertRaisesRegex(ValueError, "twice"):
            self.compile()

    def test_explainer_requires_a_known_prop_or_art_and_ordered_reveals(self):
        self.script.update(type="explainer", shape="upright")
        inputs.save(self.d / "art.json", {"route": {"src": "art/sample/route.png"}})
        first = {"label": "Day", "prop": "Calendar", "at": 0}
        second = {"label": "Trip", "art": "route", "at": 1}
        plan = {"kind": "Process", "steps": [first, second]}
        self.plan["two-words"] = plan
        out = self.compile()
        _, files = chapters.generate(self.video, self.script, planned=out)
        self.assertIn("look: EXPLAIN_V", files["index.tsx"])
        self.assertIn('art: art["route"]', files["a.tsx"])
        self.assertIn("draw: <Calendar", files["a.tsx"])
        self.assertIn("Process", out["two-words"].questions[0])
        for key, value in (("prop", "Phone"), ("art", "unknown"), ("at", 0)):
            plan["steps"] = [first, dict(second, **{key: value})]
            with self.assertRaises(ValueError):
                self.compile()
        plan["steps"] = [dict(first, prop="Calendar/>"), second]
        with self.assertRaisesRegex(ValueError, "unknown prop"):
            self.compile()
        plan.update(kind="Compare", items=[dict(first, value=0.5, show="Half"), second])
        plan.pop("steps")
        with self.assertRaisesRegex(ValueError, "missing"):
            self.compile()

    def test_clock_props_show_the_authored_time_and_reject_invalid_readings(self):
        self.script.update(type="explainer")
        item = {"label": "Early", "prop": "Clock", "at": 0, "time": "09:00"}
        other = dict(item, at=1, label="Late", time="11:30")
        self.plan["two-words"] = {"kind": "Compare", "items": [item, other]}
        text = self.compile()["two-words"].body
        self.assertIn("hours={9 + 0 / 60}", text)
        self.assertIn("hours={11 + 30 / 60}", text)
        for prop, value in (("Clock", "13:00"), ("Clock", "8:60"), ("Clock", "0:45"),
                            ("Phone", "9:00"), ("Clock", 11), ("Clock", "3:00}")):
            item.update(prop=prop, time=value)
            with self.assertRaisesRegex(ValueError, "12-hour"):
                self.compile()

    def test_exam_cards_and_answer_share_one_chapter_with_a_spoken_rule(self):
        question = {"id": "ask49", "lines": ["Question forty nine. Which formula?", "Pause."]}
        self.script["scenes"].insert(0, question)
        self.timing["ask49"] = [{"dur": 2}, {"dur": 2}]
        self.visual["rule"] = "Divide the two inputs"
        self.visual["traps"] = [["Multiply", 0, "Wrong operation", self.cue]]
        self.save()
        (self.d.parent / "_shared.tsx").write_text("export const Ask = () => null;")
        self.plan["ask49"] = self.visual
        with self.assertRaisesRegex(ValueError, "automatic cards"):
            self.compile(exam=True)
        self.plan.pop("ask49")
        with self.assertRaisesRegex(ValueError, "QHead"):
            self.install(exam=True)
        self.assertFalse((self.d / "index.tsx").exists())
        (self.d.parent / "_shared.tsx").write_text("".join(
            f"export const {name} = () => null;\n" for name in ("Ask", "QHead", "Cross", "Rule")))
        code = self.install(exam=True)
        for text in ("questionCard(Ask, script, 'ask49')", "QHead t={t} n={49}", "cross={Cross}", "Rule t={t} at={b[1]}"):
            self.assertIn(text, code)
        self.assertEqual(check.check(self.video), 0)

    def cli(self):
        # Run the actual command in a throwaway workspace, including its entry guard.
        (self.root / "scripts").mkdir()
        for name in ("chapters", "scene_plan", "inputs", "check", "new"):
            shutil.copyfile(WS / "scripts" / f"{name}.py", self.root / "scripts" / f"{name}.py")
        shutil.copyfile(WS / "scripts/revise.mjs", self.root / "scripts/revise.mjs")
        plan = self.root / "input.json"
        def cli(*args):
            inputs.save(plan, self.plan)
            return subprocess.run([sys.executable, "-B", "scripts/chapters.py", self.video, "--plan", str(plan), *args],
                                  env=dict(os.environ, NODE_PATH=os.environ.get("NODE_PATH") or str(WS / "node_modules")),
                                  capture_output=True, text=True)
        return cli

    def test_chapter_cli_fails_before_write_and_never_regenerates_a_manual_change(self):
        cli = self.cli()
        self.row["at"] = [0, "feature"]
        result = cli("--write")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("3.06s, 4.36s", result.stderr)
        self.assertFalse(list(self.d.glob("*.tsx")))
        self.row["at"] = self.cue
        self.assertIn("two-words:", cli("--questions").stdout)
        code = cli("--emit").stdout
        self.assertIn("export const scenes", code)
        self.assertNotIn("Preview only", code)
        self.assertFalse(list(self.d.glob("*.tsx")))
        self.assertEqual(cli("--write").returncode, 0)
        self.assertEqual((self.d / "a.tsx").read_text(), code)
        (self.d / "a.tsx").write_text("edited")
        self.assertNotEqual(cli("--write").returncode, 0)
        self.assertEqual((self.d / "a.tsx").read_text(), "edited")

    @unittest.skipUnless(shutil.which("node"), "requires Node")
    def test_revise_one_drawing_preserves_hand_finished_neighbor_and_refuses_changed_target(self):
        self.script["scenes"].append(dict(self.scene, id="other"))
        self.timing["other"] = self.clips
        self.save()
        cli = self.cli()
        self.assertEqual(cli("--write").returncode, 0)
        path = self.d / "a.tsx"
        index = (self.d / "index.tsx").read_bytes()
        neighbor = "() => <div>Hand drawn • always keep</div>"
        path.write_text(path.read_text().replace("() => null /* UNFINISHED_SCENE other */", neighbor))
        self.visual["head"] = "Both prices"
        update = cli("--revise", "two-words")
        self.assertEqual(update.returncode, 0, update.stderr)
        code = path.read_text()
        self.assertIn("Both prices", code)
        self.assertIn(neighbor, code)
        self.assertEqual((self.d / "index.tsx").read_bytes(), index)
        self.assertEqual(check.check(self.video), 0)
        self.visual.pop("sound")
        self.visual["notes"] = [[1, "Now check."]]
        update = cli("--revise", "two-words")
        self.assertEqual(update.returncode, 0, update.stderr)
        self.assertIn("import {Notes}", path.read_text())
        self.assertNotIn("sound1", path.read_text())
        self.visual["sound"] = ["tick", self.cue]
        self.assertEqual(cli("--revise", "two-words").returncode, 0)
        self.assertIn("'two-words': sound1", path.read_text())
        self.assertIn(neighbor, path.read_text())
        self.assertEqual(check.check(self.video), 0)
        before = path.read_text()
        self.visual["head"] = "Third version"
        for code in (before.replace("Both prices", "Manual"), before.replace("0.22", "0.17"),
                     before.replace("Scene1:", "Example:"), before.replace("export const sounds", "export const track")):
            path.write_text(code)
            self.assertNotEqual(cli("--revise", "two-words").returncode, 0)
            self.assertEqual(path.read_text(), code)
        path.write_text(before)
        self.plan["other"] = self.visual
        self.assertNotEqual(cli("--revise", "other").returncode, 0)
        baseline = inputs.CACHE / "scene-plans" / self.video / "generated.json"
        for damaged in ({"planned": None}, {"planned": ["two-words"], "files": []}):
            baseline.write_text(json.dumps(damaged))
            failed = cli("--revise", "two-words")
            self.assertNotEqual(failed.returncode, 0)
            self.assertIn("No generated baseline", failed.stderr)
            self.assertEqual(path.read_text(), before)
        baseline.unlink()
        self.assertNotEqual(cli("--revise", "two-words").returncode, 0)
        self.assertEqual(path.read_text(), before)

    def test_queue_diagnostics_are_opt_in_and_outside_machine_output(self):
        stderr = self.enterContext(contextlib.redirect_stderr(io.StringIO()))
        for value in ("0", "1"):
            with patch.dict(os.environ, VIDEO_QUEUE_TIMES=value), inputs.locked("preview:sample"):
                self.assertEqual(bool(stderr.getvalue()), value == "1")
        self.assertIn("queue preview:sample waited", stderr.getvalue())
        self.assertEqual(self.log.getvalue(), "")

    @unittest.skipUnless(shutil.which("node"), "requires Node")
    def test_playback_moves_both_callbacks_on_current_alignment(self):
        # Exercise the real TypeScript helper with absolute Word.at values as supplied by the engine.
        code = self.install()
        calls = [line.split("cueAt(", 1)[1].split(")", 1)[0] for line in code.splitlines()
                 if 'cueAt(words, 0, "feature",' in line]
        self.assertEqual(len(calls), 2)
        src = """
        import assert from 'node:assert/strict';
        import {cueAt, cueOrder, cueHold} from './src/kits/cues.ts';
        cueHold(2.3, 4, 1.7);
        assert.throws(() => cueHold(2.3, 3.1, 1.7));
        for (const [token, other] of [['1.5','15'],['.5','5'],['−5','5'],['-5','5'],['1,5','15'],
                                     ['$5','5'],['5%','5'],['(cache)','cache'],['−1.5','-1.5']]) {
          const row = [[{w:'Ratio',at:.1},{w:token+'.',at:.5}]];
          assert.equal(cueAt(row, 0, token), .5);
          assert.throws(() => cueAt(row, 0, other));
          assert.throws(() => cueAt(row, 0, "ratio", 0, "ratio " + other));
        }
        cueOrder(1, 3, 5);
        assert.throws(() => cueOrder(1, 3, 2));
        assert.throws(() => cueOrder(1, 1));
        const words = [[{w:'Features,', at:1.04}, {w:'feature', at:3.46}, {w:'feature.', at:4.76}]];
        const visual = () => cueAt(CALL0);
        const sound = () => cueAt(CALL1);
        assert.equal(visual(), 4.76);
        words[0][2].at = 5.06;
        assert.equal(visual(), 5.06);
        assert.equal(visual(), sound());
        assert.throws(() => cueAt(words, 0, "feature"));
        assert.throws(() => cueAt(words, 0, "feat"));
        words[0][0].w = 'Other';
        assert.throws(visual);
        words[0].pop();
        assert.throws(sound);
        assert.throws(() => cueAt([], 1, "missing"));
        """.replace("CALL0", calls[0]).replace("CALL1", calls[1])
        proc = subprocess.run(["node", "--input-type=module", "-e", src],
                              cwd=WS, text=True, capture_output=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)


if __name__ == "__main__":
    unittest.main()
