"""Offline regression checks. Run .venv/bin/python -B tests/test_pipeline.py in a workspace."""
import argparse
import contextlib
import hashlib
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
from urllib.error import HTTPError

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[1]
WS = ROOT / "workspace" if (ROOT / "workspace/scripts").exists() else ROOT
sys.path.insert(0, str(WS / "scripts"))
import align
import bench
import brief
import build
import chapters
import check
import edits
import splice
import inputs
import mix
import qc
import scenes
import short
import stitch
import tts
import voice
import voice_http


# The plugin template has no node_modules of its own. Run the same parser as the
# analyzer, including when NODE_PATH points at the installed workspace.
needs_parser = unittest.skipUnless(
    shutil.which("node") and subprocess.run(
        ["node", "-e", "require.resolve('@babel/parser')"], cwd=WS / "scripts", capture_output=True
    ).returncode == 0, "install workspace npm dependencies or set NODE_PATH to its node_modules")


class Workspace(unittest.TestCase):
    def setUp(self):
        stack = self.enterContext(contextlib.ExitStack())
        self.dir = Path(stack.enter_context(tempfile.TemporaryDirectory())).resolve()
        stack.callback(os.chdir, Path.cwd())
        os.chdir(self.dir)
        for module in (check, brief, align, inputs, mix, qc, tts, voice):
            stack.enter_context(patch.object(module, "ROOT", self.dir))
        self.log = stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        stack.enter_context(patch.dict(os.environ, VIDEO_OFFLINE="1"))
        self.video = "sample/01-a"
        self.d = Path("src/videos") / self.video
        self.audio = Path("public/audio") / self.video
        self.d.mkdir(parents=True)
        self.audio.mkdir(parents=True)
        self.script = {"title": "A", "voice": "libra:maya", "pace": [0.1, 0.2, 0.3],
                       "scenes": [{"id": "hook", "lines": ["Hello!", "Welcome."]}]}
        self.clip = {"file": "one.wav", "dur": 1, "words": [["Hello!", 0.1, 0.4]], "missed": []}
        self.row = [self.clip, {**self.clip, "file": "two.wav", "words": [["Welcome.", 0.1, 0.8]]}]
        self.timing = {"hook": self.row}
        inputs.save(self.d / "script.json", self.script)
        inputs.save(self.d / "timing.json", self.timing)
        (self.d / "index.tsx").write_text("const Hook = () => null;\nexport const v = {id: '01-a', scenes: {hook: Hook}};")
        for c in self.row:
            sf.write(self.audio / c["file"], np.sin(np.arange(16000) * 0.1) * 0.3, 16000)

    def test_timing_keeps_same_clip_values_and_preserves_scene_order(self):
        path = self.d / "timing.json"
        first = {"hook": [dict(self.clip, speakerHash="v", audioHash="a")], "end": []}
        check.write_timing(path, first)
        stamp = inputs.stamp(path)
        same = {"hook": [dict(reversed(list(first["hook"][0].items())))], "end": []}
        check.write_timing(path, same)
        self.assertEqual(inputs.stamp(path), stamp)
        same["hook"][0]["audioHash"] = "b"
        check.write_timing(path, same)
        self.assertNotEqual(inputs.stamp(path), stamp)
        check.write_timing(path, dict(reversed(list(same.items()))))
        self.assertEqual(list(json.loads(path.read_text())), ["end", "hook"])

    @unittest.skipUnless(shutil.which("node"), "requires Node")
    def test_pcm_bounds_use_audio_samples_and_skip_untrusted_headers(self):
        sfx = Path("public/sfx/foley")
        sfx.mkdir(parents=True)
        sf.write(sfx / "pop.wav", np.zeros((12001, 2)), 24000)
        # Inserting a padded metadata chunk ahead of the samples must not
        # change the length. A second data chunk is ambiguous.
        pop = (sfx / "pop.wav").read_bytes()
        padded = b"JUNK\x03\0\0\0abc\0"
        def riff(body):
            return b"RIFF" + len(body).to_bytes(4, "little") + body
        (sfx / "meta.wav").write_bytes(riff(pop[8:36] + padded + pop[36:]))
        (sfx / "twice.wav").write_bytes(riff(pop[8:] + pop[36:]))
        (sfx / "short.wav").write_bytes(pop[:-1])
        (sfx / "size.wav").write_bytes(riff(pop[8:-4]))
        (sfx / "compressed.wav").write_bytes(pop[:20] + b"\x03" + pop[21:])
        (sfx / "stride.wav").write_bytes(pop[:32] + b"\x02" + pop[33:])
        (sfx / "empty.wav").touch()
        other = self.audio.parent / "02-b"
        other.mkdir()
        (other / "stale.wav").write_bytes(pop)
        source = """
        const {audioDurations} = await import(process.argv[1]);
        console.log(JSON.stringify(audioDurations(process.argv[2])));
        """
        info = subprocess.check_output(["node", "--input-type=module", "-e", source, str(WS / "scripts/pcm.mjs"), self.video])
        self.assertEqual(json.loads(info), {
            "audio/sample/01-a/one.wav": 1, "audio/sample/01-a/two.wav": 1,
            "sfx/foley/pop.wav": 12001 / 24000, "sfx/foley/meta.wav": 12001 / 24000,
        })

    def test_hold_and_brief(self):
        silent = {"id": "end", "lines": [], "hold": 1.05}
        self.assertEqual(check.scene_time({"pace": [0, 0, 0]}, {"end": []}, silent), ([], 32 / 30))
        brief.brief(self.video, ["hook"], words=True, span="1-1")
        output = self.log.getvalue()
        self.assertIn("b[1]=1.300", output)
        self.assertIn("Welcome.@1.400", output)
        self.assertNotIn("Hello!", output)
        for selector in ["hook#1", "hook#1-1"]:
            self.assertEqual(bench.capture(brief.brief, self.video, [selector], True)[0], output)
        for selectors in [["hook#4"], ["hook#1-0"], ["hook#1-"], ["hook#0", "hook#1"]]:
            with self.assertRaises(SystemExit):
                brief.brief(self.video, selectors)
        with self.assertRaises(SystemExit):
            brief.brief(self.video, ["hook#1"], span="0-0")
        with self.assertRaises(SystemExit):
            brief.brief(self.video, ["missing"])
        self.script["scenes"].append(silent)
        inputs.save(self.d / "script.json", self.script)
        (self.d / "index.tsx").write_text("export const v = {id: '01-a', scenes:{hook:Hook, end:End}};")
        self.assertGreater(check.check(self.video), 0)
        inputs.save(self.d / "timing.json", {**self.timing, "end": []})
        self.assertEqual(check.check(self.video), 0)
        self.script["from"] = "sample/long"
        inputs.save(self.d / "script.json", self.script)
        parent = self.d.parent / "long"
        parent.mkdir()
        (parent / "a.tsx").write_text("// UNFINISHED_SCENE omitted")
        self.assertEqual(check.check(self.video), 0)
        (parent / "a.tsx").write_text("// UNFINISHED_SCENE end")
        self.assertEqual(check.check(self.video), 1)
        self.assertEqual(check.check(self.video, preview=["hook"]), 0)

    def test_line_previews_and_scene_start_timestamps(self):
        source = """
        import assert from 'node:assert/strict';
        const {selectSpan, keyTimes} = await import(process.argv[1]);
        const s = {id: 'my-scene', b: [0.4, 2.7, 4.6, 6.09], start: 103, n: 251};
        const scenes = [s, {id: 'hold', b: [], n: 32, start: 354}];
        assert.deepEqual(selectSpan(scenes, 'my-scene#1'), {scene: s, first: 81, end: 138});
        assert.deepEqual(selectSpan(scenes, 'my-scene#0-2'), {scene: s, first: 12, end: 183});
        assert.deepEqual(selectSpan(scenes, 'my-scene#3'), {scene: s, first: 183, end: 251});
        assert.equal(selectSpan(scenes, 'hold').end, 32);
        for (const bad of ['unknown', 'hold#0', 'my-scene#8', 'my-scene#1-0', 'my-scene#0-', 'my-scene#-1']) {
          assert.throws(() => selectSpan(scenes, bad));
        }
        const starts = [0, 1, 2, 3, 182, 397, 736, 959, 1173, 1375];
        const list = starts.map((start) => ({start}));
        const cuts = keyTimes(list);
        const long = [{start:0, n:304, b:[.4, 3.7, 3.72, 6.1, 10.1]}];
        assert.deepEqual(keyTimes(long), []);
        long[0].continuous = true;
        assert.deepEqual(keyTimes(long).map(t => Math.round(t * 30)), [56, 111, 183, 244]);
        assert.deepEqual(keyTimes(long, [111, 219]).map(t => Math.round(t * 30)), [72]);
        for (const choose of [Math.ceil, Math.round]) {
          assert.deepEqual(cuts.map((t) => choose(t * 30)), starts.slice(1));
          assert.deepEqual(keyTimes(list, [182, 959]).map((t) => choose(t * 30)), [215, 554, 777]);
        }
        """
        subprocess.run(["node", "--input-type=module", "-e", source, str(WS / "scripts/lib.mjs")], check=True)

    def test_brief_command_without_api_lookup(self):
        for args in ([], ["hook", "--words"], ["@1.4", "--cues"], ["hook#0", "--source"],
                     ["hook", "--find", "null"]):
            with self.subTest(args=args):
                result = bench.capture(brief.main, [self.video, *args])[0]
                self.assertIn("hook @0.00", result)
                if args:
                    self.assertIn("Hello!" if "--cues" not in args else "Welcome.", result)
                if "--source" in args:
                    self.assertIn("const Hook", result)
                    self.assertNotIn("Welcome.", result)

    def test_brief_locates_cues_and_code_at_a_reported_frame(self):
        self.script["scenes"].append({"id": "silent", "lines": [], "hold": 0.6})
        self.timing["silent"] = []
        inputs.save(self.d / "script.json", self.script)
        inputs.save(self.d / "timing.json", self.timing)
        (self.d / "index.tsx").write_text("""
const Hook = () => {
  const fill = 'orange';
  return <div color={fill}>Ready</div>;
};
const End = () => <div>Done</div>;
export const v = {scenes: {hook: Hook, silent: End}};
""")
        for stamp, cue in [("@0", "0-0"), ("@1.28", "0-0"), ("hook:1.3", "1-1"),
                           ("@1.29", "1-1"), ("@2.6", None), ("silent:0", None)]:
            self.assertEqual(brief.moment(self.script, self.timing, stamp), ("silent" if cue is None else "hook", cue))
        text = bench.capture(brief.brief, self.video, ["@1.3"], source=True)[0]
        for present in ["Welcome.", "const Hook", "orange", "Ready"]:
            self.assertIn(present, text)
        for absent in ["Hello!", "const End", "export const v"]:
            self.assertNotIn(absent, text)
        partial = bench.capture(brief.brief, self.video, ["hook"], find="ORANGE")[0]
        self.assertEqual(partial.count("const Hook"), 1)
        self.assertIn("No literal match", bench.capture(brief.brief, self.video, ["silent"], find="charge")[0])
        for bad in [["@-1"], ["@3.6"], ["@1", "hook"], ["hook:2.6"]]:
            with self.assertRaises(SystemExit):
                brief.brief(self.video, bad)
        with self.assertRaises(SystemExit):
            brief.brief(self.video, [], source=True)
        self.clip["words"][0][0] = "Old"
        with self.assertRaisesRegex(SystemExit, "stale"):
            brief.moment(self.script, self.timing, "@2.6")
        self.assertEqual(brief.moment(self.script, self.timing, "silent:0"), ("silent", None))

    def test_brief_locates_only_the_selected_line_and_named_beats(self):
        (self.d / "ui.tsx").write_text("const kept = b.keep + 1;\nconst ignored = b.early + 2;\n")
        (self.d / "other.tsx").write_text("const ignored = b.keep;\n")
        (self.d / "index.tsx").write_text("""const beats = (w: Word[][]) => {
  const a = sayer(w);
  return {early: a(0, 'hello'), last: a(1, 'welcome'), keep: said(w, 1, 'welcome')};
};
const Hook: React.FC<SceneProps> = ({t, b: line, words}) => {
  const b = beats(words);
  const cue = said(words, 1, 'welcome');
  const out = said(words, 10, 'ignore');
  const panel = line[1] + 0.1;
  const ignored = line[10];
  const slide = t - cue;
  const other = b.early + b.lasted;
  const start = b.last;
  return <Tag x={b.keep} />;
};
import {Tag} from './ui';
export const v = {scenes: {hook: Hook}};
""")
        text = bench.capture(brief.brief, self.video, ["hook#1"], cues=True)[0]
        self.assertEqual(text, bench.capture(brief.brief, self.video, ["@1.4"], cues=True)[0])
        for visible in ("7  const cue", "9  const panel", "slide", "b.last;", "ui.tsx:1  const kept", "Welcome."):
            self.assertIn(visible, text)
        for other in ("ignore", "b.early", "lasted", "Hello!"):
            self.assertNotIn(other, text)
        both = bench.capture(brief.brief, self.video, ["hook#0-1"], cues=True)[0]
        self.assertIn("b.early", both)
        row = bench.profile(self.video, len, cue_lines=True)
        self.assertEqual(bench.summary([row, row])["cue_lines"]["hits"], 4)
        self.assertEqual(row["cue_lines"]["whole_scene"], row["with_source"] * 2)
        compact, status = bench.capture(brief.brief, self.video, ["hook#1"], cue_index=True)
        self.assertEqual(status, "references")
        self.assertEqual(compact, bench.capture(brief.main, [self.video, "@1.4", "--cue-index"])[0])
        for visible in ("Cue index in index.tsx", "3  return {early:", "7  const cue", "9  const panel",
                        "cue 11\n", "b.last 13\n", "b.keep 14\n", "ui.tsx b.keep 1\n"):
            self.assertIn(visible, compact)
        for excluded in ("other.tsx", "const slide", "const ignored", "b.lasted"):
            self.assertNotIn(excluded, compact)
        with self.assertRaisesRegex(SystemExit, "--cue-index"):
            brief.brief(self.video, ["hook"], cue_index=True)
        self.assertEqual(row["cue_lines"]["indexed"], sum(
            len(bench.capture(brief.brief, self.video, [line], cue_index=True)[0]) for line in ("hook#0", "hook#1")))
        self.assertGreaterEqual(row["cue_lines"]["expansion"], len(text))
        with self.assertRaises(SystemExit):
            brief.brief(self.video, ["hook"], cues=True)

    @needs_parser
    def test_kit_signatures_for_an_unwritten_scene_stay_with_the_active_format(self):
        src = Path("src")
        (src / "kits").mkdir()
        (src / "engine.tsx").write_text("export type SceneProps = {t: number};\nexport const FPS = 30;")
        (src / "kits/story.tsx").write_text("export const Foreign = () => null;")
        (src / "kits/sketch.tsx").write_text("""type Card = {id: string; /** inline note */ role: 'first  step'};
export const Size = 127;
export const Caption: React.FC<{card: Card; size?: number}> = ({card}) => <div>body</div>;
const secret = () => 'not part of API';""")
        (self.d / "common.tsx").write_text("export const Local = (name: string) => name.toLowerCase();")
        (self.d.parent / "_shared.tsx").write_text("export const Mat = () => null;")
        (self.d / "index.tsx").write_text("const Hook = () => null;\nexport const v = {scenes: {hook: Hook}};")
        inputs.save(self.d / "script.json", {**self.script, "type": "sketch"})
        text = bench.capture(brief.brief, self.video, ["hook"], api=["kit"])[0]
        for expected in ("FPS=30", "Size=127", "card:Card;", "type Card={id:", "role:'first  step'", "Local=(name:string)", "Mat=()"):
            self.assertIn(expected, text)
        for wrong in ("Foreign", "body", "toLowerCase", "secret", "inline note"):
            self.assertNotIn(wrong, text)
        with self.assertRaisesRegex(SystemExit, "kit"):
            bench.capture(brief.brief, self.video, [], api=["kit", "Caption"])
        kits = {}
        a = bench.profile(self.video, len, kits=kits)
        self.assertEqual(a["kit"]["unavailable"], 0)
        self.assertEqual(a["kit"]["files"], 4)
        with patch.object(brief, "sources", side_effect=AssertionError("catalogue needs no scene code")):
            catalog = bench.capture(brief.brief, self.video, [], api=["kit"])[0]
            self.assertEqual(len(catalog), a["kit"]["signatures"])
            self.assertTrue(text.endswith(catalog))
            self.assertNotIn("hook @", catalog)
        with patch.object(brief, "symbols", side_effect=AssertionError("catalogue was already built")):
            b = bench.profile(self.video, len, kits=kits)
        self.assertEqual(bench.summary([a, b])["kit"]["signatures"], 2 * a["kit"]["signatures"])
        with patch.object(brief.subprocess, "run", side_effect=FileNotFoundError):
            item = bench.profile(self.video, len, kits={})["kit"]
            self.assertEqual(item["unavailable"], 1)
            self.assertEqual(item["signatures"], item["full"])

    @needs_parser
    def test_component_signatures_use_direct_imports_aliases_and_related_types(self):
        (self.d / "ui.tsx").write_text("""type Row = {title: string; mark?: string};
export const Item: React.FC<{
  t: number;
  rows: Row[];
  size?: number;
}> = ({t, rows}) => <div>implementation</div>;
export const Other = () => <div>implementation</div>;
""")
        (self.d / "index.tsx").write_text("""import {Item as Label, Other} from './ui';
const find = (i: number, flag = true) => ({title: String(i)});
const Hook: React.FC<SceneProps> = ({t}) => <Label rows={[find(1)]} t={t} />;
const Silent = () => <Other />;
export const v = {scenes: {hook: Hook, silent: Silent}};
""")
        text = bench.capture(brief.brief, self.video, ["hook#0"], api=["used"])[0]
        for expected in ("ui.tsx:2", "Label → Item", "rows: Row[]; size?: number;", "type Row = {title:",
                         "find = (i: number, flag = true)"):
            self.assertIn(expected, text)
        for wrong in ("Other", "String(i)", "implementation", "=> ("):
            self.assertNotIn(wrong, text)
        named = bench.capture(brief.brief, self.video, ["hook"], api=["Other", "missing"])[0]
        self.assertIn("ui.tsx:7  Other = ()", named)
        self.assertIn("No local definition found for missing", named)
        with self.assertRaisesRegex(SystemExit, "scene"):
            bench.capture(brief.brief, self.video, [], api=["used"])

    def test_podcast_factory_only_follows_verified_clocks(self):
        (self.d / "index.tsx").write_text("""const cues = (words: SceneProps['words']): Cue => (i, w, n = 0) => sayN(words, i, w, n);
const Hook: React.FC<SceneProps> = ({t, words}) => {
  const s = cues(words);
  const label = labels(words);
  const a = s(1, 'welcome'), detail = s(1, 'back');
  const opacity = t - detail;
  const wrong = s(10, 'skip');
  const another = label(1, 'off');
  return <Tag x={opacity} />;
};
export const v = {scenes: {hook: Hook}};
""")
        text = bench.capture(brief.brief, self.video, ["hook#1"], cues=True)[0]
        for line in ("Direct cue references", "const a =", "opacity = t - detail"):
            self.assertIn(line, text)
        for line in ("const wrong", "another", "label(1"):
            self.assertNotIn(line, text)

    def test_cue_lookup_understands_global_board_and_local_podcast_clocks(self):
        (self.d / "index.tsx").write_text("""const Board = () => {
  const jump = W('hook', 1, 'welcome');
  const marker = line("hook", 1);
  const frame = T('hook', 1, 'welcome');
  const other = W('hooks', 1, 'off');
  const later = line("hook", 10);
};
const Hook: React.FC<SceneProps> = ({t, words}) => {
  const w = (i: number, s: string, n = 0) => sayN(words, i, s, n);
  const light = w(1, 'welcome');
  const height = sayN(words, 1, 'welcome');
  const wrong = w(10, 'off');
  return <Tag x={light} />;
};
export const v = {scenes: {hook: Hook}};
""")
        text = bench.capture(brief.brief, self.video, ["hook#1"], cues=True)[0]
        for line in ("const jump", "const marker", "const frame", "const light", "const height", "<Tag"):
            self.assertIn(line, text)
        for line in ("const wrong", "const other", "const later"):
            self.assertNotIn(line, text)

    def test_brief_points_to_a_shared_factory_and_imported_entry(self):
        shared = self.d.parent / "_shared.tsx"
        shared.write_text("export const tour = () => {\n  const Hook = () => 'One';\n  const End = () => 'Two';\n  return {Hook, End};\n};")
        (self.d / "index.tsx").write_text("import {tour} from '../_shared';\nconst T = tour({});\nconst v = {scenes: {hook: T.Hook}};")
        text = bench.capture(brief.brief, self.video, ["hook"], source=True)[0]
        self.assertIn("sample/_shared.tsx:2-2", text)
        self.assertIn("Shared definition", text)
        self.assertNotIn("Two", text)
        folder = self.d.parent / "sibling"
        folder.mkdir()
        (folder / "index.tsx").write_text("export const Hook = () => 'shared';")
        (self.d / "index.tsx").write_text("import {Hook} from '../sibling';\nconst v = {scenes: {hook: Hook}};")
        self.assertIn("sample/sibling/index.tsx:1-1", bench.capture(brief.brief, self.video, ["hook"])[0])

    def test_layout_rules_do_not_depend_on_prior_session_requests(self):
        source = """
        import assert from 'node:assert/strict';
        const {problems, crossings, numbersIn} = await import(process.argv[1]);
        const box = {text: 'dim', o: 0.22, size: 40, x0: 160, x1: 260, y0: 250, y1: 310};
        for (const full of [false, true, false, true]) {
          const result = problems([box], {}, full);
          assert.equal(result.filter(x => x.startsWith('dimmed')).length, Number(full));
          assert(problems([box, box], {}, full).some(x => x.startsWith('text on text')));
          assert(problems([{...box, x0: 0}], {}, full).some(x => x.startsWith('outside')));
        }
        assert.equal(crossings([{text:'a', at:[0,0,10,10]}, {text:'b', at:[0,10,10,0]}]).length, 1);
        assert.deepEqual([...numbersIn('20,000 plus forty-two')], [20000, 42]);
        const a = {...box, text: 'A', x0: 1020, x1: 1140, y0: 842, y1: 884};
        const b = {...box, text: 'B', x0: 1020, x1: 1290, y0: 860, y1: 902};
        for (const full of [false, true]) {
          const rows = [a, b, {...a, offstage:true}, {...a, y0:65, y1:120, x0:15},
                        {...b, y0:1300, y1:1342}];
          const measures = [];
          assert.deepEqual(problems(rows, {}, full, measures), problems(rows, {}, full));
          assert.equal(measures.length, 3);
          assert.deepEqual(measures[0].boxes, [[1020,842,1140,884], [1020,860,1290,902]]);
          assert.deepEqual(measures[1].limit, [80,40,1840,150]);
          assert.deepEqual(measures[2].limit, [0,0,1920,1080]);
        }
        """
        subprocess.run(["node", "--input-type=module", "-e", source, str(WS / "scripts/layout.mjs")], check=True)

    def test_cue_measurement_includes_the_miss_and_follow_up(self):
        src = self.d / "index.tsx"
        src.write_text(src.read_text().replace("null;", "/*" + "x" * 1300 + "*/ null;"))
        totals = bench.profile(self.video, len, cue_lines=True)["cue_lines"]
        self.assertEqual((totals["hits"], totals["inline"], totals["misses"]), (0, 0, 2))
        self.assertEqual(totals["line_source"], totals["follow_up"])
        expected = sum(len(bench.capture(brief.main, [self.video, f"hook#{i}", arg])[0])
                       for i in (0, 1) for arg in ("--source", "--cues"))
        self.assertEqual(totals["focused"], expected)
        self.assertGreater(totals["focused"], totals["line_source"])

    def test_authoring_input_measurements(self):
        select = ["hook#1"]
        self.assertEqual(bench.capture(brief.brief, self.video, select, cues=True)[0],
                         bench.capture(brief.brief, self.video, select, source=True)[0])
        row = bench.profile(self.video, len, True, cue_lines=True)
        self.assertEqual(row["cue_lines"]["hits"], 0)
        self.assertEqual(row["cue_lines"]["inline"], 2)
        self.assertEqual(row["cue_lines"]["focused"], row["cue_lines"]["line_source"])
        self.assertEqual(row["cue_lines"]["follow_up"], 0)
        self.assertEqual(row["cue_lines"]["indexed"], row["cue_lines"]["focused"])
        self.assertEqual(row["cue_lines"]["expansion"], 0)
        self.assertEqual(row["kind"], "math")
        self.assertEqual(row["check"], 0)
        self.assertFalse(row["stale"])
        self.assertTrue(row["location"])
        self.assertLess(row["excerpt"], row["module"])
        full = bench.capture(brief.brief, self.video, ["hook"], source=True)[0]
        self.assertEqual(row["with_source"], len(full))
        self.assertLess(row["focus"], row["brief"])
        self.assertGreater(row["words"], row["brief"])
        self.assertEqual(bench.summary([row, row])["focus"], 2 * row["focus"])
        with patch.object(bench, "typecheck", return_value=["index.tsx"]), \
                patch.object(edits, "manifest", return_value={"scenes": {"hook": {}}}):
            detail = bench.coverage(self.video)
        self.assertEqual(detail["local_scenes"], ["hook"])
        result = bench.summary([{**row, **detail}, {**row, "local_scenes": []}])
        self.assertEqual((result["analyzed"], result["local_scenes"], result["local_videos"]), (2, 1, 1))

    def test_benchmark_counts_listed_pictures_and_preserves_strict_exit_codes(self):
        folder = Path("out/bench")
        paths = Path("out/stills")
        paths.mkdir(parents=True)
        folder.mkdir()
        import struct
        def header(w, h):
            return b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + struct.pack(">II", w, h)
        (paths / "a-small.png").write_bytes(header(960, 1080))
        (paths / "a.png").write_bytes(header(1920, 2160))
        info = folder / "one.log"
        info.write_text("out/stills/a-small.png\n2 layout problem(s), 1 dead stretch(es)\n")
        with patch.object(bench, "run", return_value={"log": str(info), "code": 1}) as execute:
            row = bench.preview_result(folder, self.video, [], True, True)
            self.assertIn("--fresh", execute.call_args.args[-1])
            self.assertIn("--strict", execute.call_args.args[-1])
            self.assertEqual([row[k] for k in ("code", "layout", "dead", "listed", "overview_bytes", "original_bytes")],
                             [1, 2, 1, 1, 24, 24])
            self.assertEqual(row["listed_pixels"], 960 * 1080)
            self.assertEqual(row["original_pixels"], 1920 * 2160)
            (paths / "a-changes.png").write_bytes(header(480, 270))
            info.write_text("Changed 1/8 tiles. Full sheet out/stills/a.png\nout/stills/a-changes.png\n"
                            "1 layout problem(s), 0 dead stretch(es)\n")
            args = argparse.Namespace(rounds=1, preview=False, sheets=True, motion=False, picks=[],
                                      fresh=False, resume=True, build=False, sample=None)
            row, = bench.measure(self.video, folder, args)
            self.assertNotIn("--fresh", execute.call_args.args[-1])
            self.assertEqual((row["listed"], row["listed_pixels"], row["original_pixels"]), (1, 480 * 270, 1920 * 2160))
            ref = "b" * 20
            delta = paths / f"a-{ref}-small-changes.png"
            delta.write_bytes(header(960, 270))
            prior = info.read_text()
            info.write_text(prior.replace("out/stills/a-changes.png", str(delta)))
            row = bench.preview_result(folder, self.video, [], False, True, since=ref)
            self.assertEqual((row["listed_pixels"], row["original_pixels"]), (960 * 270, 1920 * 2160))
            self.assertFalse(row["baseline_miss"])
            self.assertEqual(execute.call_args.args[-1][-2:], ["--since", ref])
            info.write_text(prior)
            for bad in [b"truncated", header(0, 12)]:
                (paths / "a-changes.png").write_bytes(bad)
                with self.assertRaises(ValueError):
                    bench.measure(self.video, folder, args)
            info.write_text("Checked earlier, same inputs and sheets.\n1 layout problem(s), dead stretches are only checked in a full run\n")
            row = bench.preview_result(folder, self.video, ["hook#1"], False, True)
            self.assertIn("hook#1", execute.call_args.args[-1])
            self.assertNotIn("--fresh", execute.call_args.args[-1])
            self.assertTrue(row["reused"])
            self.assertEqual(row["listed_pixels"], 0)
            self.assertEqual([row[k] for k in ("code", "layout", "dead", "listed")], [1, 1, None, 0])

    def test_chapter_starters_protect_existing_work_and_block_incomplete_builds(self):
        card = {"id": "q7", "lines": ["Question seven. Which queue?", "Pause now."]}
        self.script["scenes"].append(card)
        self.timing["q7"] = self.row
        inputs.save(self.d / "script.json", self.script)
        inputs.save(self.d / "timing.json", self.timing)
        groups, files = chapters.generate(self.video, self.script, exam=True)
        self.assertEqual(groups, [["hook"], ["q7"]])
        self.assertIn("questionCard(Ask, script, 'q7')", files["b.tsx"])
        self.assertNotIn("Which queue", files["b.tsx"])
        index = self.d / "index.tsx"
        with self.assertRaisesRegex(ValueError, "existing work"):
            chapters.write(self.video, files)
        self.assertFalse((self.d / "a.tsx").exists())
        index.unlink()
        with self.assertRaisesRegex(ValueError, "_shared"):
            chapters.write(self.video, files)
        (self.d.parent / "_shared.tsx").write_text("export const Ask = () => null;")
        (self.d / "b.tsx").write_text("// authored")
        with self.assertRaisesRegex(ValueError, "already exists"):
            chapters.write(self.video, files)
        self.assertFalse((self.d / "a.tsx").exists())
        (self.d / "b.tsx").unlink()
        chapters.write(self.video, files)
        self.assertGreater(check.check(self.video), 0)
        self.assertGreater(check.check(self.video, preview=["@1"]), 0)
        self.assertEqual(check.check(self.video, preview=["q7:2"]), 0)
        self.assertEqual(check.check(self.video, preview=["q7#1"]), 0)
        self.assertGreater(check.check(self.video, preview=["hook#0"]), 0)
        self.assertEqual(brief.source_map(self.d)["q7"][0], self.d / "b.tsx")
        for starts in (["q7", "hook"], ["q7", "q7"], ["missing"]):
            with self.assertRaises(ValueError):
                chapters.generate(self.video, self.script, starts)
        card["lines"].pop()
        with self.assertRaisesRegex(ValueError, "full question"):
            chapters.generate(self.video, self.script, exam=True)

    def test_malformed_receipts_or_missing_captions_never_certify_a_part(self):
        opts = argparse.Namespace(force=False, verbose=False, voice_only=False)
        job = build.Build(self.video, opts)
        job.raw.parent.mkdir(parents=True)
        job.raw.write_bytes(b"unverified")
        with self.assertRaisesRegex(RuntimeError, "missing or stale"), patch.object(stitch, "master") as master:
            stitch.finish_series("sample")
        master.assert_not_called()
        files = [str(self.d / "index.tsx")]
        source = inputs.source_key(files)
        public = inputs.public_key()
        job.part.parent.mkdir(parents=True, exist_ok=True)
        job.part.write_bytes(b"part")
        caps = job.part.with_suffix(".srt")
        caps.write_text("captions")
        job.state.update(voice=inputs.voice_key(self.video), listen=[], warnings=[], files=files, source=source,
                         raw=inputs.stamp(job.raw), render=inputs.render_key(self.video, files, source, public),
                         qc=job.quality_key(), report="passed", checks=job.check_key(), captions=inputs.code(caps), mix="")
        with patch.object(stitch, "current_master", return_value=True):
            self.assertEqual(job.status(public), [])
            caps.unlink()
            self.assertEqual(job.status(public), ["checks/captions"])
            caps.write_text("captions")
            (self.d / "references.md").write_text("Updated")
            self.assertEqual(job.status(public), ["checks/captions"])
            (self.d / "references.md").unlink()
            job.state["warnings"] = None
            self.assertIn("render", job.status(public))
        job.path.parent.mkdir(parents=True, exist_ok=True)
        for damaged in ("[]", "{", '{"files": 0, "source": "abc"}'):
            job.path.write_text(damaged)
            self.assertIn("render", build.Build(self.video, opts).status(public))

    def test_inherited_timeline(self):
        self.clip["missed"] = ["hello"]
        self.clip["heard"] = "yellow"
        self.script["from"] = self.video
        dst = Path("public/audio/sample/02-b")
        self.assertEqual(short.copied(self.script, self.timing, b"recording", self.audio, dst), {})
        for clip in self.row:
            clip["audioHash"] = inputs.content(self.audio / clip["file"])
        copied = short.copied(self.script, self.timing, b"recording", self.audio, dst)
        self.assertEqual(copied["hook"][0]["missed"], ["hello"])
        self.assertTrue(short.intact(self.script, copied, b"recording", dst))
        self.assertFalse(short.intact(self.script, copied, b"replacement", dst))
        self.assertFalse(short.intact({**self.script, "lang": "es"}, copied, b"recording", dst))
        (dst / copied["hook"][0]["file"]).write_bytes(b"replaced")
        self.assertFalse(short.intact(self.script, copied, b"recording", dst))
        self.assertNotEqual((self.audio / "one.wav").read_bytes(), b"replaced")
        self.clip["audioHash"] = "wrong"
        self.assertEqual(short.copied(self.script, self.timing, b"recording", self.audio, dst), {})

    def test_prune_only_generated_previously_owned_takes(self):
        old = ["one-0-cab001fa.wav", "cut-0-" + "c" * 24 + ".wav"]
        keep = {"intro-1-abcd1234.wav"}
        personal = {"cut-extra.wav", "raw.wav", "studio-1-abcdef23.wav"}
        for name in [*old, *keep, *personal]:
            (self.audio / name).write_bytes(b"take")
        inputs.prune_clips(self.audio, keep, [*old, *keep, "raw.wav", "../unsafe-1-aaaabbbb.wav"])
        self.assertEqual({p.name for p in self.audio.glob("*.wav")}, keep | personal | {"one.wav", "two.wav"})

    def test_reconstructed_legacy_take_requires_matching_wav_offsets_and_language(self):
        path = self.audio / self.clip["file"]
        original = {**self.clip, "gap": 0}
        rebuilt = {**original, "audioHash": inputs.content(path)}
        self.assertTrue(align.same_cut(original, rebuilt, path, "en"))
        self.assertFalse(align.same_cut(original, rebuilt, path, "es"))
        for change in [{"gap": 0.1}, {"file": "two.wav"}, {"words": [["Hello!", 0.2, 0.5]]}, {"missed": None}]:
            self.assertFalse(align.same_cut({**original, **change}, rebuilt, path, "en"))
        sf.write(path, np.zeros(16000), 16000)
        self.assertFalse(align.same_cut(original, rebuilt, path, "en"))
        path.unlink()
        self.assertFalse(align.same_cut(original, rebuilt, path, "en"))


    @needs_parser
    def test_traced_objects_require_private_stateless_geometry_and_known_frame_evidence(self):
        Path("scripts").symlink_to(WS / "scripts", target_is_directory=True)
        inputs.save(self.d / "script.json", dict(self.script, type="cutout"))
        src = """
import {CUTOUT, Layer, Svg} from '../../../kits/cutout';
import script from './script.json';
import timing from './timing.json';
const Tag = ({s, text, size=40}) => {
  if (s < .02) return null;
  return <text fontSize={size}>{text}</text>;
};
const All = ({t}) => {
  const camera = t * 1.2;
  return <Layer cam={camera}><Svg>
    {t > 0.2 && t < 0.4 && <circle r={40} />}
    <Tag s={t > 1 ? 1 : 0} text="Price" size={56} />
    <text x={90}>Always there</text>
    {[0].map(t => <rect key={t} width={40}/>)}
  </Svg></Layer>;
};
export const v = {id:'01-a', look:CUTOUT, script, timing, scenes:{hook:All}, sounds:{hook:()=>[]}};
"""
        path = self.d / "index.tsx"
        def inspect(source):
            path.write_text(source)
            return edits.manifest(self.video, [str(path), str(self.d / "script.json"), str(self.d / "timing.json")])

        start = inspect(src)
        row = edits.continuous(start)
        self.assertEqual(len(row["targets"]), 2)
        changed = inspect(src.replace("r={40}", "r={44}"))
        self.assertEqual(edits.changed(start, changed), ["hook"])
        self.assertFalse(edits.intervals(start, changed, ["hook"]))
        good = dict(signature=row["hash"], frames=78, spans=[[7, 12], [31, 78]])
        for damage in [dict(signature="wrong"), dict(frames=77), dict(spans=[[7, 12]]),
                       dict(spans=[None, [31, 78]]), dict(spans=[[7, 79], [31, 78]])]:
            self.assertFalse(edits.intervals(dict(start, trace={**good, **damage}), changed, ["hook"]))
        start["trace"] = good
        self.assertEqual(edits.intervals(start, changed, ["hook"]), [(6, 13)])
        both = inspect(src.replace("r={40}", "r={44}").replace("Price", "Total"))
        self.assertEqual(edits.intervals(start, both, ["hook"]), [(6, 13), (30, 78)])
        for literal, altered in [("t > 1", "t > 1.1"), ("t < 0.4", "t < 0.5"), ("camera = t", "camera = -t"),
                                 ("< .02", "< .1"), ("width={40}", "width={45}"), ("x={90}", "x={90+1}"),
                                 ("size=40", "size=41"), ("sounds:{hook:()=>[]}", "sounds:{hook:()=>[cue]}")]:
            self.assertFalse(edits.changed(start, inspect(src.replace(literal, altered))), literal)
        for stmt in ["t *= 2;", "frame.value = t;", "Math.random();", "useEffect(update);", "timeline.push(t);"]:
            self.assertIsNone(inspect(src.replace("const camera", stmt + "const camera")), stmt)
        self.assertIsNone(inspect("const timeline = [];\n" + src.replace("const camera", "timeline.push(t);const camera")))
        self.assertIsNone(inspect(src.replace("const All", "const __clip = []; const All")))
        self.assertIsNone(inspect(src.replace("const All", "const Helper = All; const All")))
        # A same-named array in another function cannot legitimize writes to
        # module state. Only a non-escaping local accumulator can be appended.
        setup = "const stale = []; const f = () => {const rows = [];}; const rows = stale;\n"
        self.assertIsNone(inspect(setup + src.replace("const camera", "rows.push(t);const camera")))
        self.assertIsNone(inspect(src.replace("const camera", "const rows=[]; const f=() => rows.push(t);const camera")))
        self.assertIsNone(inspect(src.replace("const All", "const Math = {}; const All")))
        self.assertIsNone(inspect(src.replace("const camera", "new Date(); const camera")))
        self.assertIsNone(inspect(src.replace("const All", "class Cache {} const All")))
        self.assertIsNone(inspect(src.replace("const camera", "const a = performance.now();const camera")))
        self.assertTrue(inspect(src.replace("const camera", "const rows=[]; rows.push(t);const camera")))
        for unsafe in ['s={0} s={1}', 's=<Thing/>', 's="0"', 's={0} {...opts}']:
            case = src.replace('s={t > 1 ? 1 : 0}', unsafe)
            self.assertFalse(edits.changed(inspect(case), inspect(case.replace('Price', 'Total'))), unsafe)
        # The literal never leaves the global key when the tag can do work before returning null.
        dynamic = src.replace("if (s <", "track(text); if (s <")
        self.assertFalse(edits.changed(inspect(dynamic), inspect(dynamic.replace("Price", "Total"))))
        self.assertFalse(edits.changed(inspect(src.replace("text=\"Price\"", "{...x} text=\"Price\"")),
                                       inspect(src.replace("text=\"Price\"", "{...x} text=\"Total\""))))

    @needs_parser
    def test_continuous_trace_requires_all_frames_and_handles_out_of_order_repeats(self):
        source = """
        import assert from 'node:assert/strict';
        const {trace} = await import(process.argv[1]);
        const capture = messages => {
          let key;
          const p = trace({filename:'index.tsx', text:'original'},
            {targets:['a','b'], transform: value => {key = value; return 'observed'}}, 4, 'v1');
          for (const m of messages) p.log(key + m);
          p.log('unrelated message');
          return p.data();
        };
        const rows = ['2:0,1!', '0:!', '3:0!', '1:1!'];
        assert.deepEqual(capture([...rows, '0:!']), {signature:'v1',frames:4,spans:[[2,4],[1,3]]});
        for (const more of ['0:0!', '2:0,1', '0:2!', '1:x!', '0:1,,0!', '9:0!']) {
          assert.equal(capture([...rows, more]), null);
        }
        assert.equal(capture(rows.slice(1)), null);
        """
        subprocess.run(["node", "--input-type=module", "-e", source, str(WS / "scripts/cutout.mjs")], check=True)

    def browser_workspace(self):
        for name in ("Root.tsx", "engine.tsx", "kit.tsx"):
            shutil.copyfile(WS / "src" / name, Path("src") / name)
        for name in ("tsconfig.json", "package.json"):
            shutil.copyfile(WS / name, Path(name))
        modules = os.environ.get("NODE_PATH", "").split(os.pathsep)[0]
        installed = WS / "node_modules" if (WS / "node_modules").is_dir() else Path(modules).resolve()
        self.assertTrue((installed / "@remotion/renderer").is_dir(), "install workspace dependencies or set NODE_PATH")
        Path("node_modules").symlink_to(installed, target_is_directory=True)
        shutil.copytree(WS / "scripts", "scripts", ignore=shutil.ignore_patterns("__pycache__"))

    def render_hashes(self, key):
        code = """
import {renderFrames} from '@remotion/renderer';
import {open, close} from './scripts/lib.mjs';
import {monitor, labelMonitor} from './scripts/edits.mjs';
import {openMovieBrowser, chromiumOptions} from './scripts/movie.mjs';
import {writeFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
const [video, signature, out] = process.argv.slice(1);
const recorder = signature.startsWith('{') ? labelMonitor(JSON.parse(signature))
  : signature ? monitor(video, signature) : undefined;
const run = await open(video, openMovieBrowser, recorder);
const pixels = {};
try {
  await renderFrames({...run, muted:true, imageFormat:'png', outputDir:null, chromiumOptions, concurrency:3,
    inputProps:{}, onStart:()=>{}, onFrameUpdate:()=>{}, onBrowserLog:({text})=>recorder?.log(text),
    onFrameBuffer:(buffer,frame)=>{pixels[frame]=createHash('sha256').update(buffer).digest('hex');}});
  writeFileSync(out,JSON.stringify({pixels,trace:recorder?.data()}));
} finally {
  run.dispose();
  await close(run.puppeteerInstance);
}
"""
        r = subprocess.run(["node", "--input-type=module", "-e", code, self.video, key, "hits.json"],
                           text=True, capture_output=True, timeout=120)
        self.assertEqual(r.returncode, 0, (r.stdout + r.stderr)[-1800:])
        return json.loads(Path("hits.json").read_text())

    @unittest.skipUnless(os.environ.get("VIDEO_TEST_BROWSER") == "1", "set VIDEO_TEST_BROWSER=1 for real Remotion")
    def test_overlay_census_matches_real_pixels_on_successive_edits(self):
        self.browser_workspace()
        Path("src/kits").mkdir()
        kit = Path("src/kits/explainer.tsx")
        kit.write_text("""
import React from 'react';
export const Label = ({o, children}) => {
  if (o <= .01) return null;
  return <div style={{fontSize:32, color:'white', opacity:o}}>{children}</div>;
};
""")
        inputs.save(self.d / "script.json", dict(self.script, type="explainer", pace=[0,0,0], scenes=[
            {"id":"hook", "lines":[], "hold":1}, {"id":"end", "lines":[], "hold":7}]))
        inputs.save(self.d / "timing.json", {"hook": [], "end": []})
        path = self.d / "index.tsx"
        files = [str(f) for f in (kit, path, self.d / "script.json", self.d / "timing.json")]
        source = """
import React from 'react';
import script from './script.json';
import timing from './timing.json';
import {Label} from '../../../kits/explainer';
const Hook = () => <div>Hello</div>;
const End = ({t}) => {
  return <>
    <Label o={t >= 1 && t < 2 ? 1 : .01}>Once</Label>
    <Label o={t >= 4 && t < 5 ? 1 : 0}>Once</Label>
  </>;
};
export const v={id:'01-a',script,timing, scenes:{hook:Hook,end:End},
  look:{w:320,h:180,bg:'black',cut:true}, bed:null};
"""
        def inspect(text):
            path.write_text(text)
            return edits.manifest(self.video, files)
        old = inspect(source)
        self.assertIn("labels", old["scenes"]["end"])
        actual = self.render_hashes(json.dumps(edits.request(self.video, files)))
        self.assertEqual(actual["trace"]["end"]["spans"], [[30, 60], [120, 150]])
        old["windows"] = actual["trace"]
        pixels = self.render_hashes("")["pixels"]
        self.assertEqual(len(pixels), 240)
        self.assertEqual(actual["pixels"], pixels)
        for a, b in [(60, 90), (150, 180)]:
            source = source.replace("Once", "Twice", 1)
            current = inspect(source)
            names = edits.changed(old, current)
            self.assertEqual(names, ["end"])
            self.assertEqual(edits.intervals(old, current, names), [(a-1, b+1)])
            new = self.render_hashes("")["pixels"]
            self.assertEqual({int(i) for i in pixels if pixels[i] != new[i]}, set(range(a, b)))
            current["windows"] = edits.label_evidence(old, current)
            old, pixels = current, new
        moved = inspect(source.replace('t >= 1', 't >= 0'))
        self.assertEqual(edits.label_evidence(old, moved), {})
        self.assertEqual(edits.intervals(old, moved, ["end"]), [(30, 240)])
        for change in (source.replace("return <>", "if (t < .1) return null; return <>"),
                       source.replace("({t})", "({t: time})").replace("t >=", "time >=")):
            self.assertNotIn("labels", inspect(change)["scenes"]["end"])
        kit.write_text(kit.read_text().replace("if (o", "const v = publish(children); if (o"))
        self.assertNotIn("labels", inspect(source)["scenes"]["end"])

    def test_overlay_requires_complete_evidence_and_independent_text(self):
        def scene(a, b):
            return {"start":9, "end":209, "labels":{"code":"private", "targets":[a,b]}}
        def change(a, b):
            return {"scenes":{"a":scene(a,b)}}
        old = change("a", "b")
        trace = {"signature":"private", "frames":200, "spans":[[12,20],[130,171]]}
        new = change("x","y")
        for invalid in [None, [], {}, {**trace,"signature":"other"}, {**trace,"frames":194},
                        {**trace,"spans":[[12,20]]}, {**trace,"spans":[[12,20], None]},
                        {**trace,"spans":[[12,20],[0,201]]}, {**trace,"spans":[[False,20],[0,201]]}]:
            old["windows"] = {"a":invalid}
            self.assertEqual(edits.intervals(old, new, ["a"]), [(9,209)])
        old["windows"] = {"a":trace}
        self.assertEqual(edits.intervals(old, new, ["a"]), [(20,30),(138,181)])
        new["scenes"]["a"]["labels"]["code"] = "changed"
        self.assertEqual(edits.intervals(old, new, ["a"]), [(9,209)])

    @unittest.skipUnless(os.environ.get("VIDEO_TEST_BROWSER") == "1", "set VIDEO_TEST_BROWSER=1 for real Remotion")
    def test_layout_only_keeps_images_that_push_text_offscreen(self):
        self.browser_workspace()
        Path("public/test.svg").write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" width="290" height="40"><rect width="290" height="40"/></svg>')
        (self.d / "index.tsx").write_text("""
import React from 'react';
import {Img, staticFile} from 'remotion';
import script from './script.json';
import timing from './timing.json';
const Hook = () => <div style={{position:'absolute',left:20,top:40,display:'flex',width:'max-content'}}>
  <Img src={staticFile('test.svg')} />
  <span data-box="" style={{fontSize:24}}>Price</span>
  <svg width="1" height="1"><rect width={1} height={-1} /><circle r={-2}/><rect x={-2} width={0}/></svg>
</div>;
export const v = {id:'01-a',script,timing,bed:null,
  look:{w:320,h:180,safe:[0,0,320,180],minText:12},scenes:{hook:Hook}};
""")
        for flags in [["--check-only"], ["--native"]]:
            result = subprocess.run(["node", "scripts/stills.mjs", self.video, *flags, "--strict", "@1"],
                                    capture_output=True, text=True, timeout=120, input="{}",
                                    env=dict(os.environ, VIDEO_SHEET_CHECKS="1"))
            self.assertIn('cut by the canvas: "Price"', result.stdout, (result.stderr + result.stdout)[:1200])
            self.assertIn('Invalid SVG rect height below zero', result.stdout)
            self.assertIn('Invalid SVG circle r below zero', result.stdout)
            self.assertNotIn('Invalid SVG rect width', result.stdout)
            self.assertEqual(result.returncode, 1)
            rows = json.loads(result.stdout.splitlines()[-1].removeprefix("SHEET_CHECKS "))
            entry, = rows[0]["measurements"]
            self.assertEqual(entry["limit"], [0, 0, 320, 180])
            self.assertAlmostEqual(entry["boxes"][0][0], 310, delta=1)
            self.assertGreater(entry["boxes"][0][2], 320)
            self.assertEqual(rows[0]["frame"], 30)
            self.assertEqual(len(list(Path("out/stills").rglob("*.png"))), int("--native" in flags))

    @unittest.skipUnless(os.environ.get("VIDEO_TEST_BROWSER") == "1" and sys.platform == "darwin"
                         and os.uname().machine == "arm64", "requires the pinned Apple Silicon browser and encoder")
    def test_soundtrack_matches_browser_including_late_audio_and_retry(self):
        self.browser_workspace()
        Path(".venv").symlink_to(sys.prefix, target_is_directory=True)
        for i, item in enumerate(self.row):
            rate = [24000, 48000][i]
            sf.write(self.audio / item["file"], np.sin(np.arange(rate) * .091) * .32, rate, subtype="PCM_16")
        source = """
import React from 'react';
import script from './script.json';
import timing from './timing.json';
const Hook = () => <div style={{width: 320, height: 180, background: 'teal'}}>Hello</div>;
export const v = {id: '01-a', script, timing, bed: null, look: {w: 320, h: 180}, scenes: {hook: Hook}};
"""
        (self.d / "index.tsx").write_text(source)
        raw = Path("out") / (self.video + ".mp4")
        def render(mode):
            result = subprocess.run(["node", "scripts/render.mjs", self.video],
                                    env=dict(os.environ, VIDEO_PROFILE="1", VIDEO_SCORE=mode),
                                    capture_output=True, text=True, timeout=120)
            self.assertEqual(result.returncode, 0, (result.stderr + result.stdout)[-2000:])
            audio = splice.audio_key(raw)
            self.assertTrue(audio)
            profile = inputs.read(Path("out/build/logs") / self.video / "render.json")["profiles"][0]
            return audio, profile.get("audio")

        reference, _ = render("0")
        actual, mode = render("1")
        self.assertEqual(reference, actual)
        if mode == "browser: unsupported tools or clock":
            self.skipTest("separate mixing disabled for this toolchain")
        self.assertEqual(mode, "overlap")
        # A synchronous stub always reaches the override before the AAC worker.
        # Reuse the picture. Joining it must preserve priming and all audio packets.
        picture = "out/late.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-i", raw, "-an", "-c:v", "copy", picture], check=True)
        probe = """
import {soundtrack} from './scripts/score.mjs';
import {resolve} from 'node:path';
import assert from 'node:assert/strict';
const clips = ['one.wav','two.wav'].map((file,i) => ({file: 'audio/sample/01-a/'+file, at: [3,39][i], stop: 78}));
const props = {candidate: JSON.stringify({total: 78, bed: null, clips}), assets: resolve('public'),
  browserExecutable:'/158.0.8127.2-remotion-v3/chrome',composition:{fps:30,durationInFrames:78}};
const profile = {}, file = 'out/late.mp4';
let calls = 0;
await soundtrack(props, file, (opts) => {
  calls++;
  assert.ok(opts);
  const args = ['-i', 'video.mp4', '-an', '-c:v', 'copy', file];
  assert.deepEqual(opts.override(args), args);
}, profile);
assert.equal(calls, 1);
assert.equal(profile.audio, 'overlap');
assert.ok(profile.deferredMs >= 0);
calls = 0;
await assert.rejects(soundtrack(props, file, (opts) => {
  calls++;
  if (opts) throw new Error('first attempt failed');
  throw new Error('ordinary render failed');
}, {}), /ordinary render failed/);
assert.equal(calls, 2);
"""
        subprocess.run(["node", "--input-type=module", "-e", probe], check=True, timeout=50)
        self.assertEqual(reference, splice.audio_key(picture))
        self.assertFalse(list(Path("out/entry").glob("score-*")))
        sf.write(self.audio / "one.wav", np.arange(48000, dtype="int16"), 48000, format="WAV",
                 subtype="PCM_16", endian="BIG")
        reference, _ = render("0")
        self.assertEqual(render("1"), (reference, "browser: noncanonical wave file"))

    @unittest.skipUnless(os.environ.get("VIDEO_TEST_BROWSER") == "1", "set VIDEO_TEST_BROWSER=1 for real Remotion")
    def test_browser_matches_scene_clock_and_patch_props(self):
        """Render real pixels. Neither reversing scenes nor shifting a cue changes the total duration."""
        self.browser_workspace()
        self.script["scenes"].append({"id": "end", "hold": 2.2, "lines": []})
        inputs.save(self.d / "script.json", self.script)
        inputs.save(self.d / "timing.json", {**self.timing, "end": []})
        source = """
import React from 'react';
import {getInputProps} from 'remotion';
import script from './script.json';
import timing from './timing.json';
const Hook = () => <div style={{width: 320, height: 180,
  backgroundColor: 'audioSeconds' in getInputProps() ? 'red' : 'yellow'}}>Here</div>;
const End = () => <div>End</div>;
export const v = {id: '01-a', script, timing, bed: null, look: {w: 320, h: 180}, scenes: {hook: Hook, end: End}};
"""
        def render(extra, *args):
            (self.d / "index.tsx").write_text(source + extra)
            run = subprocess.run(["node", "scripts/render.mjs", self.video, *args],
                                 capture_output=True, text=True, timeout=120)
            log = run.stdout + run.stderr
            if extra:
                self.assertNotEqual(run.returncode, 0, log[-2000:])
                self.assertIn("browser scene clock differs", log)
            else:
                self.assertEqual(run.returncode, 0, log[-2000:])

        def picture(name=None):
            return subprocess.check_output(["ffmpeg", "-v", "error", "-xerror", "-i",
                                            Path("out/previews") / self.video / name if name else f"out/{self.video}.mp4",
                                            "-an", "-frames:v", "30",
                                            "-f", "rawvideo", "-pix_fmt", "yuv420p", "-"])

        render("")
        final = picture()
        render("", "--sample", "--range", "0:1")
        render("", "--patch-frames", "0:30")
        sample = picture("sample-0-29.mp4")
        self.assertEqual(len(sample), 320 * 180 * 3 // 2 * 30)
        self.assertEqual(hashlib.sha256(sample).digest(), hashlib.sha256(picture("replace-0-30.mp4")).digest())
        # A longer GOP can change compression, but both renders must show the red picture.
        self.assertEqual(len(final), len(sample))
        for raw in (sample, final):
            self.assertLess(raw[-320 * 180 * 3 // 2 + 90 * 320 + 160], 130)
        for bad in ("script.scenes.reverse();", "timing.hook[0].dur += .1; timing.hook[1].dur -= .1;"):
            render(bad, "--patch-frames", "0:30")
            self.assertTrue(sample == picture("replace-0-30.mp4"))

    @unittest.skipUnless(os.environ.get("VIDEO_TEST_BROWSER") == "1", "set VIDEO_TEST_BROWSER=1 for real Remotion")
    def test_real_cutout_trace_matches_all_changed_png_frames(self):
        """Exercise the actual loader, render tabs, trace and an independent pixel comparison."""
        self.browser_workspace()
        Path("src/kits").mkdir()
        Path("src/kits/cutout.tsx").write_text("""
import React from 'react';
export const CUTOUT = {w:320, h:180, bg:'black', cut:true};
export const Svg = ({children}) => <svg width={320} height={180}>{children}</svg>;
""")
        inputs.save(self.d / "script.json", dict(self.script, type="cutout", pace=[0, 0, 0],
                                               scenes=[{"id": "hook", "lines": [], "hold": 1.5}]))
        inputs.save(self.d / "timing.json", {"hook": []})
        source = """
import React from 'react';
import {CUTOUT, Svg} from '../../../kits/cutout';
import script from './script.json';
import timing from './timing.json';
const Tag = ({s, x, text}) => {
  if (s < .02) return null;
  return <rect x={x} y={20} width={30} height={50} fill="red" />;
};
const All = ({t}) => {
  return <Svg>
    {t > .2 && t < .4 && <circle cx={70} cy={90} r={25} fill="white" />}
    <Tag s={t > 1 ? 1 : 0} x={130} text="A" />
  </Svg>;
};
export const v = {id:'01-a', script, timing, scenes:{hook:All}, look:CUTOUT, bed:null};
"""
        def render(text, instrument):
            path = self.d / "index.tsx"
            path.write_text(text)
            info = edits.manifest(self.video, [str(path), str(self.d / "script.json"), str(self.d / "timing.json")])
            key = edits.continuous(info)["hash"] if instrument else ""
            data = self.render_hashes(key)
            self.assertEqual(set(map(int, data["pixels"])), set(range(45)))
            return info, data

        before, recorded = render(source, True)
        self.assertEqual(recorded["trace"]["spans"], [[7, 12], [31, 45]])
        before["trace"] = recorded["trace"]
        _, clean = render(source, False)
        self.assertEqual(recorded["pixels"], clean["pixels"])
        after, actual = render(source.replace("r={25}", "r={30}").replace("x={130}", "x={160}"), False)
        changed = {int(n) for n, val in clean["pixels"].items() if val != actual["pixels"][n]}
        self.assertEqual(changed, set(range(7, 12)) | set(range(31, 45)))
        spans = edits.intervals(before, after, edits.changed(before, after))
        self.assertTrue(changed <= {frame for start, end in spans for frame in range(start, end)})

    @needs_parser
    def test_display_only_edits_and_fallbacks(self):
        Path("scripts").symlink_to(WS / "scripts", target_is_directory=True)
        self.script["scenes"].append({"id": "end", "hold": 2, "lines": []})
        inputs.save(self.d / "script.json", self.script)
        inputs.save(self.d / "timing.json", {**self.timing, "end": []})
        source = """
import script from './script.json';
import timing from './timing.json';
const Hook = ({t}) => <text x={12} y={t * 5} fill="red">Here</text>;
const End = () => <div style={{width: 80}}>End.</div>;
export const v = {id: '01-a', script, timing, scenes: {hook: Hook, end: End}};
"""
        path = self.d / "index.tsx"
        def inspect(src):
            path.write_text(src)
            return edits.manifest(self.video, [str(path), str(self.d / "script.json"), str(self.d / "timing.json")])
        before = inspect(source)
        self.assertEqual(before["total"], 150)  # 78 spoken frames, 72 including the hold and padding
        for a, b, scene in [("12", "14", "hook"), ("red", "green", "hook"), ("Here", "There", "hook"),
                            ("80", "85", "end")]:
            self.assertEqual(edits.changed(before, inspect(source.replace(a, b))), [scene])
        for a, b in [("t * 5", "t * 6"), ("y=", "height="), ("hook: Hook", "hook: End"),
                     ("script, timing,", "script, timing: alternate,"), ("Here", "{getText(t)}")]:
            self.assertFalse(edits.changed(before, inspect(source.replace(a, b))))
        for extra in ["const example = <Audio />;", "const other = v.scenes.hook;", "const a = <video />;"]:
            self.assertIsNone(inspect(source + extra))
        for expr in ["const {scenes: {hook: Mirror}} = v;", "const other = v;", "const {scenes} = v;"]:
            self.assertIsNone(inspect(source.replace("End.</div>", "End.<Mirror /></div>") + expr))
        self.assertIsNone(inspect(source.replace("= {id:", "= app({}, {id:").replace("End}};", "End}});")))
        self.assertFalse(edits.changed(before, inspect(source + "\nconst use = Hook;")))
        self.assertFalse(edits.changed(before, inspect(source.replace("01-a", "01-b"))))
        changed = inspect(source.replace("12", "14"))
        with patch.object(splice, "windows") as window:
            self.assertIsNone(edits.replacement(self.video, Path("gone.mp4"), [1], before, changed, None))
            window.assert_not_called()
        Path("public/asset.png").write_bytes(b"change")
        self.assertFalse(edits.changed(before, inspect(source.replace("Here", "Changed"))))
        chapter = self.d / "a.tsx"
        helper = self.d / "helper.tsx"
        files = list(map(str, (chapter, path, helper)))
        chapter.write_text("const Hook = () => <div>Here</div>;\nexport const scenes = {hook: Hook};")
        helper.write_text("export const helper = 42;")
        root = "import * as A from './a';\n" + source.replace("hook: Hook", "hook: A.scenes.hook")
        path.write_text(root)
        self.assertIn("hook", edits.manifest(self.video, files)["scenes"])
        helper.write_text("import {scenes as alias} from './a';\nexport const copy = alias.hook;")
        self.assertIsNone(edits.manifest(self.video, files))
        helper.write_text("export const helper = 42;")
        path.write_text(root + "\nconst copy = A;")
        self.assertIsNone(edits.manifest(self.video, files))
        self.script["scenes"][0]["id"] = "first-step"
        inputs.save(self.d / "script.json", self.script)
        inputs.save(self.d / "timing.json", {"first-step": self.row, "end": []})
        chapter.write_text(chapter.read_text().replace("hook:", "'first-step':"))
        path.write_text(root.replace("hook: A.scenes.hook", "'first-step': A.scenes['first-step']"))
        old = edits.manifest(self.video, files)
        self.assertIn("first-step", old["scenes"])
        chapter.write_text(chapter.read_text().replace("Here", "Now"))
        self.assertEqual(edits.changed(old, edits.manifest(self.video, files)), ["first-step"])
        path.write_text(path.read_text().replace("['first-step']", "[pick]"))
        self.assertIsNone(edits.manifest(self.video, files))

    @needs_parser
    def test_media_and_state_cannot_escape_through_helpers(self):
        Path("scripts").symlink_to(WS / "scripts", target_is_directory=True)
        self.script["scenes"].append({"id": "end", "hold": 2, "lines": []})
        inputs.save(self.d / "script.json", self.script)
        inputs.save(self.d / "timing.json", {**self.timing, "end": []})
        path = self.d / "index.tsx"
        helper = self.d / "helper.tsx"
        files = list(map(str, (path, helper, self.d / "script.json", self.d / "timing.json")))
        path.write_text("""
import script from './script.json';
import timing from './timing.json';
import {Box, other} from './helper';
const Hook = () => <Box opacity={0} />;
const End = () => <div>{other()}</div>;
export const v = {id: '01-a', script, timing, scenes: {hook: Hook, end: End}};
""")
        def inspect(s):
            helper.write_text(s)
            return edits.manifest(self.video, files)
        good = """type Clip = {x:number};
export const other = () => null;
export const Box = ({opacity}) => {
  const xs: Clip[] = [];
  for (let j = 0; j < 4; j++) xs.push({x:j});
  return <div>{opacity * xs.length}</div>;
};"""
        old = inspect(good)
        self.assertTrue(old)
        path.write_text(path.read_text().replace("opacity={0}", "opacity={1}"))
        self.assertEqual(edits.changed(old, inspect(good)), ["hook"])
        for clock in ("Math.random()", "Math['random']()", "Date.now()", "new Date()", "performance.now()"):
            with self.subTest(clock=clock):
                self.assertIsNone(inspect(good.replace("opacity * xs.length", clock)))
        for escape in ["export {Clip as Vid} from '../../../kits/ad';",
                       "export {'Clip' as Vid} from '../../../kits/ad';",
                       r"export {'\x43lip' as Vid} from '../../../kits/ad';",
                       "export * from '../../../kits/explainer';",
                       "export * as Movies from '../../../kits/app';",
                       "import {Clip as Vid} from '../../../kits/ad';",
                       "import {'Clip' as Vid} from '../../../kits/ad';"]:
            with self.subTest(escape=escape):
                self.assertIsNone(inspect(escape + good))
        for shared, write in [("let saved = 0;", "saved = opacity;"),
                              ("const saved = [];", "saved.push(opacity);"),
                              ("const saved = {};", "const alias = saved; alias.x = opacity;"),
                              ("const saved = new Map();", "saved.set(0, opacity);"),
                              ("const saved = {};", "Object.assign(saved, {opacity});"),
                              ("const saved = {};", "const store = Object.assign; store(saved, {opacity});"),
                              ("const saved = {};", "const {assign: store} = Object; store(saved, {opacity});"),
                              ("const saved = [];", "Array.prototype.push.call(saved, opacity);"),
                              ("const saved = [];", "const action='push'; saved[action](opacity);"),
                              ("const saved = [];", "const xs = {data: saved}; xs.data[0] = opacity;"),
                              ("const saved = [];", "const xs = {data: saved}; xs.data.push(opacity);"),
                              ("const saved = [];", "const Array=()=>saved; const xs=Array(); xs.push(opacity);"),
                              ("const saved = [];", "const Array={from:()=>saved}; const xs=Array.from([]); xs.push(opacity);"),
                              ("const saved = [];", "const f = {map: () => saved}; const xs=f.map(); xs.push(opacity);"),
                              ("const saved = [];", "const f = () => saved; const xs=new (function() {return saved})(); xs.push(opacity);"),
                              ("const saved = [];", "const publish = saved.push.bind(saved); publish(opacity);"),
                              ("const saved = [];", "const p=({push})=>push.call(saved,opacity); p(saved);"),
                              ("const saved = {};", "saved.x = opacity;")]:
            with self.subTest(write=write):
                self.assertIsNone(inspect(shared + "export const other = () => saved;\n"
                                         "export const Box = ({opacity}) => {" + write + "return null;};"))
        self.assertIsNone(inspect("""
export const other = () => null;
export const Box = (() => {
  let saved = 0;
  return ({opacity}) => { saved = opacity; return null; };
})();
"""))

    @needs_parser
    def test_shared_helpers_allow_only_direct_kit_text(self):
        Path("scripts").symlink_to(WS / "scripts", target_is_directory=True)
        self.script["scenes"].append({"id": "end", "hold": 2, "lines": []})
        inputs.save(self.d / "script.json", self.script)
        inputs.save(self.d / "timing.json", {**self.timing, "end": []})
        kit = Path("src/kits/explainer.tsx")
        kit.parent.mkdir(parents=True, exist_ok=True)
        kit.write_text("export const Tag = ({children}) => <div>{children}</div>;")
        path = self.d / "index.tsx"
        before = """
import script from './script.json';
import timing from './timing.json';
import {Tag as Caption} from '../../../kits/explainer';
import * as THREE from 'three';
const vec = new THREE.Vector3();
const projected = (q) => {
  vec.set(1, 2, 3).applyQuaternion(q);
  return [vec.x, vec.y, vec.z];
};
const cache = new Map([[0,'Final']]);
const Remember = ({text}) => { const chars = [text]; chars.sort(); return null; };
const Hook = () => {
  // A window in the timeline, not a browser API.
  return <><Remember text="key"/><Caption x={12}>Antibody</Caption></>;
};
const End = () => <div>{cache.get(0)}</div>;
export const v = {id:'01-a', script, timing, scenes:{hook: Hook, end: End}};
"""
        def inspect(s):
            path.write_text(s)
            return edits.manifest(self.video, list(map(str, (path, kit, self.d / "script.json", self.d / "timing.json"))))
        old = inspect(before)
        self.assertIsNotNone(old)
        self.assertEqual(edits.changed(old, inspect(before.replace("Antibody", "Flu antibody"))), ["hook"])
        outside = Path("src/subtitles.ts")
        path.write_text("import '../../../subtitles';\n" + before)
        for side_effect in ["export const read = () => document.body.innerText;",
                            "export const observer = new MutationObserver(changed);",
                            "/** @jsx inspect */ export const render = () => 0;"]:
            outside.write_text(side_effect)
            self.assertIsNone(edits.manifest(self.video, list(map(str, (path, kit, outside,
                self.d / "script.json", self.d / "timing.json")))))
        for change in [before.replace("key", "another"), before.replace("12", "14"), before.replace("Map", "Set")]:
            self.assertFalse(edits.changed(old, inspect(change)))
        for escape in [
                before.replace("chars.sort()", "cache.set(0, text)"),
                before.replace("const cache", "const mode={dark:false}; const cache")
                      .replace("chars.sort()", "mode.dark = true")
                      .replace("<div>", "<div style={{background: mode.dark ? 'black' : 'white'}}>"),
                before.replace("x={12}", "{...props}"), before.replace("x={12}", "ref={capture}"),
                before.replace("x={12}", 'children="other"'),
                before.replace("return <>", "const Caption = Remember; return <>"),
                before.replace("<Caption", "<Box><Caption").replace("</Caption>", "</Caption></Box>"),
                before.replace("kits/explainer", "other/explainer"),
                before.replace("cache.get(0)", "document.body.innerText"),
                before.replace("cache.get(0)", "window.name"),
                before.replace("cache.get(0)", "new MutationObserver(cb)"),
                before.replace("cache.get(0)", "useEffect(grab)"),
                before.replace("cache.get(0)", "element.ownerDocument"),
                before.replace("<div>", "<div ref={capture}>"),
                before.replace("<>", "<><Clip {...p}/>").replace("Tag as Caption", "Clip, Tag as Caption"),
        ]:
            with self.subTest(escape=escape):
                self.assertIsNone(inspect(escape))
        kit.write_text("export const Tag = ({children}) => <span>{children}</span>;")
        self.assertFalse(edits.changed(old, inspect(before)))
        # The component implementation is part of the proof. A name or
        # apparently harmless first read is insufficient for a text edit.
        for params, leak in [
                ("children", "save(children);"),
                ("children", "history.push(children.length);"),
                ("children", "if (children) emit();"),
                ("children", "const w=children.length * 2; cache.set(0, w);"),
                ("children, children: copy", "cache.set(0, copy);"),
                ("children, 'children': copy", "cache.set(0, copy);"),
                ("children, [alias]: copy", "cache.set(0, copy);"),
                ("children", "const copy=()=>children; save(copy);")]:
            with self.subTest(params=params, leak=leak):
                kit.write_text("export const Tag = ({" + params + "}) => {" + leak + "return <div>{children}</div>};")
                self.assertIsNone(inspect(before))

    @needs_parser
    def test_scene_state_distinguishes_fresh_arrays_and_shared_writes(self):
        # Batch the snippets so that each assertion needn't load Babel again.
        allowed = [
            "const pts=(n)=>Array.from({length:n},(_,k)=>k);const f=()=>pts(4).reverse()",
            "const arr=[1,2];const f=()=>arr.filter(n=>n>1).pop()",
            "const f=()=>{const out=Array(5).fill(0);out[3]=1;return out}",
            "const f=()=>{const a=[];const rec=n=>{a.push(n);if(n)rec(n-1)};rec(4);return a}",
            "import * as T from 'three';const c=new T.Color();const f=x=>c.clone().lerp(x,.5)",
        ]
        rejected = [
            "const s=[];const pts=()=>s;const f=()=>pts().reverse()",
            "const s=[];const pts=Array=>Array.from([]);const f=()=>pts({from:()=>s}).reverse()",
            "const s=[];const f=()=>{const a=Array(2).fill(s);a[0][0]=1}",
            "const s=[];const f=()=>{const a=[];a.map=()=>s;a.map(x=>x).fill(2)}",
            "const s=[];const f=()=>{const a=[];const rec=n=>{a.push(n);if(n)rec(n-1)};return rec}",
            "const s=[1];const a=Object.assign([1],{slice:()=>s});const f=(p:number[])=>p.slice().fill(2);f(a)",
            "const P:React.FC<{a:number[]}>=({a})=>{a.slice().fill(2);return null}",
            "const s={};const O=Object;const f=()=>O.assign(s,{dark:true})",
            "const s={};const O=Object;const f=()=>O['defineProperty'](s,'dark',{value:true})",
            "import * as T from 'three';const c=new T.Color();const f=x=>c.lerp(x,.5)",
            "import * as T from 'three';const c=new T.Vector3();const f=()=>{const a=c;a.copy(c)}",
            "import * as T from 'three';const q=new T.Quaternion();const f=x=>q.multiply(x)",
        ]
        command = """
const {stateRisk} = await import('./scene-state.mjs');
const {parse}=require('@babel/parser');
const snippets=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
console.log(JSON.stringify(snippets.map(src=>stateRisk(parse(src,{
  sourceType:'module',plugins:['typescript','jsx']}).program) === 'shared')));
"""
        result = subprocess.check_output(["node", "-e", "(async()=>{" + command + "})()"],
                                         input=json.dumps(allowed + rejected), text=True, cwd=WS / "scripts")
        self.assertEqual(json.loads(result), [False] * len(allowed) + [True] * len(rejected))
    @needs_parser
    def test_render_order_cannot_change_a_patched_scene(self):
        Path("scripts").symlink_to(WS / "scripts", target_is_directory=True)
        self.script["scenes"].append({"id": "end", "hold": 2, "lines": []})
        inputs.save(self.d / "script.json", self.script)
        inputs.save(self.d / "timing.json", {**self.timing, "end": []})
        path = self.d / "index.tsx"
        src = """
import script from './script.json';
import timing from './timing.json';
const mode = {dark:false};
const Pill = ({children}) => <b>{children}</b>;
const Hook = ({t}) => { if (t>0.3) mode.dark=true; return <div>Intro</div>; };
const End = () => <div style={{background:mode.dark?'#000':'#fff'}}><Pill>Second</Pill></div>;
export const v={id:'01-a', script,timing,scenes:{hook:Hook,end:End}};
"""
        def inspect(text):
            path.write_text(text)
            return edits.manifest(self.video, [str(path), str(self.d / "script.json"), str(self.d / "timing.json")])
        self.assertIsNone(inspect(src))
        self.assertIsNone(inspect(src.replace("const Hook", "const z=({fill})=>null;const Hook")))
        vector = src.replace("const mode = {dark:false};", """
import * as THREE from 'three';
const vec = new THREE.Vector3();
const angle = new THREE.Euler();
const at = (p: [number,number,number]) => {
  vec.set(p[0],p[1],p[2]).applyEuler(angle.set(0, 1, 0));
  return [vec.x, vec.y, vec.z];
};
""").replace("if (t>0.3) mode.dark=true;", "at([1,2,3]);").replace("mode.dark", "false")
        self.assertEqual(edits.changed(inspect(vector), inspect(vector.replace("Second", "Next"))), ["end"])
        for escape in [vector.replace("false?", "vec.x?"), vector.replace("p[2]", "...p"),
                       vector.replace("p[2]", "undefined"), vector.replace("p[2]", "p[3]"),
                       vector.replace("[number,number,number]", "number[]"),
                       vector.replace("[number,number,number]", "[number,number,number?]"),
                       vector.replace("from 'three'", "from './custom'"), vector.replace("return [vec.x", "return [vec")]:
            with self.subTest(escape=escape):
                self.assertIsNone(inspect(escape))

    @needs_parser
    def test_text_proof_follows_width_and_rejects_media_props(self):
        Path("scripts").symlink_to(WS / "scripts", target_is_directory=True)
        self.script["scenes"].append({"id": "end", "hold": 2, "lines": []})
        inputs.save(self.d / "script.json", self.script)
        inputs.save(self.d / "timing.json", {**self.timing, "end": []})
        path, extra = self.d / "index.tsx", self.d / "extra.tsx"
        source = """
import script from './script.json';
import timing from './timing.json';
import {Overlay, Shot} from './extra';
const Hook = () => <><Shot name="part" o={0.2}/><Overlay>Label</Overlay></>;
const End = () => <div><span>Last</span></div>;
export const v = {id:'01-a', script, timing, scenes:{hook: Hook, end: End}};
"""
        helper = """
import {Clip} from '../../../kits/explainer';
export const Shot = ({name, ...p}) => <Clip {...p} src={name} />;
const width = s => 5 + s.length * 12;
const Box = ({text, ex}) => <div><svg><line x2={ex} /></svg>{text}</div>;
export const Overlay = ({children}) => {
  const w = Math.min(width(children) + 10, 500);
  return <Box text={children} ex={w} />;
};
"""
        def inspect(a, b=helper):
            path.write_text(a)
            extra.write_text(b)
            return edits.manifest(self.video, list(map(str, (path, extra, self.d / "script.json", self.d / "timing.json"))))
        original = inspect(source)
        self.assertEqual(set(original["scenes"]), {"hook", "end"})
        self.assertEqual(edits.changed(original, inspect(source.replace("Label", "Wider"))), ["hook"])
        self.assertEqual(edits.changed(original, inspect(source.replace("Last", "Rest"))), ["end"])
        self.assertEqual(edits.changed(original, inspect(source.replace("0.2", "1"))), [])
        for change in ["save(s)", "sideEffect() + s.length", "s.length + shared"]:
            self.assertEqual(set(inspect(source, helper.replace("s.length", change))["scenes"]), {"end"})
        for change in ["<Clip vol={1} {...p}", "<Clip vol={volume} {...p}"]:
            self.assertIsNone(inspect(source, helper.replace("<Clip {...p}", change)))
        self.assertEqual(set(inspect(source, helper.replace("x2={ex}", "onLoad={send(ex)}"))["scenes"]), {"end"})
        self.assertEqual(set(inspect(source, helper.replace("x2={ex}", "x2={save(ex)}"))["scenes"]), {"end"})

    @needs_parser
    def test_muted_footage_step_labels_and_diagram_headings(self):
        Path("scripts").symlink_to(WS / "scripts", target_is_directory=True)
        self.script["scenes"].append({"id": "end", "hold": 2, "lines": []})
        inputs.save(self.d / "script.json", self.script)
        inputs.save(self.d / "timing.json", {**self.timing, "end": []})
        path = self.d / "index.tsx"
        pre = "import script from './script.json';\nimport timing from './timing.json';\n"
        post = """
const End = () => <div>End</div>;
const order = script.scenes.map((s) => s.id);
export const v = {id: '01-a', script, timing, scenes: {hook: Hook, end: End}};
"""
        def inspect(body):
            path.write_text(pre + body + post)
            return edits.manifest(self.video, [str(path), str(self.d / "script.json"), str(self.d / "timing.json")])
        for tag, kit in [("Clip", "ad"), ("Clip", "explainer"), ("Film", "app")]:
            source = ("import {" + tag + "} from '../../../kits/" + kit + "';\n"
                      "const Hook = () => <><" + tag + ' src="a.mp4" /><div>Here</div></>;')
            old = inspect(source)
            self.assertTrue(old)
            self.assertEqual(edits.changed(old, inspect(source.replace("Here", "There"))), ["hook"])
            self.assertTrue(inspect(source.replace("src=", "vol={0} src=")))
            for opts in ["vol={1}", "vol={ref}", "{...p}"]:
                self.assertIsNone(inspect(source.replace("src=", f"{opts} src=")))
            self.assertIsNone(inspect(source.replace("kits/", "unsafe/")))
            self.assertIsNone(inspect(source + "\nconst copy = " + tag + ";"))
            self.assertFalse(edits.changed(old, inspect(source.replace("a.mp4", "b.mp4"))))
        step = """const Hook = () => <Step says={[{at: 0.1, big: 'One', small: 'Two', em: 'Three'}]}
                  views={[{at: 0, shot: S.ask, y: 480, w: 500}]} />;"""
        old = inspect(step)
        for a, b in [("Two", "Words"), ("480", "470"), ("Three", "Four")]:
            self.assertEqual(edits.changed(old, inspect(step.replace(a, b))), ["hook"])
        for a, b in [("0.1", "0.3"), ("S.ask", "S.other")]:
            self.assertFalse(edits.changed(old, inspect(step.replace(a, b))))
        diagram = """import {sceneOf} from '../../../kits/diagram';
const Hook = sceneOf(T0, 'hook', 'Name', 'Subhead', World, view);"""
        old = inspect(diagram)
        self.assertEqual(edits.changed(old, inspect(diagram.replace("Name", "Title"))), ["hook"])
        for a, b in [("view", "pan"), ("World", "Board"), ("hook", "end"), ("kits/diagram", "kits/unsafe")]:
            self.assertFalse(edits.changed(old, inspect(diagram.replace(a, b))))

    @needs_parser
    def test_short_reuses_private_scene_under_its_own_clock(self):
        Path("scripts").symlink_to(WS / "scripts", target_is_directory=True)
        d = self.d.parent / "02-short"
        video = "sample/02-short"
        end = {"id": "end", "hold": 2, "lines": []}
        self.script["scenes"].append(end)
        inputs.save(self.d / "script.json", self.script)
        inputs.save(self.d / "timing.json", {**self.timing, "end": []})
        root = self.d / "index.tsx"
        source = """
import script from './script.json';
import timing from './timing.json';
const Hook = () => <div>Here</div>;
const End = () => <div>End</div>;
export const main: VideoDef = {id: '01-a', script, timing, scenes: {hook: Hook, end: End}};
"""
        root.write_text(source)
        script = {**self.script, "from": self.video, "scenes": [end, self.script["scenes"][0]]}
        inputs.save(d / "script.json", script)
        inputs.save(d / "timing.json", {**self.timing, "end": []})
        index = d / "index.tsx"
        exact = short.entry(self.video, "main", d.name, ["end", "hook"])
        index.write_text(exact)
        def inspect():
            files = [str(p / file) for p in [self.d, d] for file in ("index.tsx", "script.json", "timing.json")]
            return edits.manifest(video, files)
        before = inspect()
        self.assertEqual(before["scenes"]["hook"]["start"], 72)
        self.assertEqual(before["scenes"]["end"]["start"], 0)
        root.write_text(source.replace("Here", "There"))
        self.assertEqual(edits.changed(before, inspect()), ["hook"])
        # A third private scene belongs to the parent only. Its text edits
        # must not force every independently narrated Short to render again.
        plus = source.replace("const End", "const Extra = () => <div>Parent only</div>;\nconst End")
        plus = plus.replace("end: End", "end: End, extra: Extra")
        root.write_text(plus)
        inputs.save(self.d / "script.json", {**self.script, "scenes": [*self.script["scenes"], {**end, "id": "extra"}]})
        inputs.save(self.d / "timing.json", {**self.timing, "end": [], "extra": []})
        previous = inspect()
        root.write_text(plus.replace("Parent only", "Updated parent"))
        current = inspect()
        raw = Path("previous.mp4")
        raw.write_bytes(b"untouched")
        key = inputs.stamp(raw)
        with patch.object(edits.splice, "windows", side_effect=AssertionError("only a parent scene changed")):
            self.assertEqual(edits.replacement(video, raw, key, previous, current, None), ("", 0))
            self.assertIsNone(edits.replacement(video, raw, None, previous, current, None))
            root.write_text(plus.replace("Parent only", "{new Date().getFullYear()}"))
            self.assertIsNone(edits.replacement(video, raw, key, previous, inspect(), None))
            self.assertIsNone(edits.replacement(video, raw, key, before, current, None))
        inputs.save(self.d / "script.json", self.script)
        inputs.save(self.d / "timing.json", {**self.timing, "end": []})
        root.write_text(source.replace("Here", "There"))
        index.write_text(exact.replace("end: S.end", "end: S.hook"))
        self.assertIsNone(inspect())
        index.write_text(exact)
        root.write_text(source + "const {scenes} = main;")
        self.assertIsNone(inspect())
        root.write_text(source)
        inputs.save(d / "timing.json", {"end": [], "hook": [{**self.clip, "dur": 1.2}, self.row[1]]})
        self.assertFalse(edits.changed(before, inspect()))

    def test_story_context_counts_rendered_frames_and_keeps_only_the_edit(self):
        scenes = {str(i): {"start": i * 30, "end": i * 30 + 30, "hash": i} for i in range(6)}
        video = {"base": "test", "total": 180, "scenes": scenes}
        spans = [(0, 30), (60, 90), (150, 180)]
        self.assertEqual(edits.capture_ranges(self.video, video, spans), spans)
        inputs.save(self.d / "script.json", {**self.script, "type": "story"})
        self.assertEqual(edits.capture_ranges(self.video, video, spans), [(0, 60), (30, 120), (120, 180)])
        old = {**video, "scenes": {**scenes, "2": {**scenes["2"], "hash": -1}}}
        raw = Path("raw.mp4")
        raw.write_bytes(b"original")

        def render(option, span):
            self.assertEqual((option, span), ("--patch-frames", "30:120"))
            return ""

        def trim(src, ranges, out, *, rendered):
            self.assertEqual([(a, b) for a, b, _ in ranges], [(60, 90)])
            self.assertEqual(rendered, [(30, 120)])
            out.write_bytes(b"result")

        with patch.object(splice, "windows", return_value=[(60, 90)]), patch.object(splice, "splice_many", side_effect=trim):
            stats = {}
            self.assertEqual(edits.replacement(self.video, raw, inputs.stamp(raw), old, video, render, stats), ("", 90))
            self.assertEqual(stats["frames_replaced"], 30)
            self.assertEqual(stats["replacement_ranges"], [(60, 90)])
        with patch.object(splice, "windows", return_value=[(30, 120)]):
            self.assertIsNone(edits.replacement(self.video, raw, inputs.stamp(raw), old, video, render))

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg required")
    def test_replace_closed_picture_groups_with_continuous_audio(self):
        try:
            import av
        except ImportError:
            self.skipTest("PyAV unavailable, local edits will fall back to full render")
        original, patch, out = (Path(name + ".mp4") for name in ("original", "new", "result"))
        opts = ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-g", "15", "-keyint_min", "15", "-sc_threshold", "0"]
        stitch.ffmpeg("-f", "lavfi", "-i", "color=red:s=160x96:r=30:d=2", "-f", "lavfi", "-i", "sine=d=2",
                      *opts, "-c:a", "aac", original)
        self.assertEqual(splice.window(original, 16, 28, 60), (15, 30))
        self.assertEqual(splice.window(original, 14, 16, 60), (0, 30))
        with self.assertRaises(splice.Incompatible):
            splice.window(original, 14, 16, 61)
        def decode(path, track):
            with av.open(str(path)) as c:
                return [(f.pts * f.time_base, hashlib.sha256(f.to_ndarray().tobytes()).digest())
                        for f in c.decode(**{track: 0})]
        for width in (192, 160):
            stitch.ffmpeg("-f", "lavfi", "-i", f"color=blue:s={width}x96:r=30:d=0.5", *opts, patch)
            if width != 160:
                with self.assertRaises(splice.Incompatible):
                    splice.splice(original, patch, out, 15, 30)
        with self.assertRaises(splice.Incompatible):
            splice.splice(original, patch, out, 16, 31)
        splice.splice(original, patch, out, 15, 30)
        self.assertEqual(decode(original, "audio"), decode(out, "audio"))
        before, after = decode(original, "video"), decode(out, "video")
        self.assertEqual(len(after), 60)
        self.assertEqual([t for t, _ in before], [t for t, _ in after])
        self.assertEqual([i for i in range(60) if before[i] != after[i]], list(range(15, 30)))

        self.assertEqual(splice.windows(original, [(48, 51), (2, 4)], 60), [(0, 15), (45, 60)])
        self.assertEqual(splice.windows(original, [(3, 10), (34, 41)], 60), [(0, 45)])
        splice.splice_many(original, [(0, 15, patch), (45, 60, patch)], out)
        after = decode(out, "video")
        self.assertEqual(len(after), 60)
        self.assertEqual([i for i in range(60) if before[i] != after[i]], [*range(15), *range(45, 60)])
        self.assertEqual([t for t, _ in before], [t for t, _ in after])
        self.assertEqual(decode(original, "audio"), decode(out, "audio"))
        with self.assertRaises(splice.Incompatible):
            splice.splice_many(original, [(15, 30, patch), (15, 30, patch)], out)
        # Guard frames from neighboring IDRs must be discarded, even when
        # the encoder reorders frames. Keep the timestamps and all AAC intact.
        broad = Path("wide.mp4")
        stitch.ffmpeg("-f", "lavfi", "-i", "testsrc2=s=160x96:r=30:d=1.5", *opts, broad)
        middle = decode(broad, "video")
        for first in (15, 30):
            end = first + 15
            splice.splice_many(original, [(first, end, broad)], out, rendered=[(first - 15, end + 15)])
            after = decode(out, "video")
            self.assertEqual(after[:first] + after[end:], before[:first] + before[end:])
            self.assertEqual([h for _, h in after[first:end]], [h for _, h in middle[15:30]])
            self.assertEqual([t for t, _ in before], [t for t, _ in after])
            self.assertEqual(decode(original, "audio"), decode(out, "audio"))
        for limits in ([], [(2, 47)], [(0, 44)], [(16, 61)]):
            with self.assertRaises(splice.Incompatible):
                splice.splice_many(original, [(15, 30, broad)], out, rendered=limits)
        splice.splice_many(original, [(0, 15, patch), (45, 60, patch)], out)
        after = decode(out, "video")

        # Test the build-side command, single promotion and temporary-file cleanup too.
        def render(opt, spans):
            self.assertEqual((opt, spans), ("--patch-frames", "0:15,45:60"))
            for span in spans.split(","):
                dst = Path(f"out/previews/{self.video}/replace-{span.replace(':', '-')}.mp4")
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(patch, dst)
            return ""
        rows = {"intro": {"start": 0, "end": 12, "hash": 1}, "exit": {"start": 46, "end": 60, "hash": 2}}
        initial = {"total": 60, "base": "same", "scenes": rows}
        changed = {**initial, "scenes": {k: {**r, "hash": 3} for k, r in rows.items()}}
        def mixed_capture(*args):
            render(*args)
            raise splice.Incompatible("capture changed")
        self.assertIsNone(edits.replacement(self.video, original, inputs.stamp(original), initial, changed, mixed_capture))
        self.assertEqual(decode(original, "video"), before)
        self.assertFalse(list(Path("out/previews").rglob("replace-*.mp4")))
        self.assertEqual(edits.replacement(self.video, original, inputs.stamp(original), initial, changed, render), ("", 30))
        self.assertFalse(list(Path("out/previews").rglob("replace-*.mp4")))
        self.assertEqual(decode(original, "video"), after)
        self.assertEqual(decode(original, "audio"), decode(out, "audio"))

    def test_changed_audio_and_two_pass_order(self):
        for c in self.row:
            c["audioHash"] = "outdated"
        order = []
        def mock_heard(path, lang, big=False):
            order.append((path.name, big))
            return [("Hello!" if path.name == "one.wav" else "Welcome.", 0.1, 0.5)] if big else []
        with patch.object(align, "heard", mock_heard):
            self.assertEqual(align.transcribe(self.video, self.script, self.timing, "en"), 2)
            self.assertEqual(align.transcribe(self.video, self.script, self.timing, "en"), 0)
        self.assertEqual(order, [("one.wav", False), ("two.wav", False), ("one.wav", True), ("two.wav", True)])

    def test_mlx_window_reuse_is_private_and_exact(self):
        from types import SimpleNamespace
        hits = []

        def encode(mel):
            hits.append(mel.copy())
            return object()

        model = SimpleNamespace(encoder=encode)
        holder = SimpleNamespace(get_model=lambda path, dtype: model)
        core = SimpleNamespace(float16=np.float16)
        # Test the installed library's call contract without requiring MLX on Linux.
        modules = {"mlx": SimpleNamespace(core=core), "mlx.core": core,
                   "mlx_whisper.transcribe": SimpleNamespace(ModelHolder=holder)}

        def fake(audio, **kwargs):
            self.assertEqual(kwargs["language"], "en")
            self.assertTrue(kwargs["word_timestamps"])
            self.assertFalse(kwargs["condition_on_previous_text"])
            a = model.encoder(audio)
            self.assertIs(model.encoder(audio.copy()), a)
            self.assertIsNot(model.encoder(audio + 1), a)
            self.assertIsNot(model.encoder(audio), a)  # only the last window is retained
            self.assertIsNot(model.encoder(audio.view(np.int16)), a)
            self.assertIsNot(model.encoder(audio.view(np.int16).reshape(2, 2)), a)
            raise RuntimeError("stopped")

        library = SimpleNamespace(__version__="0.4.3", transcribe=fake)
        with patch.dict(sys.modules, modules), patch.dict(os.environ, VIDEO_WHISPER_REUSE="1"):
            with self.assertRaisesRegex(RuntimeError, "stopped"):
                align.mlx_transcript(library, np.zeros(4, dtype=np.float16), "en", "medium.en")
            self.assertIs(model.encoder, encode)
            self.assertEqual(len(hits), 5)
            library.transcribe = lambda *args, **kwargs: model.encoder
            self.assertIs(align.mlx_transcript(library, None, "en", "small"), encode)
            with patch.dict(os.environ, VIDEO_WHISPER_REUSE="0"):
                self.assertIs(align.mlx_transcript(library, None, "es", "medium"), encode)
            library.__version__ = "unknown"
            self.assertIs(align.mlx_transcript(library, None, "es", "medium"), encode)

    def test_alignment_batches_finish_in_input_order_and_restart(self):
        other = "sample/02-b"
        shutil.copytree(self.d, Path("src/videos") / other)
        shutil.copytree(self.audio, Path("public/audio") / other)
        a = self.d / "timing.json"
        b = Path("src/videos") / other / "timing.json"
        original = b.read_bytes()
        events = []

        def listen(path, lang, big=False):
            events.append((path.parent.name, big))
            if not big:
                return []
            if path.parent.name == "02-b" and len(events) == 7:
                raise InterruptedError()
            return [("Hello!" if path.name == "one.wav" else "Welcome.", 0.1, 0.5)]

        with patch.object(sys, "argv", ["align", self.video, other]), patch.object(align, "heard", listen):
            with self.assertRaises(InterruptedError):
                align.main()
            self.assertEqual(events, [("01-a", False)] * 2 + [("02-b", False)] * 2 +
                             [("01-a", True)] * 2 + [("02-b", True)])
            self.assertIn("audioHash", inputs.read(a)["hook"][0])
            self.assertEqual(b.read_bytes(), original)  # never publish the first pass
            first = a.read_bytes()
            align.main()
            self.assertEqual(a.read_bytes(), first)
            self.assertEqual(b.read_bytes(), first)
            self.assertEqual(events[7:], [("02-b", False)] * 2 + [("02-b", True)] * 2)
            align.main()
            self.assertEqual(len(events), 11)

    def test_recording_prunes_only_after_alignment_completes(self):
        old = self.audio / "hook-0-1234abcd.wav"
        shutil.copyfile(self.audio / "one.wav", old)
        inputs.save(self.d / "script.json", {**self.script, "recording": "voice.wav"})
        path = self.d / "timing.json"
        inputs.save(path, {"hook": [{"file": old.name}]})
        with patch.object(sys, "argv", ["align", self.video]), \
                patch.object(align, "from_recording", return_value=self.timing), \
                patch.object(align, "heard", return_value=[("Hello!", 0.1, 0.5)]):
            original = path.read_bytes()
            with patch.object(check, "write_timing", side_effect=InterruptedError):
                with self.assertRaises(InterruptedError):
                    align.main()
            self.assertEqual(path.read_bytes(), original)
            self.assertTrue(old.is_file())
            align.main()
            self.assertFalse(old.exists())
            self.assertEqual(inputs.read(path)["hook"][0]["file"], "one.wav")

    def test_legacy_then_changed_take(self):
        path = self.audio / "one.wav"
        sf.write(path, np.zeros(16000), 16000)
        with patch.object(align, "heard", return_value=[]) as hear, patch.object(align, "retake", return_value=None) as retry:
            self.assertEqual(align.transcribe(self.video, self.script, self.timing, "en"), 2)
            self.assertEqual(hear.call_count, 4)
            self.assertEqual(self.clip["audioHash"], inputs.content(path))
            self.assertTrue(self.clip["missed"])
            self.assertEqual(align.transcribe(self.video, self.script, self.timing, "en"), 0)
            retry.assert_not_called()
            sf.write(path, np.ones(16000) * 0.1, 16000)
            self.assertEqual(align.transcribe(self.video, self.script, self.timing, "en"), 1)
            retry.assert_called_once()
            self.assertEqual(self.clip["audioHash"], inputs.content(path))

    def test_google_interrupted_join(self):
        self.script.update(google={"voice": "Charon"}, recording="voice.wav")
        inputs.save(self.d / "script.json", self.script)
        take = (self.audio / "one.wav").read_bytes()
        sf.write(self.audio / "two.wav", np.zeros(16000), 16000)
        replacement = (self.audio / "two.wav").read_bytes()
        wav = self.d / "voice.wav"
        with patch.dict(os.environ, VIDEO_OFFLINE="0"), patch.object(voice, "project", return_value="local"), \
                patch.object(voice, "sound", return_value=(0, 100)), patch.object(voice, "speak", side_effect=[take, replacement]) as send:
            voice.take(self.video)
            self.assertEqual(wav.read_bytes(), take)
            next((Path("out/voice") / self.video).glob("*.wav")).unlink()
            with patch.object(voice, "join", side_effect=RuntimeError("stopped")):
                with self.assertRaisesRegex(RuntimeError, "stopped"):
                    voice.take(self.video)
            self.assertEqual(wav.read_bytes(), take)
            with patch.dict(os.environ, VIDEO_OFFLINE="1"):
                voice.take(self.video)
                voice.take(self.video)
            self.assertEqual(wav.read_bytes(), replacement)
            self.assertEqual(send.call_count, 2)

    def test_one_heard_word_cannot_cover_two_occurrences(self):
        for line, heard, missing in [
            ("Very very hot.", "very hot", ["very"]),
            ("Very hot and very dry.", "very hot and dry", ["very"]),
            ("Very very hot.", "veryvery hot", []),
            ("Here is one. Here is two.", "Here's one. Here's two.", []),
            ("Here is one. Here is two.", "Here's one. Here two.", ["is"]),
            ("Cache cache", "cash", ["cache"]),
            ("M L flow logger on a G P U", "MLflowLogger on a GPU", []),
            ("S P Y lives in the US.", "SPY lives in the U .S.", []),
            ("The data set and the dataset", "the dataset and the data set", []),
            ("No, no lo hagas.", "no lo hagas", ["no"]),
            ("Twenty twenty.", "2020", []),
        ]:
            with self.subTest(line=line, heard=heard):
                self.assertEqual(align.missed(line, [(w, 0, 0) for w in heard.split()]), missing)

    def test_unmarked_language_is_english(self):
        for clip in self.row:
            clip["audioHash"] = inputs.content(self.audio / clip["file"])
        with patch.object(align, "heard", return_value=[("Hello!", 0.2, 0.3), ("Welcome.", 0.3, 0.4)]) as hear:
            self.assertEqual(align.transcribe(self.video, self.script, self.timing, "en"), 0)
            self.assertEqual(align.transcribe(self.video, self.script, self.timing, "es"), 2)
            self.assertEqual(align.transcribe(self.video, self.script, self.timing, "es"), 0)
            self.assertEqual(hear.call_count, 2)
            self.assertEqual(self.clip["speechLang"], "es")
            self.assertEqual(align.transcribe(self.video, self.script, self.timing, "en"), 2)

    def test_unmarked_tts_cannot_silently_switch_language(self):
        with patch.object(tts, "read", return_value=(np.zeros(16000), 16000)) as speak, \
                patch.object(sys, "argv", ["tts", self.video]):
            tts.main()
            self.assertEqual(speak.call_count, 2)
            old = inputs.read(self.d / "timing.json")
            for clip in old["hook"]:
                clip.pop("speakerHash")
            inputs.save(self.d / "timing.json", old)
            shutil.rmtree("out/build")
            self.script["lang"] = "es"
            inputs.save(self.d / "script.json", self.script)
            tts.main()
            self.assertEqual(speak.call_count, 4)
            self.assertEqual(speak.call_args.args[3], "es")
            shutil.rmtree("out/build")
            tts.main()  # the take itself now proves the language, even before alignment
            self.assertEqual(speak.call_count, 4)

    def test_language_migration_preserves_old_takes_and_selected_libra_seed(self):
        with patch.object(tts, "read", return_value=(np.zeros(16000), 16000)) as speak, \
                patch.object(sys, "argv", ["tts", self.video]):
            tts.main()
            path = self.d / "timing.json"
            old = inputs.read(path)
            for c in old["hook"]:
                c.pop("speakerHash")
            old["hook"][0]["seed"] = 2
            inputs.save(path, old)
            name = old["hook"][0]["file"]
            saved = (self.audio / name).read_bytes()
            self.script["lang"] = "es"
            inputs.save(self.d / "script.json", self.script)
            shutil.rmtree("out/build")
            speak.reset_mock()
            speak.return_value = (np.ones(10000) * 0.2, 16000)
            tts.main()
            self.assertEqual(speak.call_args_list[0].args[-2:], ("es", 2))
            self.assertEqual(speak.call_count, 2)
            self.assertTrue(saved != (self.audio / name).read_bytes())
            self.assertEqual(inputs.read(path)["hook"][0]["seed"], 2)
            [backup] = (Path("out/voice-backups") / self.video).iterdir()
            self.assertEqual(inputs.read(backup / "timing.json"), old)
            self.assertTrue(saved == (backup / name).read_bytes())
            tts.main()
            self.assertEqual(speak.call_count, 2)
            self.assertEqual(list(backup.parent.iterdir()), [backup])

    def test_missing_timeline_cannot_certify_unknown_voice_files(self):
        with patch.object(tts, "read", return_value=(np.zeros(16000), 16000)) as speak, \
                patch.object(sys, "argv", ["tts", self.video]):
            tts.main()
            path = self.d / "timing.json"
            blocks = inputs.read(path)["hook"]
            old = {c["file"]: inputs.content(self.audio / c["file"]) for c in blocks}
            path.unlink()
            shutil.rmtree("out/build")
            self.script["lang"] = "es"
            inputs.save(self.d / "script.json", self.script)
            speak.reset_mock()
            speak.return_value = (np.ones(10000) * 0.2, 16000)
            tts.main()
            self.assertEqual(speak.call_count, 2)
            [backup] = (Path("out/voice-backups") / self.video).iterdir()
            self.assertFalse((backup / "timing.json").exists())
            for name, key in old.items():
                self.assertEqual(inputs.content(backup / name), key)
                self.assertNotEqual(inputs.content(self.audio / name), key)
            tts.main()
            self.assertEqual(speak.call_count, 2)

    def test_speaker_survives_output_cleanup(self):
        with patch.object(tts, "read", return_value=(np.zeros(16000), 16000)) as speak, \
                patch.object(sys, "argv", ["tts", self.video]):
            tts.main()
            shutil.rmtree("out/build")
            tts.main()
            self.assertEqual(speak.call_count, 2)
            shutil.rmtree("out/build")
            self.script["lang"] = "es"
            inputs.save(self.d / "script.json", self.script)
            tts.main()
            self.assertEqual(speak.call_count, 4)
            Path("voices").mkdir()
            model = Path("voices/Guide.safetensors")
            model.write_bytes(b"old")
            self.script.update(lang="en", voice="Guide")
            inputs.save(self.d / "script.json", self.script)
            tts.main()
            shutil.rmtree("out/build")
            model.write_bytes(b"new")
            tts.main()
            self.assertEqual(speak.call_count, 8)

    def test_line_insertions_and_deletion(self):
        calls = []
        def speak(text, *_args):
            calls.append(text)
            return np.sin(np.arange(16000) * (len(calls) * 0.01)) * 0.2, 16000
        with patch.object(tts, "read", speak), patch.object(sys, "argv", ["tts", self.video]):
            tts.main()
            prior = inputs.read(self.d / "timing.json")
            for c, original in zip(prior["hook"], self.row):
                c.update(words=original["words"], missed=[], audioHash=inputs.content(self.audio / c["file"]))
            inputs.save(self.d / "timing.json", prior)
            self.script["scenes"][0]["lines"].insert(0, "New.")
            inputs.save(self.d / "script.json", self.script)
            tts.main()
            self.assertEqual(calls, ["Hello!", "Welcome.", "New."])
            row = inputs.read(self.d / "timing.json")["hook"]
            self.assertEqual([c["audioHash"] for c in row[1:]], [c["audioHash"] for c in prior["hook"]])
            (self.audio / row[-1]["file"]).unlink()
            tts.main()
            self.assertEqual(calls[-1], "Welcome.")
            self.assertNotIn("words", inputs.read(self.d / "timing.json")["hook"][-1])

    def test_rate_limit_and_offline(self):
        with patch("urllib.request.urlopen") as send, patch("time.sleep") as delay:
            with self.assertRaises(SystemExit):
                voice_http.request(None, "test", 1)
            send.assert_not_called()
            with patch.dict(os.environ, VIDEO_OFFLINE="0"):
                send.side_effect = [HTTPError("offline", 429, "busy", {"Retry-After": "3"}, None), "ok"]
                self.assertEqual(voice_http.request(None, "test", 1), "ok")
                delay.assert_called_once_with(3)
                send.side_effect = TimeoutError()
                with self.assertRaises(TimeoutError):
                    voice_http.request(None, "test", 1)
                self.assertEqual(send.call_count, 3)

    def test_dependency_and_media_identity(self):
        Path("voices").mkdir()
        self.script["voice"] = "Self"
        inputs.save(self.d / "script.json", self.script)
        initial = inputs.voice_key(self.video)
        Path("voices/Other.safetensors").write_bytes(b"other")
        self.assertEqual(inputs.voice_key(self.video), initial)
        Path("voices/Self.safetensors").write_bytes(b"replacement")
        self.assertNotEqual(inputs.voice_key(self.video), initial)
        self.script["recording"] = "voice.wav"
        inputs.save(self.d / "script.json", self.script)
        initial = inputs.voice_key(self.video)
        Path("voices/Self.safetensors").write_bytes(b"new speaker")
        self.assertEqual(inputs.voice_key(self.video), initial)
        (self.d / "voice.wav").write_bytes(b"recording")
        self.assertNotEqual(inputs.voice_key(self.video), initial)
        shared = Path("src/videos/sample/_shared.tsx")
        shared.write_text("export const x = 1;")
        files = [str(self.d / "index.tsx"), str(shared)]
        before = inputs.source_key(files)
        shared.write_text("export const x = 2;")
        self.assertNotEqual(inputs.source_key(files), before)
        public = inputs.public_key()
        asset = Path("public/banner.png")
        asset.write_bytes(b"a")
        self.assertNotEqual(inputs.public_key(), public)
        ts = asset.stat().st_mtime_ns
        public = inputs.public_key()
        replacement = asset.with_suffix(".tmp")
        replacement.write_bytes(b"b")
        os.utime(replacement, ns=(ts, ts))
        replacement.replace(asset)
        self.assertNotEqual(inputs.public_key(), public)

    def test_soundtrack_boundaries_and_invalidation(self):
        entry = self.d / "index.tsx"
        names = [str(entry)]
        def render_key():
            return inputs.render_key(self.video, names, inputs.source_key(names), inputs.public_key())
        with patch.dict(os.environ, VIDEO_SCORE="1"):
            self.assertEqual(inputs.render_env(self.video, names)["VIDEO_SCORE"], "1")
            first = render_key()
            mixer = Path("scripts/score.py")
            mixer.parent.mkdir()
            mixer.write_text("# changed")
            self.assertNotEqual(first, render_key())
            before = render_key()
            with patch.dict(os.environ, VIDEO_SCORE="0"):
                self.assertNotEqual(before, render_key())
                self.assertEqual(inputs.render_env(self.video, names)["VIDEO_SCORE"], "0")
            for src in ("<Video />", "<Audio />", "<OffthreadVideo />", "<Film src={f} vol={0.14} />",
                        "import {Audio as Track} from '@remotion/media'"):
                entry.write_text(src)
                self.assertEqual(inputs.render_env(self.video, names)["VIDEO_SCORE"], "0", src)
            entry.write_text("<Film src={f} />")
            self.assertEqual(inputs.render_env(self.video, names)["VIDEO_SCORE"], "1")

    def test_scoped_art_and_resolution(self):
        entry = self.d / "index.tsx"
        shared = self.d.parent / "_shared.tsx"
        shared.write_text("const bg = 'art/other/base.jpg';")
        files = [str(entry), str(shared)]
        def key():
            return inputs.render_key(self.video, files, inputs.source_key(files), inputs.public_key())
        self.assertEqual(inputs.art_scope(self.video, files), ["other", "sample"])
        saved = key()
        (self.d.parent / "02-new").mkdir()
        for name in ("other", "sample", "unrelated"):
            Path(f"public/art/{name}").mkdir(parents=True)
        unrelated = Path("public/art/unrelated/new.jpg")
        unrelated.write_bytes(b"image")
        self.assertEqual(saved, key())
        Path("public/art/other/base.jpg").write_bytes(b"art")
        self.assertNotEqual(saved, key())
        saved = key()
        (self.d.parent / "01-a.ts").write_text("export const shadow = 1")
        self.assertNotEqual(saved, key())
        shared.write_text("const img = getStaticFiles()[0];")
        self.assertIsNone(inputs.art_scope(self.video, files))
        saved = key()
        unrelated.write_bytes(b"new")
        self.assertNotEqual(saved, key())
        saved = key()
        browser = Path("node_modules/.remotion/chrome-headless-shell/v2/VERSION")
        browser.parent.mkdir(parents=True)
        browser.write_text("2")
        self.assertNotEqual(saved, key())

    def test_review_tied_to_part_and_exact_visual_findings(self):
        report = self.video + ": qc: 1 problem(s)  (7.0 s, -16 LUFS)\n  flicker from 2 s to 3 s"
        path = Path("review.json")
        with self.assertRaisesRegex(RuntimeError, "QC failed"):
            build.reviewed(self.video, "original", report, path, True)
        form = inputs.read(path)
        form["findings"][0]["reason"] = "The countdown digits change on every frame."
        inputs.save(path, form)
        with self.assertRaisesRegex(RuntimeError, "QC failed"):
            build.reviewed(self.video, "original", report, path, False)
        self.assertIn("countdown", build.reviewed(self.video, "original", report, path, True))
        with self.assertRaisesRegex(RuntimeError, "QC failed"):
            build.reviewed(self.video, "replaced", report, path, True)
        for bad in ["no sound track", "loudness 0", "file lasts 5 s", "silence from 0 s to 4 s"]:
            self.assertIsNone(build.reviewed(self.video, "original", report.split("flicker")[0] + bad, path, True))

    def test_qc_rejects_truncated_picture_even_when_audio_covers_it(self):
        raw = b"\0" * (3 * 2 * 70)
        with self.assertRaisesRegex(RuntimeError, "decoded 70 frames, expected 78"):
            qc.blocks(io.BytesIO(raw), 3, 2, 30, expected=78)
        self.assertEqual(qc.blocks(io.BytesIO(raw), 3, 2, 30, expected=70)[0], [])

    @unittest.skipUnless(shutil.which("ffprobe") and shutil.which("ffmpeg"), "needs FFmpeg")
    def test_qc_only_exempts_math_recap_starting_at_its_actual_frame(self):
        part = stitch.part_path(self.video)
        part.parent.mkdir(parents=True, exist_ok=True)
        stitch.ffmpeg("-f", "lavfi", "-i", "color=red:s=160x96:r=30:d=1",
                      "-f", "lavfi", "-i", "color=blue:s=160x96:r=30:d=6",
                      "-f", "lavfi", "-i", "sine=f=1000:r=48000:d=7,volume=5.1dB",
                      "-filter_complex", "[0:v][1:v]concat=n=2:v=1:a=0[pic]", "-map", "[pic]",
                      "-map", "2:a", "-c:v", "libx264", "-crf", "14", "-c:a", "aac", part)

        def run(last, frame, **options):
            inputs.save(self.d / "script.json", dict(pace=[0, 0, 0], scenes=[
                dict(id="hook", hold=frame / 30), dict(id=last, hold=7 - frame / 30)], **options))
            inputs.save(self.d / "timing.json", {"hook": [], last: []})
            with contextlib.redirect_stdout(io.StringIO()) as report:
                errors = qc.qc(self.video)
            return errors, report.getvalue()

        errors, text = run("recap", 30)
        self.assertEqual(errors, 0, text)
        self.assertNotIn("almost nothing moves", text)
        errors, text = run("recap", 31)
        self.assertEqual(errors, 1, text)
        self.assertIn("picture frozen from 1.0 s to 7.0 s, in scene hook", text)
        for last, kind in [("doses", {}), ("recap", {"type": "explainer"})]:
            errors, text = run(last, 30, **kind)
            self.assertEqual(errors, 1, text)
            self.assertIn("picture frozen", text)
            self.assertIn("almost nothing moves", text)
            self.assertIn("in scene " + last, text)

    def test_visual_failure_is_replayed_never_promoted_automatically(self):
        opts = argparse.Namespace(force=False, verbose=False, review_qc=False)
        job = build.Build(self.video, opts)
        example = Path("out/flicker/sample/01-a-1.0.jpg")
        example.parent.mkdir(parents=True)
        example.write_bytes(b"strip")
        report = f"{self.video}: qc: 1 problem(s)  (2.6 s)\n  flicker from 1 to 2: see {example}\n"
        def failed(cmd, stdout, **opts):
            stdout.write(report.encode())
            return subprocess.CompletedProcess(cmd, 1)
        def run(key="pass-1"):
            with self.assertRaisesRegex(RuntimeError, "QC failed"):
                job.command("qc", "dummy", qc_key=key)
            self.assertFalse(job.path.exists())
        with patch.object(subprocess, "run", side_effect=failed) as call:
            run()
            run()
            self.assertEqual(call.call_count, 1)
            example.write_bytes(b"changed")
            run()
            run("pass-2")
            self.assertEqual(call.call_count, 3)
            opts.force = True
            run("pass-2")
            self.assertEqual(call.call_count, 4)
            opts.force = False
            opts.review_qc = True
            run("pass-2")
            review_path = job.log / "qc-review.json"
            review = inputs.read(review_path)
            review["findings"][0]["reason"] = "Reviewed effect."
            inputs.save(review_path, review)
            opts.review_qc = False
            run("pass-2")
            opts.review_qc = True
            self.assertIn("Reviewed effect.", job.command("qc", "dummy", qc_key="pass-2"))
            self.assertEqual(call.call_count, 4)
            report = f"{self.video}: qc: 1 problem(s)  (2.6 s)\n  no sound track\n"
            for _ in range(2):
                with self.assertRaisesRegex(RuntimeError, "no sound track"):
                    job.command("qc", "dummy", qc_key="audio-changed")
            self.assertEqual(call.call_count, 6)

    def test_failure_drains_previous_qc(self):
        args = argparse.Namespace(videos=[self.video, "sample/02-b"], force=False, verbose=False, offline=True,
                                  voice_only=False, plan=False, parts_only=False)
        inputs.save(self.d.parent / "02-b/script.json", self.script)
        with patch.object(build, "narrate"), patch.object(build.Build, "prepare", side_effect=[None, RuntimeError("type error")]), \
                patch.object(build.Build, "finish", side_effect=RuntimeError("QC error")), patch.object(stitch, "assemble") as join:
            with self.assertRaisesRegex(RuntimeError, "type error\nQC error"):
                build.run(args)
            join.assert_not_called()

    def test_forced_build_preserves_previous_join_membership(self):
        args = argparse.Namespace(videos=[self.video], force=True, verbose=False, offline=True, plan=False,
                                  voice_only=False, parts_only=False)
        with patch.object(build, "narrate"), patch.object(build.Build, "prepare"), patch.object(build.Build, "finish"), \
                patch.object(stitch, "assemble") as assemble:
            build.run(args)
            self.assertEqual(assemble.call_args.args[:2], ("sample", False))

    def test_preview_never_hides_errors(self):
        opts = argparse.Namespace(video=self.video, file="index.tsx", fresh=False, picks=[],
                                  check_only=True, compact=False, changed=False, strict=True)
        with patch.object(scenes, "typecheck", return_value=[str(self.d / "index.tsx")]), \
                patch.object(scenes.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "2 layout problem(s), 0 dead stretch(es)\n")) as run:
            self.assertEqual(scenes.run(opts), 1)
            self.assertEqual(scenes.run(opts), 1)
            self.assertEqual(run.call_count, 1)
            inputs.save(self.d / "timing.json", {})
            with self.assertRaises(SystemExit):
                scenes.run(opts)

    def test_preview_keeps_editorial_failures_visible_while_checking_layout(self):
        self.script.update(type="story", case="fiction")
        inputs.save(self.d / "script.json", self.script)
        src = self.d / "index.tsx"
        src.write_text(src.read_text().replace("scenes:", "look: STORY, scenes:"))
        self.assertEqual(check.findings(self.video), (0, 1))
        self.assertEqual(check.check(self.video), 1)
        opts = scenes.options().parse_intermixed_args([self.video, "index.tsx", "--check-only"])
        result = subprocess.CompletedProcess([], 0, "0 layout problem(s), 0 dead stretch(es)\n")
        with patch.object(scenes, "typecheck", return_value=[str(src)]), \
                patch.object(scenes.subprocess, "run", return_value=result) as run:
            self.assertEqual(scenes.run(opts), 1)
            self.assertEqual(scenes.run(opts), 1)
            self.assertEqual(self.log.getvalue().count("Script review failed"), 2)
            self.assertEqual(run.call_count, 1)
            self.script.update(case="real")
            inputs.save(self.d / "script.json", self.script)
            with self.assertRaisesRegex(SystemExit, "sources"):
                scenes.run(opts)
            self.assertEqual(run.call_count, 1)

    def test_foreground_previews_preserve_failures_and_restart_on_a_change(self):
        parser = scenes.options()
        args = parser.parse_intermixed_args([self.video, "index.tsx", "--session"])
        requests = "hook#1 --compact\nhook --strict\n--all --changed\n:quit\nhook:1\n"
        with patch.object(sys, "stdin", io.StringIO(requests)), patch.object(sys, "stderr", io.StringIO()), \
                patch.object(scenes, "run", side_effect=[0, SystemExit("invalid cue"), 0]) as runner:
            self.assertEqual(scenes.session(parser, args), 1)
            first, second, third = runner.call_args_list
            self.assertEqual(first.args[0].picks, ["hook#1"])
            self.assertTrue(second.args[0].strict)
            self.assertEqual(third.args[0].picks, [])
            self.assertTrue(third.args[0].changed)
            self.assertIs(first.args[1], third.args[1])
            self.assertEqual(self.log.getvalue().count("Preview status 0"), 2)
        with contextlib.closing(scenes.Session()) as worker, \
                patch.object(edits, "manifest", side_effect=["a", "b", "c"]) as analyze:
            observed = [worker.manifest(self.video, [], key, fresh) for key, fresh in
                        [("one", False), ("one", False), ("two", False), ("two", True)]]
            self.assertEqual(observed, ["a", "a", "b", "c"])
            self.assertEqual(analyze.call_count, 3)

    def test_preview_session_rejects_a_receipt_for_other_picks(self):
        opts = scenes.options().parse_intermixed_args([self.video, "index.tsx", "hook#1", "--check-only"])
        result = subprocess.CompletedProcess([], 0, "0 layout problem(s), dead stretches are only checked in a full run\n")
        with patch.object(scenes, "typecheck", return_value=[str(self.d / "index.tsx")]), \
                patch.object(scenes.subprocess, "run", return_value=result) as run:
            self.assertEqual(scenes.run(opts), 0)
            first = next(Path("out/build/previews").rglob("*.json"))
            opts.picks = ["hook:1"]
            second = first.with_name(inputs.digest(opts.picks, "probe")[:24] + ".json")
            shutil.copyfile(first, second)
            self.assertEqual(scenes.run(opts), 0)
            self.assertEqual(run.call_count, 2)

    def test_motion_rechecks_media_and_flags_before_reuse(self):
        args = scenes.options().parse_intermixed_args([self.video, "index.tsx", "@1.35", "--motion"])
        movie = Path("out/previews") / self.video / "39-77.mp4"
        movie.parent.mkdir(parents=True)
        def render(opts, worker, files, token, options, reuse):
            self.assertEqual(options, ["--motion", "hook#1"])
            movie.write_bytes(b"draft")
            return subprocess.CompletedProcess([], 0, json.dumps(dict(first=39, path=str(movie), warnings=["notice"])))
        with patch.object(scenes, "typecheck", return_value=[str(self.d / "index.tsx")]), \
                patch.object(scenes, "render", side_effect=render) as draw, \
                patch.object(scenes.subprocess, "run") as scan:
            self.assertEqual(scenes.run(args), 0)
            scan.assert_not_called()
            args.picks, args.strict = ["hook#1"], True
            scan.return_value = subprocess.CompletedProcess([], 1, "flicker")
            self.assertEqual(scenes.run(args), 1)
            self.assertEqual(scenes.run(args), 1)
            self.assertEqual(scan.call_count, 2)
            scan.return_value = subprocess.CompletedProcess([], 0, "checked")
            self.assertEqual(scenes.run(args), 0)
            args.changed = True
            self.assertEqual(scenes.run(args), 0)
            self.assertEqual(draw.call_count, 1)
            self.assertEqual(scan.call_count, 3)
            self.assertEqual(self.log.getvalue().count("notice"), 5)
            self.assertEqual(self.log.getvalue().count(str(movie)), 4)
            movie.write_bytes(b"overwritten")
            self.assertEqual(scenes.run(args), 0)
            self.assertEqual(draw.call_count, 2)
            self.assertEqual(scan.call_count, 4)
            movie.unlink()
            self.assertEqual(scenes.run(args), 0)
            with (self.d / "index.tsx").open("a") as f:
                f.write("\n// visual change")
            self.assertEqual(scenes.run(args), 0)
            self.assertEqual(draw.call_count, 4)
            receipt = next(Path("out/build/previews").rglob("*.json"))
            prior = inputs.read(receipt)
            inputs.save(receipt, {**prior, "report": "forged"})
            self.assertEqual(scenes.run(args), 0)
            self.assertNotIn("forged", self.log.getvalue())
            self.assertEqual(scan.call_count, 7)
            args.fresh = True
            self.assertEqual(scenes.run(args), 0)
            self.assertEqual(draw.call_count, 5)
            args.picks = ["hook", "end"]
            with self.assertRaises(SystemExit):
                scenes.run(args)

    def test_review_inputs_require_specific_timestamps_and_nonempty_questions(self):
        def parse(*flags):
            return scenes.native_request(scenes.options().parse_intermixed_args([self.video, *flags]))
        args = parse("--native", "hook:0", "@1.2")
        self.assertEqual((args.file, args.picks), ("index.tsx", ["hook:0", "@1.2"]))
        self.assertEqual(parse("a.tsx", "--native", "@1").file, "a.tsx")
        plan = Path("focus.txt")
        for content in ("", "# note", "hook:0", "hook  Is this readable?", "hook:2 Yes?\n4:2:1 Bad"):
            plan.write_text(content)
            with self.assertRaises(SystemExit):
                parse("--review", str(plan))
        plan.write_text("@1 Is it readable?")
        for opts in (["--native"], ["--native", "hook"], ["--native", "hook#2"],
                     ["--native", "@1", "--compact"], ["--native", "--all"],
                     ["--review", str(plan), "@1"], ["--focus", "@1", "--review", str(plan)]):
            with self.assertRaises(SystemExit):
                parse(*opts)

    def test_native_review_preserves_question_order_and_reuses_verified_frame_files(self):
        plan = Path("focus.txt")
        plan.write_text("# check\nhook:1.4 Is it readable?\n@0  Does the opener work?\nhook:1.4    Are the colors distinct?\n")
        args = scenes.options().parse_intermixed_args([self.video, "--review", str(plan), "--strict"])
        folder = Path("out/stills") / self.video / "native"
        folder.mkdir(parents=True)
        shots = [folder / f"example-f{i}.png" for i in (42, 0, 42)]
        def draw(options, worker, files, token, selectors, reuse):
            self.assertEqual(selectors, ["--native", "hook:1.4", "@0", "hook:1.4"])
            for f in shots:
                f.write_bytes(b"full resolution")
            result = "\n".join(str(f) + ": hook" for f in shots) + "\n  outside frame\n1 layout problem(s), dead stretches are only checked in a full run\n"
            return subprocess.CompletedProcess([], 0, result)
        with patch.object(scenes, "typecheck", return_value=[str(self.d / "index.tsx")]), \
                patch.object(edits, "manifest", return_value=None), patch.object(scenes, "render", side_effect=draw) as call:
            self.assertEqual(scenes.run(args), 1)
            manifest = next(folder.glob("*.json"))
            rows = inputs.read(manifest)["frames"]
            self.assertEqual([row["png"] for row in rows], list(map(str, shots)))
            self.assertEqual([row["at"] for row in rows], ["hook:1.4", "@0", "hook:1.4"])
            self.assertEqual(rows[2]["question"], "Are the colors distinct?")
            self.assertEqual(scenes.run(args), 1)
            args.changed = True
            plan.write_text(plan.read_text().replace("opener", "hook"))
            self.log.truncate(0)
            self.log.seek(0)
            self.assertEqual(scenes.run(args), 1)
            self.assertIn("outside frame", self.log.getvalue())
            self.assertIn(str(shots[1]), self.log.getvalue())
            self.assertNotIn(str(shots[0]), self.log.getvalue())
            self.assertIn("hook", inputs.read(manifest)["frames"][1]["question"])
            self.assertEqual(call.call_count, 1)
            shots[0].unlink()
            self.assertEqual(scenes.run(args), 1)
            self.assertEqual(call.call_count, 2)

    def test_focus_shares_line_clock_types_and_browser_without_hiding_a_failed_check(self):
        parser = scenes.options()
        flags = [self.video, "--focus", "@1.35", "--motion", "--strict", "--fresh"]
        args = parser.parse_intermixed_args(flags)
        self.assertEqual(args.file, "index.tsx")
        def sheets(options, active, files, token):
            self.assertEqual(options.picks, ["hook#1"])
            self.assertTrue(options.compact)
            self.assertTrue(options.strict)
            return 1
        def movie(options, active, files, token):
            self.assertEqual(options.picks, ["hook#1"])
            self.assertFalse(options.compact)
            self.assertTrue(options.strict)
            return 0
        with patch.object(scenes, "typecheck", return_value=[str(self.d / "index.tsx")]) as check_types, \
                patch.object(scenes, "pictures", side_effect=sheets) as pics, \
                patch.object(scenes, "motion", side_effect=movie) as draft:
            self.assertEqual(scenes.run(args), 1)
            self.assertEqual(check_types.call_count, 1)
            self.assertIsInstance(pics.call_args.args[1], scenes.Session)
            self.assertEqual(pics.call_args.args[1:], draft.call_args.args[1:])
            self.assertIn("Welcome.", self.log.getvalue())
            self.assertNotIn("Hello!", self.log.getvalue())
            self.assertFalse(args.compact)
            for extra in (["index.tsx", "hook"], ["--all"]):
                with self.assertRaises(SystemExit):
                    scenes.run(parser.parse_intermixed_args(flags + extra))

    def test_motion_can_skip_a_private_edit_in_a_different_scene(self):
        args = scenes.options().parse_intermixed_args([self.video, "index.tsx", "hook#1-1", "--motion", "--strict"])
        movie = Path("out/previews") / self.video / "39-77.mp4"
        movie.parent.mkdir(parents=True)
        src = self.d / "index.tsx"
        plan = {"base": "shared", "total": 100, "scenes": {
            "hook": {"hash": "a", "start": 0, "end": 78}, "end": {"hash": "b", "start": 78, "end": 100}}}
        def draw(opts, worker, files, token, options, reuse):
            self.assertEqual(options, ["--motion", "hook#1"])
            movie.write_bytes(b"draft")
            return subprocess.CompletedProcess([], 0, json.dumps(dict(first=39, path=str(movie), warnings=[])))
        with patch.object(scenes, "typecheck", return_value=[str(src)]), \
                patch.object(scenes, "render", side_effect=draw) as render, \
                patch.object(scenes, "scene_map", return_value=plan), \
                patch.object(scenes.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "checked")) as qc:
            self.assertEqual(scenes.run(args), 0)
            plan["scenes"]["end"]["hash"] = "c"
            src.write_text(src.read_text() + "\n// end edit")
            args.picks, args.changed = ["@1.35"], True
            self.assertEqual(scenes.run(args), 0)
            self.assertIn("Selected motion and sound unchanged.", self.log.getvalue())
            self.assertEqual(self.log.getvalue().count(str(movie)), 1)
            self.assertEqual((render.call_count, qc.call_count), (1, 1))
            src.write_text(src.read_text() + "\n// hook edit")
            plan["scenes"]["hook"]["hash"] = "d"
            self.assertEqual(scenes.run(args), 0)
            self.assertEqual((render.call_count, qc.call_count), (2, 2))
            src.write_text(src.read_text() + "\n// shared edit")
            plan["base"] = "new"
            self.assertEqual(scenes.run(args), 0)
            self.assertEqual((render.call_count, qc.call_count), (3, 3))

    @unittest.skipUnless(shutil.which("ffmpeg"), "needs FFmpeg")
    def test_sparse_review_tiles_preserve_pixels_and_order(self):
        from PIL import Image
        for cols, count, changes in [(4, 8, [0, 2, 7]), (2, 8, [1, 4]), (4, 5, [4]), (2, 3, [2])]:
            sheet = f"sheet-{cols}-{count}.png"
            overview = Path(scenes.overview(sheet))
            full = Image.new("RGB", (cols * 24, ((count + cols - 1) // cols) * 12))
            tiles = []
            for i in range(count):
                tile = Image.new("RGB", (24, 12), (i * 10, 90, 255 - 15 * i))
                tiles.append(tile)
                full.paste(tile, ((i % cols) * 24, (i // cols) * 12))
            full.save(overview)
            original = overview.read_bytes()
            before = [dict(frame=i, label=f"a {i}s", cols=cols, image=f"x{i}") for i in range(count)]
            after = [{**r, "image": "new"} if i in changes else r.copy() for i, r in enumerate(before)]
            delta = scenes.changed_tiles(sheet, before, after)
            self.assertIsNotNone(delta)
            self.assertIn(f"Changed {len(changes)}/{count}", self.log.getvalue())
            self.assertEqual(original, overview.read_bytes())
            with Image.open(delta) as actual:
                self.assertEqual(actual.size, (len(changes) * 24, 12))
                for j, i in enumerate(changes):
                    self.assertEqual(actual.crop((j * 24, 0, (j + 1) * 24, 12)).tobytes(), tiles[i].tobytes())
            self.assertIsNone(scenes.changed_tiles(sheet, before, before))
            self.assertIsNone(scenes.changed_tiles(sheet, before, after[:-1]))
            after[0]["label"] = "different moment"
            self.assertIsNone(scenes.changed_tiles(sheet, before, after))

    @unittest.skipUnless(shutil.which("ffmpeg"), "needs FFmpeg")
    def test_fixed_sheet_reference_survives_failures_rerenders_and_cache_hits(self):
        from PIL import Image
        parser = scenes.options()
        source = self.d / "index.tsx"
        original = source.read_text()
        path = Path("out/stills") / (self.video + "-0.png")
        path.parent.mkdir(parents=True)
        small = Path(scenes.overview(str(path)))
        color = [(x * 20, 100, 160) for x in range(8)]
        origin = [10 * x for x in range(8)]
        def render(*_):
            image = Image.new("RGB", (64, 64))
            rows = []
            for i, rgb in enumerate(color):
                image.paste(rgb, (32 * (i % 2), 16 * (i // 2), 32 * (i % 2 + 1), 16 * (i // 2 + 1)))
                rows.append(dict(frame=origin[i], label=f"hook {i}s", cols=2, image=inputs.digest(rgb), findings=[]))
            image.save(path)
            image.resize((32, 32), Image.Resampling.NEAREST).save(small)
            log = f"{path}: all selected tiles\n  overlap\n1 layout problem(s), 0 dead stretch(es)\n"
            return subprocess.CompletedProcess([], 0, log + "SHEET_CHECKS " + json.dumps(rows) + "\n")

        def check_sheets(*flags, state=None):
            if state is not None:
                source.write_text(original + f" // {state}\n")
            with contextlib.redirect_stdout(io.StringIO()) as output:
                args = parser.parse_intermixed_args([self.video, "--strict", *flags])
                self.assertEqual(scenes.run(args), 1)
            log = output.getvalue()
            self.assertIn("  overlap\n1 layout problem(s)", log)
            return log
        with patch.object(scenes, "typecheck", return_value=[str(source)]), \
                patch.object(scenes, "scene_map", return_value=None), patch.object(scenes, "render", side_effect=render) as draw:
            log = check_sheets("--baseline")
            ref = log.split("Sheet baseline ")[1].split(".")[0]
            self.assertIn(f"{path}: all", log)
            args = ("--since", ref)
            self.assertIn("No changed sheets", check_sheets(*args))
            self.assertIn("Showing every sheet", check_sheets(*args, "--compact"))
            self.assertIn("Showing every sheet", check_sheets("--since", "c"*20))
            color[1] = (20, 60, 80)
            self.assertIn(str(path), check_sheets("--changed", state=1))
            color[6] = (255, 180, 135)
            self.assertIn(str(path), check_sheets("--changed", state=2))
            self.assertIn("No changed sheets", check_sheets("--changed"))
            for _ in range(2):
                delta = check_sheets(*args)
                self.assertIn("Changed 2/8 tiles (hook 1s, hook 6s)", delta)
                file = next(line for line in delta.splitlines() if line.endswith("-changes.png"))
                with Image.open(file) as pair:
                    self.assertEqual(pair.size, (64, 16))
                    self.assertEqual(pair.getpixel((1, 1)), color[1])
                    self.assertEqual(pair.getpixel((33, 1)), color[6])
            self.assertEqual(draw.call_count, 3)
            origin[3] += 1
            self.assertIn("Showing every sheet", check_sheets(*args, state=3))
            origin[3] -= 1
            receipt = next((Path("out/build/previews") / self.video / "baselines").glob("*.json"))
            data = inputs.read(receipt)
            data["tiles"][1]["image"] = inputs.digest(color[1])
            inputs.save(receipt, data)
            self.assertIn("Showing every sheet", check_sheets(*args, state=4))
        for extra in ("--check-only", "--native", "--motion", "--review plan.txt", "--focus hook"):
            with self.assertRaisesRegex(SystemExit, "ordinary sheets"):
                scenes.run(parser.parse_intermixed_args([self.video, *args, *extra.split()]))
        with self.assertRaisesRegex(SystemExit, "20-character"):
            scenes.run(parser.parse_intermixed_args([self.video, "--since", "../outside"]))

    def test_measured_boxes_reuse_checked_frames_and_reject_damaged_rows(self):
        opts = scenes.options().parse_args([self.video, "--check-only", "--strict"])
        issue = 'text on text: "A" and "B"'
        def measured(frame, gap):
            return dict(frame=frame, label=f"hook {frame / 30:.1f}s", findings=[issue],
                        measurements=[dict(issue=issue, boxes=[[1020,842,1140,884], [1020,860+gap,1290,902]])])
        rows = [measured(6,10), measured(12,0)]
        mock = subprocess.CompletedProcess([], 0, f"  {issue}\n1 layout problem(s), 0 dead stretch(es)\n"
                                           + "SHEET_CHECKS " + json.dumps(rows) + "\n")
        with patch.object(scenes, "typecheck", return_value=[str(self.d / "index.tsx")]), \
                patch.object(scenes, "scene_map", return_value=None), patch.object(scenes, "render", return_value=mock) as call:
            self.assertEqual(scenes.run(opts), 1)
            self.assertNotIn("overlap 120", self.log.getvalue())
            opts.boxes = True
            self.assertEqual(scenes.run(opts), 1)
            self.assertEqual(call.call_count, 1)
            self.assertIn("hook 0.4s f12", self.log.getvalue())
            self.assertIn("overlap 120×24 px", self.log.getvalue())
            self.assertNotIn("overlap 120×14 px", self.log.getvalue())
            self.assertNotIn("out/stills", self.log.getvalue())
            receipt = next(Path("out/build/previews").rglob("*.json"))
            prior = inputs.read(receipt)
            prior["rows"][1]["measurements"][0]["boxes"][0][2] = 9999
            inputs.save(receipt, prior)
            self.assertEqual(scenes.run(opts), 1)
            self.assertEqual(call.call_count, 2)
            self.assertNotIn("9999", self.log.getvalue())
            opts.check_only, opts.motion = False, True
            with self.assertRaisesRegex(SystemExit, "--boxes"):
                scenes.run(opts)

    def test_overview_full_and_check_only_share_complete_results(self):
        opts = argparse.Namespace(video=self.video, file="index.tsx", fresh=False, picks=[],
                                  check_only=False, compact=True, changed=False, strict=False)
        src = str(self.d / "index.tsx")
        sheet = Path("out/stills") / (self.video + "-0.png")
        small = Path(scenes.overview(str(sheet)))
        def render(cmd, **kwargs):
            self.assertIn("--compact", cmd)
            sheet.parent.mkdir(exist_ok=True, parents=True)
            sheet.write_bytes(b"full")
            small.write_bytes(b"overview")
            return subprocess.CompletedProcess(cmd, 0, str(sheet) + ": hook 0.0s\n  Danger\n"
                                               "1 layout problem(s), 0 dead stretch(es)\nSHEET_CHECKS []\n")
        def run():
            self.log.seek(0)
            self.log.truncate(0)
            code = scenes.run(opts)
            self.assertIn("Danger", self.log.getvalue())
            return code, self.log.getvalue()
        with patch.object(scenes, "typecheck", return_value=[src]), \
                patch.object(scenes.subprocess, "run", side_effect=render) as call:
            self.assertIn(str(small), run()[1])
            opts.compact = False
            self.assertIn(f"{sheet}: hook 0.0s", run()[1])
            opts.changed = True
            self.assertIn("No changed sheets.", run()[1])
            opts.strict = opts.check_only = True
            code, log = run()
            self.assertEqual(code, 1)
            self.assertNotIn("out/stills/", log)
            self.assertEqual(call.call_count, 1)
            opts.changed = opts.check_only = False
            small.unlink()
            self.assertEqual(run()[0], 1)
            self.assertEqual(call.call_count, 2)
            sheet.write_bytes(b"overwritten")
            run()
            self.assertEqual(call.call_count, 3)
            receipt = next(Path("out/build/previews").rglob("*.json"))
            prior = inputs.read(receipt)
            prior["report"] = prior["report"].replace("1 layout", "0 layout")
            inputs.save(receipt, prior)
            self.assertEqual(run()[0], 1)
            self.assertEqual(call.call_count, 4)
            opts.fresh = True
            run()
            self.assertEqual(call.call_count, 5)

    def test_targeted_unchanged_sibling_uses_existing_picture(self):
        opts = argparse.Namespace(video=self.video, file="index.tsx", fresh=False, picks=["hook:0"],
                                  check_only=False, compact=False, changed=False, strict=True)
        src = self.d / "index.tsx"
        sheet = Path("out/stills") / (self.video + "-hook-0-0.png")
        small = Path(scenes.overview(str(sheet)))
        sheet.parent.mkdir(exist_ok=True, parents=True)
        sheet.write_bytes(b"full")
        small.write_bytes(b"small")
        def manifest(_v, _files):
            key = inputs.content(src)
            return dict(base="approved", total=120, scenes={"end": dict(start=78, end=120, hash=key)})
        result = str(sheet) + ": hook 0.0s\n0 layout problem(s), dead stretches are only checked in a full run\n" + \
            'SHEET_CHECKS [{"label":"hook 0.0s","frame":0,"findings":[]}]\n'
        with patch.object(scenes, "typecheck", return_value=[str(src)]), patch.object(edits, "manifest", manifest), \
                patch.object(scenes.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, result)) as call:
            self.assertEqual(scenes.run(opts), 0)
            src.write_text(src.read_text() + "// new color for end")
            self.assertEqual(scenes.run(opts), 0)
            self.assertEqual(call.call_count, 1)
            self.assertIn("Selected frames unchanged.", self.log.getvalue())
            opts.fresh = True
            scenes.run(opts)
            self.assertEqual(call.call_count, 2)

    def test_render_requires_current_capture_for_every_patch(self):
        job = build.Build(self.video, argparse.Namespace(force=False))
        profile = job.log / "render.json"
        inputs.save(profile, {"profiles": [{"capture": "shared"}]})
        with patch.object(job, "command", return_value="complete"):
            self.assertEqual(job.render(), "complete")
            self.assertFalse(job.state["sharedCapture"])
            self.assertFalse(profile.exists())
        def capture(*modes):
            def command(*_):
                inputs.save(profile, {"profiles": [{"capture": mode} for mode in modes]})
                return "patch"
            return command
        args = ("--patch-frames", "0:15,45:60")
        for modes in [(), ("shared",), ("shared", "jpeg"), ("unknown", "shared")]:
            with patch.object(job, "command", capture(*modes)), self.assertRaises(splice.Incompatible):
                job.render(*args)
        with patch.object(job, "command", capture("shared", "shared")):
            self.assertEqual(job.render(*args), "patch")
            self.assertTrue(job.state["sharedCapture"])

    def test_picture_scan_is_optional_and_owned_by_finish(self):
        import threading
        args = argparse.Namespace(force=False)
        job = build.Build(self.video, args)
        job.log.mkdir(parents=True, exist_ok=True)
        job.times["render"] = 4
        with patch.dict(os.environ, VIDEO_QC_OVERLAP="1"):
            self.assertFalse(job.overlap())  # renderer busy on another part
            job.last = True
            self.assertTrue(job.overlap())
            job.times["frames_rendered"] = 180
            self.assertFalse(job.overlap())
            del job.times["frames_rendered"]
            args.force = True
            self.assertFalse(job.overlap())
            args.force = False
            with patch.dict(os.environ, VIDEO_QC_OVERLAP="0"):
                self.assertFalse(job.overlap())
            started = threading.Event()
            mastered = threading.Event()
            paths = []
            def measure(raw, dest):
                paths.append(dest)
                started.set()
                if not mastered.wait(5):
                    raise RuntimeError("master stalled")
                dest.write_bytes(b"test")
            def master(video, force, *, on_copy):
                on_copy(job.raw)
                self.assertTrue(started.wait(5))
                mastered.set()
                return True
            with patch.object(stitch, "master", master), patch.object(stitch, "probe", return_value={"counts": [901]}), \
                    patch.object(job, "command"), patch.object(qc, "measure", measure):
                with contextlib.ExitStack() as stack:
                    changed, cmd = job.master(stack)
                    self.assertTrue(changed)
                    self.assertEqual(cmd, ["--measured", str(paths[0])])
                    self.assertTrue(paths[0].is_file())
                self.assertFalse(paths[0].exists())
                with patch.object(qc, "measure", side_effect=OSError("disk full")), contextlib.ExitStack() as stack:
                    self.assertEqual(job.master(stack), (True, ["--incremental"]))
    def test_build_reuse_and_failed_qc(self):
        args = argparse.Namespace(force=False, verbose=False, voice_only=False)
        calls = []
        def command(job, name, *_args, **_kwargs):
            calls.append(name)
            if name == "render":
                job.raw.parent.mkdir(exist_ok=True, parents=True)
                job.raw.write_bytes(b"raw")
            if name == "captions":
                job.part.with_suffix(".srt").write_text("captions")
            if name == "qc" and calls.count("qc") == 1:
                raise RuntimeError("failed QC")
            return ""
        def master(video, _force, **kwargs):
            path = stitch.part_path(video)
            if not path.exists():
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"part")
                return True
            return False
        def run():
            job = build.Build(self.video, args)
            job.prepare()
            job.finish()
        with patch.object(build.Build, "command", command), patch.object(stitch, "master", master), \
                patch.object(stitch, "current_master", return_value=True), \
                patch.object(build, "typecheck", return_value=[str(self.d / "index.tsx")]):
            with self.assertRaisesRegex(RuntimeError, "failed QC"):
                run()
            run()
            completed = list(calls)
            inputs.save(self.d / "review.json", {"approved": False})
            run()
            self.assertEqual(calls, completed)
            stitch.part_path(self.video).with_suffix(".srt").unlink()
            run()
            self.assertEqual(calls.count("captions"), 3)
            self.assertEqual(calls.count("render"), 1)
            self.assertEqual(calls.count("qc"), 2)
            self.assertEqual(calls.count("align"), 1)
            (self.d / "index.tsx").write_text("changed")
            run()
            self.assertEqual(calls.count("render"), 2)
            self.assertEqual(calls.count("align"), 1)
            Path("public/art.jpg").write_bytes(b"picture")
            run()
            self.assertEqual(calls.count("render"), 3)
            (self.audio / "one.wav").write_bytes(b"other")
            run()
            self.assertEqual(calls.count("align"), 2)
            self.assertEqual(calls.count("render"), 4)

    @unittest.skipUnless(shutil.which("ffprobe") and shutil.which("ffmpeg"), "ffmpeg required")
    def test_verified_mix_copy_and_normalization_fallback(self):
        raw = Path(f"out/{self.video}.mp4")
        raw.parent.mkdir(parents=True)
        def write(paint, hz):
            stitch.ffmpeg("-f", "lavfi", "-i", f"color={paint}:s=160x96:r=30:d=2", "-f", "lavfi", "-i",
                          f"sine=f={hz}:d=2", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", raw)
        write("red", 440)
        if splice.audio_key(raw) is None:
            self.skipTest("PyAV with packet side data unavailable")
        stitch.master(self.video)
        first = splice.audio_key(stitch.part_path(self.video))
        self.assertIsNotNone(first)
        with patch.object(stitch, "normalize", wraps=stitch.normalize) as norm:
            write("blue", 440)
            self.assertTrue(stitch.master(self.video, on_copy=lambda _: self.fail("already reusing audio")))
            norm.assert_not_called()
            self.assertEqual(splice.audio_key(stitch.part_path(self.video)), first)
            write("blue", 880)
            self.assertTrue(stitch.master(self.video))
            self.assertEqual(norm.call_count, 1)
            self.assertNotEqual(splice.audio_key(stitch.part_path(self.video)), first)
            os.utime(stitch.part_path(self.video))
            self.assertTrue(stitch.master(self.video))
            self.assertEqual(norm.call_count, 2)
            self.assertTrue(stitch.master(self.video, force=True))
            self.assertEqual(norm.call_count, 3)

    @unittest.skipUnless(shutil.which("ffprobe") and shutil.which("ffmpeg"), "ffmpeg required")
    def test_legacy_color_range_checked_before_join(self):
        raw = Path(f"out/{self.video}.mp4")
        raw.parent.mkdir(parents=True)
        def create(name, size="160x96", full=False):
            video = f"sample/{name}"
            inputs.save(Path("src/videos") / video / "script.json", {"title": name})
            opts = ["-pix_fmt", "yuvj420p", "-color_range", "pc", "-colorspace", "bt470bg"] if full else ["-pix_fmt", "yuv420p"]
            stitch.ffmpeg("-f", "lavfi", "-i", f"color=red:s={size}:r=30:d=1", "-f", "lavfi", "-i", "sine=d=1",
                          "-c:v", "libx264", *opts, "-video_track_timescale", "90000", "-c:a", "aac", f"out/{video}.mp4")
            self.assertTrue(stitch.master(video))
            return stitch.part_path(video)
        a = create("01-a")
        create("02-b")
        create("03-short", "96x160", True)
        self.assertTrue(stitch.current_master(self.video))
        self.assertFalse(stitch.probe(a)["full"])
        cache = inputs.CACHE / "probe" / a.with_suffix(".json")
        inputs.save(cache, {**inputs.read(cache), "full": True})
        self.assertFalse(stitch.probe(a)["full"])
        self.assertFalse(stitch.probe(a, readonly=True)["full"])
        a.write_bytes(b"truncated master")
        self.assertFalse(stitch.current_master(self.video))
        self.assertTrue(stitch.master(self.video))
        self.assertTrue(stitch.current_master(self.video))
        c = create("04-c", full=True)
        self.assertTrue(stitch.probe(c)["full"])
        self.assertFalse(stitch.current_master(self.video))
        out = Path("videos/sample/sample-full.mp4")
        with self.assertRaisesRegex(RuntimeError, "mismatched"):
            stitch.join("sample", out, [a, c], True)
        self.assertFalse(out.exists())
        self.assertTrue(stitch.master(self.video, on_copy=lambda _: self.fail("range conversion changes the picture")))
        self.assertTrue(stitch.master("sample/02-b"))
        self.assertTrue(stitch.probe(a)["full"])
        self.assertTrue(stitch.current_master(self.video))
        self.assertEqual(stitch.assemble("sample", False, stitch.current_master), 1)
        self.assertTrue(stitch.probe(out)["full"])

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg required")
    def test_join_keeps_original_on_changed_packets_and_incompatible_audio(self):
        folder = Path("videos/sample/parts")
        folder.mkdir(parents=True)
        first, second, other = [folder / (name + ".mp4") for name in ("01-a", "02-b", "03-c")]
        inputs.save(self.d.parent / "02-b/script.json", {"title": "B"})
        inputs.save(self.d.parent / "03-c/script.json", {"title": "C"})
        for file, color, channels in [(first, "red", 1), (second, "blue", 1), (other, "red", 2)]:
            stitch.ffmpeg("-f", "lavfi", "-i", f"color={color}:s=128x80:d=1:r=30",
                          "-f", "lavfi", "-i", "sine=d=1:r=48000", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                          "-c:a", "aac", "-ac", str(channels), file)
        dst = folder.parent / "full.mp4"
        parts = [first, second]
        with patch.dict(sys.modules, {"av": None}):
            self.assertTrue(stitch.join("sample", dst, parts, False))
        before = inputs.stamp(dst)
        with self.assertRaisesRegex(RuntimeError, "mismatched sound"):
            stitch.join("sample", dst, [first, other], True)
        self.assertEqual(before, inputs.stamp(dst))
        tracks = [stitch.probe(p) for p in parts]
        bad = [{**tracks[0], "ms": 900}, {**tracks[1], "ms": 1100}]
        with self.assertRaisesRegex(RuntimeError, "chapter timing"):
            stitch.check_join(dst, ["A", "B"], 2000, parts, bad)
        try:
            import av
        except ImportError:
            return
        # Both have the same times, stream configuration, titles and counts.
        # Putting the second picture first must still fail the packet check.
        with self.assertRaisesRegex(RuntimeError, "picture or sound packets"):
            stitch.check_join(dst, ["A", "B"], 2000, parts[::-1], tracks)
        self.assertEqual(before, inputs.stamp(dst))

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg required")
    def test_chapters_cache_and_mix(self):
        raw = Path(f"out/{self.video}.mp4")
        raw.parent.mkdir(parents=True)
        stitch.ffmpeg("-f", "lavfi", "-i", "color=red:s=160x96:r=30:d=2", "-f", "lavfi", "-i", "sine=d=2",
                      "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", raw)
        self.assertEqual(len(mix.measure([self.audio / "one.wav", self.audio / "two.wav"])), 2)
        for name in ["01-a", "01a-extra", "podcast-e1"]:
            video = f"sample/{name}"
            if video != self.video:
                inputs.save(Path("src/videos") / video / "script.json", {"title": name})
                shutil.copyfile(raw, Path(f"out/{video}.mp4"))
            self.assertTrue(stitch.master(video))
            self.assertFalse(stitch.master(video))
        self.assertEqual(stitch.assemble("sample", False, stitch.current_master), 2)
        self.assertEqual(stitch.assemble("sample", False, stitch.current_master), 0)
        out = Path("videos/sample/sample-full.mp4")
        self.assertTrue(Path("videos/sample/section-01-a.mp4").exists())
        self.assertTrue(stitch.part_path("sample/podcast-e1").exists())
        self.assertLess(abs(stitch.probe(out)["ms"] - 4000), 150)
        self.script["title"] = "Edited #1"
        inputs.save(self.d / "script.json", self.script)
        self.assertEqual(stitch.assemble("sample", False, stitch.current_master), 2)
        info = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-of", "json", "-show_chapters", out]))
        self.assertEqual([c["tags"]["title"] for c in info["chapters"]], ["Edited #1", "01a-extra"])
        saved = inputs.stamp(out)
        other = "sample/01a-extra"
        self.assertTrue(stitch.current_master(other))
        self.assertEqual(stitch.assemble("sample", True, lambda v: v != other), 0)
        inputs.save(stitch.pending(other), {})
        self.assertEqual(stitch.assemble("sample", True, stitch.current_master), 0)
        stitch.pending(other).unlink()
        stitch.part_path(other).unlink()
        self.assertEqual(stitch.assemble("sample", True, stitch.current_master), 0)
        self.assertFalse(stitch.current_master(other))
        (self.d.parent / "01a-extra/script.json").unlink()
        self.assertEqual(stitch.assemble("sample", False, stitch.current_master), 0)
        self.assertEqual(inputs.stamp(out), saved)
        receipt = stitch.receipt(out)
        previous = inputs.read(receipt)
        for damaged in [None, {"parts": ["01-a"]}, {**previous, "parts": ["01-a"]}, {**previous, "output": []}]:
            if damaged is None:
                receipt.unlink()
            else:
                inputs.save(receipt, damaged)
            self.assertEqual(stitch.assemble("sample", False, stitch.current_master), 0)
            self.assertEqual(inputs.stamp(out), saved)
        with patch.object(stitch, "check_join", side_effect=RuntimeError("bad chapter")):
            with self.assertRaisesRegex(RuntimeError, "bad chapter"):
                stitch.assemble("sample", True, stitch.current_master)
        self.assertEqual(inputs.stamp(out), saved)
        self.assertEqual(stitch.assemble("sample", True, stitch.current_master), 1)
        self.assertLess(abs(stitch.probe(out)["ms"] - 2000), 150)
        self.assertEqual(inputs.read(receipt)["parts"], ["01-a"])


if __name__ == "__main__":
    unittest.main()
