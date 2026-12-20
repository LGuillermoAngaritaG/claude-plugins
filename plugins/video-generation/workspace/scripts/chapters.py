#!/usr/bin/env python3
"""Make the typed scene map and one file per chapter from the approved script.
python3 scripts/chapters.py series/id [first-scene-of-next-chapter ...] [--exam] [--write]

By default preview the split. --write requires a new folder with script.json and
timing.json, or the untouched index.tsx from new.py. Chapter boundaries follow
script order. With no boundaries, split every five scenes or before exam cards.
"""
import argparse
import os
from pathlib import Path
import re
import sys

from inputs import CACHE, ROOT, content, locked, read, safe_video
from new import camel


def split(script, starts, exam):
    ids = [s["id"] for s in script["scenes"]]
    if (not ids or len(ids) != len(set(ids)) or any(
            not re.fullmatch(r"[a-zA-Z][\w-]*", x, re.ASCII) or x in ("constructor", "prototype") for x in ids)):
        raise ValueError("Use distinct scene ids beginning with a letter and containing letters, digits, - or _.")
    cards = {}
    if exam:
        for scene in script["scenes"]:
            sid, lines = scene["id"], scene["lines"]
            if re.fullmatch(r"(?:ask|q)[1-9]\d*", sid) and lines and lines[0].startswith("Question "):
                if len(lines) != 2 or not re.fullmatch(r"Question [^.]+\.\s+\S.*", lines[0]) or not lines[1].strip():
                    raise ValueError(f"{sid}: give the full question after 'Question one. ' and the pause on line 1")
                cards[sid] = True
        if not cards:
            raise ValueError("No two-line q<n> or ask<n> question cards found.")
    if starts:
        if (len(starts) != len(set(starts)) or any(x not in ids for x in starts)
                or [x for x in ids if x in starts] != starts):
            raise ValueError("Supply distinct chapter starts in script order.")
    elif cards:
        starts = list(cards)
    else:
        starts = ids[5::5]
    groups = []
    for sid in ids:
        if not groups or sid in starts:
            groups.append([])
        groups[-1].append(sid)
    return groups, set(cards)


def generate(video, script, starts=(), exam=False):
    kind = script.get("type", "math")
    if (kind not in ("math", "explainer", "sketch", "story", "ad", "particles") or script.get("from")
            or script.get("format") or "/podcast-" in video or (exam and kind != "math")):
        raise ValueError("Use the format's own starter for a derived Short, podcast, news, app, diagram or cutout.")
    groups, cards = split(script, starts, exam)
    imports = ["import type {VideoDef} from '../../../engine';",
               "import script from './script.json';", "import timing from './timing.json';"]
    options = []
    if kind != "math":
        look = "EXPLAIN" if kind == "explainer" else kind.upper()
        if kind == "explainer" and script.get("shape") == "upright":
            look += "_V"
        imports.append(f"import {{{look}}} from '../../../kits/{kind}';")
        options.append(f"  look: {look},")
        if kind != "particles":
            imports.append("import art from './art.json';")
            options.append("  art,")
        if kind == "story":
            options.append("  bed: {name: 'drone', vol: 0.4},")
    if script.get("channel") and kind == "explainer":
        name = script["channel"]
        if not re.fullmatch(r"[\w-]+", name):
            raise ValueError("Invalid channel name.")
        imports.append(f"import channel from '../../../channels/{name}.json';")
        options.append("  channel,")
    files, mapping, sounds = {}, [], []
    for i, ids in enumerate(groups):
        letter = chr(ord("a") + i) if i < 26 else f"chapter{i + 1}"
        alias = "Ch" + str(i + 1)
        imports.append(f"import * as {alias} from './{letter}';")
        code = ["import type React from 'react';", "import type {SceneProps, VideoDef} from '../../../engine';"]
        if cards.intersection(ids):
            code.extend(["import {questionCard} from '../../../kits/exam';", "import {Ask} from '../_shared';",
                         "import script from './script.json';"])
        names = []
        for j, sid in enumerate(ids):
            name = f"Scene{j + 1}"
            key = sid if "-" not in sid else f"'{sid}'"
            prop = "." + sid if "-" not in sid else f"['{sid}']"
            mapping.append(f"{key}: {alias}.scenes{prop}")
            names.append(f"{key}: {name}")
            body = f"questionCard(Ask, script, '{sid}')" if sid in cards else f"() => null /* UNFINISHED_SCENE {sid} */"
            code += ["", f"const {name}: React.FC<SceneProps> = {body};"]
        code += ["", "export const scenes = {" + ", ".join(names) + "};", "export const sounds: VideoDef['sounds'] = {};"]
        sounds.append("..." + alias + ".sounds")
        files[letter + ".tsx"] = "\n".join(code) + "\n"
    ident = video.split("/")[1]
    export = camel(ident)
    root = [*imports, "", f"export const {export}: VideoDef = {{", f"  id: '{ident}',", "  script,", "  timing,", *options,
            "  scenes: {" + ", ".join(mapping) + "},", "  sounds: {" + ", ".join(sounds) + "},", "};"]
    files["index.tsx"] = "\n".join(root) + "\n"
    return groups, files


def write(video, files):
    """Create chapters exclusively. Publish the entry last and leave a changed starter untouched."""
    d = Path("src/videos") / video
    entry = d / "index.tsx"
    mark = CACHE / "starters" / f"{video}.sha256"
    def safe():
        return not entry.is_symlink() and (not entry.exists() or mark.is_file() and content(entry) == mark.read_text())
    if not safe():
        raise ValueError(f"{entry} contains existing work. No files written.")
    if not (d / "timing.json").is_file():
        raise ValueError("Make timing.json first with scripts/build.sh --voice-only.")
    if "import art from './art.json'" in files["index.tsx"] and not (d / "art.json").is_file():
        raise ValueError("This look needs art.json. Start with scripts/new.py or prepare the art first.")
    if "import {Ask}" in "".join(files.values()) and not (d.parent / "_shared.tsx").is_file():
        raise ValueError("The exam series needs its _shared.tsx with Ask.")
    for name in files:
        if name != "index.tsx" and (d / name).exists():
            raise ValueError(f"{d / name} already exists. No files written.")
    created = []
    tmp = d / f".chapters-{os.getpid()}.tmp"
    try:
        for name, text in files.items():
            path = (d / name) if name != "index.tsx" else tmp
            with path.open("x") as f:
                f.write(text)
            created.append((path, text))
        if not safe():
            raise ValueError(f"{entry} changed while creating chapters.")
        tmp.replace(entry)
    except BaseException:
        for path, text in created:
            if path.is_file() and path.read_text() == text:
                path.unlink()
        raise
    mark.unlink(missing_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("video")
    parser.add_argument("starts", nargs="*")
    parser.add_argument("--exam", action="store_true", help="make two-line question cards using the series' Ask layout")
    parser.add_argument("--write", action="store_true", help="create the scene files in a new video")
    args = parser.parse_intermixed_args()
    os.chdir(ROOT)
    safe_video(args.video)
    try:
        path = Path("src/videos") / args.video / "script.json"
        groups, files = generate(args.video, read(path), args.starts, args.exam)
        for name, ids in zip(files, groups):
            print(name, " ".join(ids))
        if args.write:
            with locked("series:" + args.video.split("/")[0]):
                write(args.video, files)
            print("Created index.tsx and the chapters. Replace every UNFINISHED_SCENE before the full check.")
        else:
            print("Preview only. Add --write to create the chapters.")
    except (ValueError, OSError) as e:
        sys.exit(str(e))
