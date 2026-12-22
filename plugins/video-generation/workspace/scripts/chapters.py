#!/usr/bin/env python3
"""Make the typed scene map and one file per chapter from the approved script.
python3 scripts/chapters.py series/id [first-scene-of-next-chapter ...] [--exam] [--plan FILE] [--write]

By default preview the split. --write requires a new folder with script.json and
timing.json, or the untouched index.tsx from new.py. Chapter boundaries follow
script order. With no boundaries, split every five scenes or before exam cards.
"""
import argparse
from contextlib import nullcontext
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import NamedTemporaryFile

from inputs import CACHE, ROOT, content, locked, read, safe_video, save
from new import camel
import scene_plan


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


def chapter(ids, cards, planned):
    code = ["import type React from 'react';", "import type {SceneProps, VideoDef} from '../../../engine';"]
    imports = {}
    if cards.intersection(ids):
        imports["../../../kits/exam"] = {"questionCard"}
        imports["../_shared"] = {"Ask"}
        imports["./script.json"] = {"script"}
    for sid in ids:
        if sid in planned:
            for module, names in planned[sid].imports.items():
                imports.setdefault(module, set()).update(names)
    for module, members in imports.items():
        names = ", ".join(sorted(members))
        spec = names if module.endswith(".json") else "{" + names + "}"
        code.append(f"import {spec} from '{module}';")
    names, sounds = [], []
    for j, sid in enumerate(ids, 1):
        key = sid if "-" not in sid else f"'{sid}'"
        names.append(f"{key}: Scene{j}")
        visual = planned.get(sid)
        if visual:
            body = visual.body
        elif sid in cards:
            body = f"questionCard(Ask, script, '{sid}')"
        else:
            body = f"() => null /* UNFINISHED_SCENE {sid} */"
        code += ["", f"const Scene{j}: React.FC<SceneProps> = {body};"]
        if visual and visual.sound:
            code.append(f"const sound{j}: NonNullable<VideoDef['sounds']>[string] = {visual.sound};")
            sounds.append(f"{key}: sound{j}")
    code += ["", "export const scenes = {" + ", ".join(names) + "};",
             "export const sounds: VideoDef['sounds'] = {" + ", ".join(sounds) + "};"]
    return "\n".join(code) + "\n"


def generate(video, script, starts=(), exam=False, planned=None):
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
        for sid in ids:
            key = sid if "-" not in sid else f"'{sid}'"
            prop = "." + sid if "-" not in sid else f"['{sid}']"
            mapping.append(f"{key}: {alias}.scenes{prop}")
        sounds.append("..." + alias + ".sounds")
        files[letter + ".tsx"] = chapter(ids, cards, planned or {})
    ident = video.split("/")[1]
    export = camel(ident)
    root = [*imports, "", f"export const {export}: VideoDef = {{", f"  id: '{ident}',", "  script,", "  timing,", *options,
            "  scenes: {" + ", ".join(mapping) + "},", "  sounds: {" + ", ".join(sounds) + "},", "};"]
    files["index.tsx"] = "\n".join(root) + "\n"
    return groups, files


def baseline(video):
    return CACHE / "scene-plans" / video / "generated.json"


def write(video, files, planned=None):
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
    if any(" from '../_shared';" in text for text in files.values()) and not (d.parent / "_shared.tsx").is_file():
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
    if planned:
        save(baseline(video), {"files": files, "planned": list(planned)})
    else:
        baseline(video).unlink(missing_ok=True)


def revise(video, sid, groups, files):
    """Change just one unedited generated scene. Never adopt other edits into the baseline."""
    folder = Path("src/videos") / video
    record = read(baseline(video))
    if (not isinstance(record, dict) or not isinstance(record.get("planned"), list)
            or sid not in record["planned"] or not isinstance(record.get("files"), dict)):
        raise ValueError(f"No generated baseline for {sid}. Use --emit to review the new drawing separately.")
    old = record["files"]
    entry = folder / "index.tsx"
    index = files["index.tsx"]
    if entry.is_symlink() or index != old.get("index.tsx") or entry.read_bytes() != index.encode():
        raise ValueError("Chapter map changed. Check the original split and --exam options, or use --emit.")
    name, ids = next((n, group) for n, group in zip(files, groups) if sid in group)
    path = folder / name
    if path.is_symlink() or not path.is_file() or not isinstance(old.get(name), str):
        raise ValueError(f"Missing or replaced chapter {path}.")
    before = path.read_bytes()
    request = {"number": ids.index(sid) + 1, "sid": sid, "original": old[name],
               "current": before.decode(), "updated": files[name]}
    result = subprocess.run(["node", str(Path(__file__).with_name("revise.mjs"))],
                            input=json.dumps(request), capture_output=True, text=True)
    if result.returncode:
        raise ValueError(f"{sid}: {result.stderr.strip()}. No files written. Use --emit for a manual change.")
    change = json.loads(result.stdout)
    if change["current"].encode() == before:
        return False
    with NamedTemporaryFile(dir=folder, prefix=".revision-", delete=False) as temp:
        tmp = Path(temp.name)
        try:
            temp.write(change["current"].encode())
            temp.close()
            tmp.chmod(path.stat().st_mode & 0o777)
            if (entry.is_symlink() or path.is_symlink() or path.read_bytes() != before
                    or entry.read_bytes() != index.encode()):
                raise ValueError("Files changed during revision. Nothing replaced.")
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)
    old[name] = change["original"]
    save(baseline(video), record)
    return True


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("video")
    parser.add_argument("starts", nargs="*")
    parser.add_argument("--exam", action="store_true", help="make two-line question cards using the series' Ask layout")
    parser.add_argument("--plan", type=Path, help="validate and expand selected scenes from a JSON plan after alignment")
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--write", action="store_true", help="create the scene files in a new video")
    actions.add_argument("--revise", metavar="SCENE", help="update one previously generated, untouched drawing and its sound")
    actions.add_argument("--emit", action="store_true", help="print just the planned scenes as one TSX module")
    actions.add_argument("--questions", action="store_true", help="print focus questions for scenes.sh --review")
    args = parser.parse_intermixed_args()
    if args.plan:
        args.plan = args.plan.absolute()
    elif args.emit or args.questions or args.revise is not None:
        parser.error("--emit, --questions and --revise need --plan")
    os.chdir(ROOT)
    safe_video(args.video)
    try:
        folder = Path("src/videos") / args.video
        with locked("series:" + args.video.split("/")[0]) if args.write or args.revise is not None else nullcontext():
            script = read(folder / "script.json")
            planned = {}
            if args.plan:
                _, cards = split(script, args.starts, args.exam)
                plan = scene_plan.loads(args.plan.read_text())
                if args.revise is not None:
                    if args.revise not in plan:
                        raise ValueError(f"{args.revise} is missing from the plan")
                    plan = {args.revise: plan[args.revise]}
                planned = scene_plan.compile_plan(plan, script, read(folder / "timing.json"), folder, cards, args.exam)
            groups, files = generate(args.video, script, args.starts, args.exam, planned)
            if args.revise is not None:
                changed = revise(args.video, args.revise, groups, files)
                print(("Revised " if changed else "No changes to ") + args.revise + ". Recheck the scene and its timing.")
                sys.exit(0)
            if args.emit:
                print(chapter(list(planned), set(), planned), end="")
                sys.exit(0)
            if args.questions:
                for visual in planned.values():
                    for question in visual.questions:
                        print(question)
                sys.exit(0)
            for name, ids in zip(files, groups):
                print(name, " ".join(ids))
            if planned:
                print(f"{len(planned)} planned scenes, {sum(x.words for x in planned.values())} exact word cues.")
            if args.write:
                write(args.video, files, planned)
                print("Created index.tsx and the chapters. Replace every UNFINISHED_SCENE before the full check.")
            else:
                print("Preview only. Add --write to create the chapters.")
    except (ValueError, OSError) as e:
        sys.exit(str(e))
