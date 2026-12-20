#!/usr/bin/env python3
"""Read the relevant sections of the shared video guides, from any working directory.

python3 <plugin>/scripts/guide.py writer voice --explainer
python3 <plugin>/scripts/guide.py scene --media 3d
python3 <plugin>/scripts/guide.py fix
"""
import argparse
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
EXPLAINER = "skills/explainer-video"
PIPELINE = {
    "start": ("The workspace", "Tools", "The brief", "What a video is"),
    "writer": ("What a video is", "Variation", "Words"),
    "voice": ("The voice", "Narration"),
    "scene": ("Rules that are checked",),
    "sound": ("Sound effects",),
    "finisher": ("The loop", "Rules that are checked"),
    "fix": ("Repairing a finished video", "Rules that are checked"),
    "series": ("Adding a video to a series",),
    "release": ("The loop", "Done, and the report"),
}
MEDIA = {
    "choose": "Which medium for which moment", "3d": "3D in three.js", "editing": "Editing moves",
    "pictures": "Pictures", "clips": "AI clips", "footage": "Real footage", "2d": "2D in code",
    "worked": "Worked examples", "concepts": "Ideas, not objects", "sources": "Sources on screen",
    "captions": "Captions", "shapes": "Shapes",
}


def sections(path, titles):
    """Use original text and line numbers. Never silently skip a renamed or ambiguous section."""
    source = (ROOT / path).read_text().splitlines()
    starts = [i for i, line in enumerate(source) if line.startswith("## ")]
    for title in dict.fromkeys(titles):
        candidates = [i for i in starts if re.match(r"^## " + re.escape(title) + r"(?:$|[: (])", source[i])]
        if len(candidates) != 1:
            raise ValueError(f"Check {path} directly. Expected one section named {title!r}.")
        i = candidates[0]
        end = next((j for j in starts if j > i), len(source))
        yield f"{path}:{i + 1}\n" + "\n".join(source[i:end]).rstrip()


def guide(tasks, explainer=False, media=(), chapters=None):
    if tasks:
        titles = [title for task in tasks for title in PIPELINE[task]]
        yield from sections("docs/pipeline.md", [*titles, "What not to touch"])
    if explainer:
        titles = ["Rules that matter most"]
        if "writer" in tasks:
            titles.extend(["The brief", "Stage 1"])
        if "finisher" in tasks or "voice" in tasks:
            titles.append("Stage 2")
        if "finisher" in tasks:
            titles.append("Shorts, when the user asks")
        if "release" in tasks:
            titles.append("Report")
        yield from sections(EXPLAINER + "/SKILL.md", titles)
    if chapters:
        titles = ["The order", "The brief"] if chapters == "assign" else ["Cookbook"]
        yield from sections(EXPLAINER + "/references/scene-agents.md", titles)
    if media:
        yield from sections(EXPLAINER + "/references/media.md", [MEDIA[key] for key in media])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("tasks", nargs="*", metavar="TASK", help=", ".join(PIPELINE))
    parser.add_argument("--explainer", action="store_true", help="include matching explainer skill sections")
    parser.add_argument("--chapters", choices=("assign", "code"), help="explainer chapter assignments or coding guide")
    parser.add_argument("--media", choices=MEDIA, nargs="+", default=[], help="look up specific visual techniques")
    args = parser.parse_args()
    if not (args.tasks or args.media or args.chapters) or any(task not in PIPELINE for task in args.tasks):
        parser.error("Select a task (" + ", ".join(PIPELINE) + ") or use --media or --chapters.")
    try:
        print("\n\n".join(guide(args.tasks, args.explainer, args.media, args.chapters)))
    except (OSError, ValueError) as e:
        parser.error(str(e))
