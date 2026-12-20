"""Read the original guides by task. No network or workspace dependencies."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import guide


class Guides(unittest.TestCase):
    def test_each_topic_has_exactly_one_source_with_valid_line_numbers(self):
        rows = list(guide.guide(list(guide.PIPELINE), True, list(guide.MEDIA)))
        self.assertEqual(len(rows), len(set(rows)))
        for block in rows:
            label, text = block.split("\n", 1)
            file, line = label.rsplit(":", 1)
            lines = (guide.ROOT / file).read_text().splitlines()
            self.assertEqual(lines[int(line) - 1], text.splitlines()[0])
            self.assertIn(text, "\n".join(lines))
        self.assertEqual(sum("\n## The loop\n" in row for row in rows), 1)
        self.assertTrue(any("\n## Done, and the report\n" in row for row in rows))

    def test_scoped_read(self):
        scene = "\n".join(guide.guide(["scene"], media=["pictures"]))
        self.assertIn("## Rules that are checked", scene)
        self.assertIn("## What not to touch", scene)
        self.assertIn("## Pictures", scene)
        self.assertNotIn("## AI clips", scene)
        self.assertNotIn("## The voice", scene)
        writer = "\n".join(guide.guide(["writer"], True))
        self.assertIn("## Stage 1", writer)
        self.assertNotIn("## Stage 2", writer)
        self.assertTrue(any("## Stage 2" in row for row in guide.guide(["finisher"], True)))

    def test_chapter_instructions(self):
        assign = "\n".join(guide.guide([], chapters="assign"))
        self.assertIn("## The order", assign)
        self.assertIn("## The brief", assign)
        self.assertNotIn("## Cookbook", assign)
        code = "\n".join(guide.guide([], chapters="code"))
        self.assertIn("## Cookbook", code)
        self.assertNotIn("## The order", code)

    def test_fail_clearly_on_a_renamed_or_ambiguous_section(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(guide, "ROOT", Path(folder)):
            path = Path(folder) / "guide.md"
            path.write_text("## Second\nSome content.\n## Second\n")
            for key in ("First", "Second"):
                with self.assertRaisesRegex(ValueError, "directly"):
                    list(guide.sections("guide.md", [key]))


if __name__ == "__main__":
    unittest.main()
