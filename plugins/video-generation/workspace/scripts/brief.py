#!/usr/bin/env python3
"""A small, read-only scene brief. Use it instead of loading a whole script and timing file.

python3 scripts/brief.py series/id                       # outline, files, scene ids
python3 scripts/brief.py series/id hook map --words      # selected lines and exact local word starts
python3 scripts/brief.py series/id 'hook#1-3' --words    # same line selector as scenes.sh and --draft --scene
python3 scripts/brief.py series/id @23.5 --find "Fee"   # line at an absolute timestamp and nearby source
python3 scripts/brief.py series/id 'all#3' --cues       # find code keyed to one narration line
python3 scripts/brief.py series/id 'all#3' --cue-index  # cue definitions and use locations
python3 scripts/brief.py series/id hook --source         # only this scene's local definition
python3 scripts/brief.py series/id --api kit            # active exports only
python3 scripts/brief.py series/id a.tsx --api kit      # plus the selected chapter brief
python3 scripts/brief.py series/id a.tsx --api Label Svg2D
python3 scripts/brief.py series/id hook --api used       # local props and helpers called here
"""
import argparse
import json
import math
from pathlib import Path
import re
import subprocess
import sys

import check
from inputs import ROOT, read, safe_video


def bindings(body):
    return dict(re.findall(r"""(?:^|,)\s*['"]?([\w-]+)['"]?\s*:\s*([^,]+?)\s*(?=,|$)""", body))


def source_map(d):
    """Source locations are navigation hints, never used to decide which files to build or type-check."""
    src = (d / "index.tsx").read_text() if (d / "index.tsx").is_file() else ""
    by_scene = {}
    local = re.search(r"(?:\bscenes:|podcastVideo\([^{}]+,)\s*\{([^{}]*)\}", src)
    if local:
        named = {}
        for names, module in re.findall(r"""import \{([^}]+)\} from ['"](\.[\w./-]+)['"]""", src):
            path = d / module
            file = path / "index.tsx" if path.is_dir() else path.with_suffix(".tsx")
            if file.is_file() and file.resolve().is_relative_to((ROOT / "src/videos").resolve()):
                named.update({name.strip(): file.resolve() for name in names.split(",")})
        factories = dict(re.findall(r"^const (\w+) = (\w+)\(", src, re.M))
        for key, comp in bindings(local[1]).items():
            owner, _, member = comp.partition(".")
            factory = factories.get(owner)
            by_scene[key] = ((named[factory], member) if factory in named and member.isidentifier()
                             else (named.get(comp, d / "index.tsx"), comp))
    for f in d.glob("*.tsx"):
        if f.name == "index.tsx":
            continue
        body = f.read_text()
        match = re.search(r"export const (?:scenes|diagrams)[^=]*=\s*\{([^{}]*)\}", body)
        if match:
            for key, comp in bindings(match[1]).items():
                if key not in by_scene or ".scenes" in by_scene[key][1]:
                    by_scene[key] = (f, comp)
    return by_scene


def sources(d, script):
    assets = d
    src = source_map(d)
    if script.get("from"):
        safe_video(script["from"])
        assets = ROOT / "src/videos" / script["from"]
        src.update(source_map(assets))
    return src, assets


def excerpt(d, ref):
    """Find the declaration down to the next peer. This is a reading aid, not an edit boundary."""
    file, component = ref
    path = file.name if file.parent == d else f"{file.parent.relative_to(ROOT / 'src/videos')}/{file.name}"
    lines = file.read_text().splitlines()
    head = re.compile(rf"^(\s*)(?:export )?(?:const|function|class) {re.escape(component)}\b")
    matches = [(len(m[1]), i) for i, line in enumerate(lines) if (m := head.match(line))]
    if not matches:
        return path, 0, []
    indent, start = min(matches)
    peer = re.compile(rf"^\s{{0,{indent}}}(?:export |const |function |class |type |interface |return )")
    end = next((i for i in range(start + 1, len(lines)) if peer.match(lines[i])), len(lines))
    # A planned chapter places a scene's sound callback directly after its drawing.
    numbered = re.fullmatch(r"Scene(\d+)", component)
    if numbered and end < len(lines) and lines[end].startswith(f"const sound{numbered[1]}: NonNullable<VideoDef['sounds']>"):
        end = next((i for i in range(end + 1, len(lines)) if peer.match(lines[i])), len(lines))
    return path, start + 1, lines[start:end]


def source_text(d, ref, find=None):
    """Output the scene declaration or two lines each side of literal matches, merging overlaps."""
    path, first, lines = excerpt(d, ref)
    if not lines:
        return f"See {path} for {ref[1]}. No local declaration found."
    if find is None:
        return "\n".join(lines).rstrip()
    hits = [i for i, line in enumerate(lines) if find.casefold() in line.casefold()]
    if not hits:
        return f"No literal match for {find!r} in {path} at line {first}. Check the caller and helpers."
    ranges = []
    for i in hits:
        lo, hi = max(0, i - 2), min(len(lines), i + 3)
        if ranges and ranges[-1][1] >= lo:
            ranges[-1][1] = hi
        else:
            ranges.append([lo, hi])
    return "\n".join(f"{path}:{first + a}-{first + b - 1}\n" + "\n".join(lines[a:b]) for a, b in ranges)


def cue_text(d, ref, sid, lo, hi, *, compact=False):
    """Locate direct line references and common named word cues. Never a dependency proof."""
    path, first, lines = excerpt(d, ref)
    module = ref[0].read_text()
    body = "\n".join(lines)
    indices = "|".join(str(i) for i in range(lo, hi + 1))
    props = re.search(r"\(\s*\{([^{}]*)\}\s*(?::\s*SceneProps)?\s*\)", body)
    names = {"b", "words"}
    if props:
        names.update(re.findall(r"\b(?:b|words)\s*:\s*(\w+)", props[1]))
    direct = re.compile(rf"\b(?:{'|'.join(sorted(names))})\s*\[\s*(?:{indices})\s*\]")
    said = rf"(?:said|sayN|saidN|cueAt)\(\s*\w+\s*,\s*(?:{indices})\s*,"
    # A podcast chapter commonly binds sayN(words, i, word) to w(i, word).
    # Only match helpers actually bound to a word clock inside this scene.
    aliases = re.findall(r"\bconst\s+(\w+)\s*=\s*\([^()\n]*\)\s*=>\s*(?:said|sayN|saidN)\(\s*\w+\s*,", body)
    # Some chapters factor that closure out of the scene. Require a matching
    # factory in this module and a binding in this component, not just s(0,...).
    for alias, factory, arg in re.findall(r"\bconst\s+(\w+)\s*=\s*(\w+)\(\s*(\w+)\s*\)", body):
        if arg in names and re.search(
                rf"\bconst\s+{factory}\s*=\s*\((\w+)[^()\n]*\)(?:\s*:\s*\w+)?\s*=>\s*"
                r"\([^()\n]*\)\s*=>\s*(?:said|sayN|saidN)\(\s*\1\s*,", module):
            aliases.append(alias)
    calls = [said]
    if aliases:
        calls.append(rf"(?:{'|'.join(aliases)})\(\s*(?:{indices})\s*,")
    call = re.compile(rf"\b(?:{'|'.join(calls)})")
    local = re.findall(rf"(?:\bconst\s+|,\s*)(\w+)\s*=\s*{call.pattern}", body)
    # Continuous cutouts usually build a word clock above the scene component,
    # then use its named fields throughout the camera, poses and drawing code.
    fields = []
    clock = re.search(r"\bconst\s+(\w+)\s*=\s*\{?\s*(?:\.\.\.)?beats\(", body)
    if clock:
        _, origin, rows = excerpt(d, (ref[0], "beats"))
        fields = re.findall(rf"\b(\w+)\s*:\s*(?:{said}|a\(\s*(?:{indices})\s*,)", "\n".join(rows))
    named = re.compile(rf"\b(?:{'|'.join(local)})\b") if local else None
    beat = re.compile(rf"\b{clock[1]}\.(?:{'|'.join(fields)})\b") if fields else None
    refs = {number: line for number, line in enumerate(lines, first)
            if direct.search(line) or call.search(line)}
    # A diagram or ad may put the camera and drawing on a global timeline,
    # outside a tiny sceneOf(...) declaration. Match both the id and the line.
    if re.search(r"\b(?:W|T|L|LS|line)\(\s*['\x22]", module):
        global_cue = re.compile(rf"""\b(?:W|T|L|LS|line)\(\s*['"]{re.escape(sid)}['"]\s*,\s*(?:{indices})\s*[,)]""")
        refs.update((n, line) for n, line in enumerate(module.splitlines(), 1) if global_cue.search(line))
    # Full lines for anchors, optional line numbers for their consumers.
    # Keep filenames on imports. Uses on an anchor line are already visible.
    anchors = refs.copy() if compact else {}
    uses = {}

    def collect(tag, offset, code, patterns):
        for n, line in enumerate(code, offset):
            if not tag and n in refs:
                continue
            for pattern in patterns:
                if pattern and pattern.search(line):
                    if compact:
                        for name in pattern.findall(line):
                            uses.setdefault((tag, name), set()).add(n)
                    if not tag:
                        refs[n] = line

    collect("", first, lines, (named, beat))
    imported = []
    if beat:
        # A shared clock can drive drawing, poses and the camera in adjacent files.
        siblings = re.findall(r"""from\s*['"]\./([\w-]+)['"]""", module)
        for name in sorted(set(siblings)):
            helper = ref[0].with_name(name + ".tsx")
            if not helper.is_file() or helper.is_symlink() or helper == ref[0]:
                continue
            code = helper.read_text().splitlines()
            imported.extend(f"{helper.name}:{n}  {line.strip()}"
                            for n, line in enumerate(code, 1) if beat.search(line))
            if compact:
                collect(helper.name + " ", 1, code, (beat,))
    if compact and uses:
        # Include beat definitions outside the component. Without a
        # recognizable definition, fall back to the expanded matches.
        if beat:
            keys = re.compile(rf"\b(?:{'|'.join(fields)})\s*:")
            anchors.update((n, row) for n, row in enumerate(rows, origin) if keys.search(row))
        if anchors:
            entries = [f"{n}  {row.strip()}" for n, row in sorted(anchors.items())]
            entries.extend(f"{tag}{name} " + " ".join(map(str, sorted(numbers)))
                           for (tag, name), numbers in uses.items())
            return "references", "\n".join([f"Cue index in {path}. Use --cues for full matching lines.", *entries])
    hits = [f"{n}  {refs[n].strip()}" for n in sorted(refs)] + imported
    if not hits:
        # Many opening titles, question cards and footage ads have no word
        # clock. A tiny self-contained scene is cheaper than another lookup.
        if body and len(lines) <= 16 and len(body) <= 1200:
            return "inline", body.rstrip()
        return "missing", f"No direct cue references in {path}. Check --source or --find for other timing logic."
    return "references", "\n".join([f"Direct cue references in {path} and local imports. Check nearby code before editing.", *hits])


def location(d, ref):
    if not ref:
        return ""
    path, first, lines = excerpt(d, ref)
    return f"{path}:{first}-{first + len(lines) - 1}" if first else path


def clock(script, timing, scene):
    clips = timing.get(scene["id"], [])
    lines = scene["lines"]
    valid = len(clips) == len(lines) and all(
        "dur" in c and ("words" not in c or [w[0] for w in c["words"]] == check.plain(line).split())
        for c, line in zip(clips, lines))
    return check.scene_time(script, {scene["id"]: clips}, scene) if valid else ([], None)


def moment(script, timing, value):
    """Locate the last cue at or before a frame, using the first line during lead-in."""
    match = re.fullmatch(r"(?:@|([\w-]+):)((?:\d*\.)?\d+)", value)
    if not match:
        sys.exit("Use @seconds or scene:seconds.")
    local = match[1]
    frame = math.floor(float(match[2]) * 30 + 0.5)
    for scene in script["scenes"]:
        if local and scene["id"] != local:
            continue
        b, dur = clock(script, timing, scene)
        if dur is None:
            sys.exit(f"{scene['id']}: missing or stale timing. Run the voice step first.")
        if frame < round(30 * dur):
            i = max([i for i, at in enumerate(b) if math.floor(at * 30 + 0.5) <= frame], default=0)
            return scene["id"], f"{i}-{i}" if b else None
        if local:
            break
        frame -= round(30 * dur)
    sys.exit(f"Outside the video or scene: {value}.")


def kit_files(d, script):
    """The default kit, series helpers and any explicitly imported companion kits."""
    src = ROOT / "src"
    paths = [src / "engine.tsx"]
    kind = script.get("type", "math")
    if kind == "math":
        paths.append(src / "kit.tsx")
        if any(re.fullmatch(r"(?:ask|q)\d+", row["id"]) for row in script["scenes"]):
            paths.append(src / "kits/exam.tsx")
    elif re.fullmatch(r"[\w-]+", kind):
        paths.append(src / "kits" / (kind + ".tsx"))
    if script.get("format") == "news":
        paths.append(src / "kits/news.tsx")
    if d.name.startswith("podcast-"):
        paths.extend(d.parent / "_podcast" / name for name in ("frame.tsx", "video.tsx"))
    paths.extend((d.parent / "_shared.tsx", d / "common.tsx"))
    if (d / "index.tsx").is_file():
        entry = (d / "index.tsx").read_text()
        for module in re.findall(r"""\bfrom\s*['"]\.\./\.\./\.\./(kit|kits/[\w-]+)['"]""", entry):
            paths.append(src / (module + ".tsx"))
    return [str(path) for path in dict.fromkeys(paths) if path.is_file()]


def symbols(d, names, selections, script):
    """Show only signatures and directly related prop types, including multiline declarations."""
    files = [d / "common.tsx", d.parent / "_shared.tsx", ROOT / "src/engine.tsx", ROOT / "src/kit.tsx",
             *sorted((ROOT / "src/kits").glob("*.tsx"))]
    auto = "used" in names
    if auto and (len(names) != 1 or not selections):
        sys.exit("Use --api used with a scene, line, timestamp or chapter that has a source location.")
    catalogue = "kit" in names
    if catalogue and len(names) != 1:
        sys.exit("Use --api kit on its own, or pass a list of component names.")
    request = dict(names=names, selections=[] if catalogue else selections,
                   kit=kit_files(d, script) if catalogue else [], fallback=[str(path) for path in files if path.is_file()])
    try:
        child = subprocess.run(["node", Path(__file__).resolve().with_name("signatures.mjs")],
                               input=json.dumps(request), cwd=ROOT, capture_output=True, text=True)
        if not child.returncode:
            print(child.stdout.rstrip())
            return
    except FileNotFoundError:
        pass
    # The plain-text brief also works before npm install or while a file
    # contains incomplete JSX. Never present an incomplete type as a signature.
    print("Signatures unavailable. Check Node dependencies and TypeScript syntax.")
    if catalogue:
        for path in request["kit"]:
            print(Path(path).relative_to(ROOT))
        return
    if auto:
        return
    found = set()
    for path in files:
        if not path.is_file():
            continue
        for n, line in enumerate(path.read_text().splitlines(), 1):
            m = re.match(r"export (?:const|function|type|interface|class) (\w+)", line)
            if m and m[1] in names:
                found.add(m[1])
                print(f"{path.relative_to(ROOT)}:{n} {m[1]}")
    if set(names) - found:
        print("No local definition found for", ", ".join(sorted(set(names) - found)))


def brief(video, selectors, words=False, api=(), span=None, *, source=False, find=None, cues=False, cue_index=False, index=None):
    safe_video(video)
    d = ROOT / "src/videos" / video
    script = read(d / "script.json")
    cues = cues or cue_index
    if list(api) == ["kit"] and not selectors and not (words or span or source or find is not None or cues):
        # New scenes often need only the catalogue. Skip potentially large
        # timing files, chapter bodies and the outline in that case.
        if script.get("from"):
            safe_video(script["from"])
            d = ROOT / "src/videos" / script["from"]
        return symbols(d, api, [], script)
    timing = read(d / "timing.json", {})
    scenes = script["scenes"]
    src, assets = index or sources(d, script)
    plan = {s["id"]: s for s in read(d / "plan.json", {}).get("scenes", []) if "id" in s}
    kind = script.get("format") or ("podcast" if video.split("/")[1].startswith("podcast-") else script.get("type", "math"))
    if source or find is not None:
        if not selectors or (find is not None and not find.strip()):
            sys.exit("Choose a scene and a nonempty query for --find, or a scene for --source.")
    if any(arg.startswith("@") or ":" in arg for arg in selectors):
        if len(selectors) != 1 or span is not None:
            sys.exit("Use one timestamp without --lines.")
        name, span = moment(script, timing, selectors[0])
        selectors = [name]
    if any("#" in arg for arg in selectors):
        pick = re.fullmatch(r"([\w-]+)#(\d+)(?:-(\d+))?", selectors[0])
        if span is not None or len(selectors) != 1 or not pick:
            sys.exit("Use one selector such as hook#1 or hook#2-4, with no --lines.")
        selectors, span = [pick[1]], f"{pick[2]}-{pick[3] or pick[2]}"
    if cues and not span:
        flag = "--cue-index" if cue_index else "--cues"
        sys.exit(f"Use {flag} with a narrated timestamp, scene#i or --lines A-B.")
    selected = set()
    for arg in selectors:
        ids = {s["id"] for s in scenes if s["id"] == arg or (s["id"] in src and src[s["id"]][0].name == arg)}
        if not ids:
            sys.exit(f"{video}: unknown scene or module {arg!r}. Run without selectors for the outline.")
        selected.update(ids)
    if span:
        if len(selected) != 1 or not re.fullmatch(r"\d+-\d+", span):
            sys.exit("Use --lines 2-4 with one scene. Indices start at 0 and include both endpoints.")
        lo, hi = map(int, span.split("-"))
        if not lo <= hi < len(next(s for s in scenes if s["id"] in selected)["lines"]):
            sys.exit("Line range outside the selected scene.")
    kind = f"{kind} {script.get('lang', 'en')} {script.get('shape', 'upright' if check.upright(script) else '')}".strip()
    print(f"{video} | {kind} | {script['title']}")
    if script.get("from"):
        print("Reuses", script["from"], "for visuals. Check both shapes.")
    if selected:
        print("Times in scene seconds. b[i] is the line start. ? means missing or stale timing.")
    frame = 0
    used = set()
    selections = []
    cue_result = "missing" if cues else None
    for j, scene in enumerate(scenes):
        sid, lines = scene["id"], scene["lines"]
        clips = timing.get(sid, [])
        b, dur = clock(script, timing, scene)
        valid = dur is not None
        start = frame
        frame = None if frame is None or not valid else frame + round(dur * 30)
        if selected and sid not in selected:
            continue
        ref = src.get(sid)
        if ref:
            used.add(ref[0])
            if selected and api and "kit" not in api:
                _, first, rows = excerpt(d, ref)
                selections.append(dict(path=str(ref[0]), first=first, last=first + len(rows) - 1))
        at = f"@{start / 30:.2f}" if start is not None else "@?"
        duration = f"{dur:.2f}s" if valid else "?s"
        heading = f"{sid} {at} +{duration} {location(d, ref)}".rstrip()
        if not selected:
            print(f"{heading} | {len(lines)} lines" + (f" | {plan[sid]['title']}" if sid in plan and 'title' in plan[sid] else ""))
            continue
        if j and not span and scenes[j - 1]["id"] not in selected:
            prev = scenes[j - 1]
            print(f"< {prev['id']} {(prev['lines'] or [''])[-1]}")
        print(heading)
        for i, line in enumerate(lines):
            if span and not lo <= i <= hi:
                continue
            c = clips[i] if valid else {}
            cue = f"{b[i]:.3f}" if valid else "?"
            print(f"b[{i}]={cue} {line}")
            if c.get("missed"):
                print("  speech flag", c["missed"])
            if words and c.get("words"):
                print("  " + " ".join(f"{w}@{b[i] + float(x):.3f}" for w, x, _ in c["words"]))
        if sid in plan:
            for term in plan[sid].get("terms", []):
                if span and not lo <= term["line"] <= hi:
                    continue
                print(f"  {term['term']} on b[{term['line']}] {term['cue']!r} #{term.get('n', 0) + 1}")
        if j + 1 < len(scenes) and not span and scenes[j + 1]["id"] not in selected:
            nxt = scenes[j + 1]
            print(f"> {nxt['id']} {(nxt['lines'] or [''])[0]}")
        if source or find is not None or cues:
            if ref and ref[0].parent != d:
                print("Shared definition. Check the local index.tsx for arguments and other videos before editing.")
            if not ref:
                print(f"No local source found for {sid}.")
            elif cues:
                cue_result, code = cue_text(d, ref, sid, lo, hi, compact=cue_index)
                print(code)
            else:
                print(source_text(d, ref, find))
    if selected:
        keys = set(read(assets / "art.json", {})) | set(read(assets / "sprites.json", {}))
        text = "\n".join(p.read_text() for p in used)
        present = sorted(k for k in keys if k in text)
        if present:
            print("Assets referenced in these modules", ", ".join(present))
        if (d / "facts.json").is_file():
            print("Use facts.json and references.md to verify claims and on-screen numbers.")
    if api:
        symbols(assets, api, selections, script)
    return cue_result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("video")
    parser.add_argument("selectors", nargs="*")
    parser.add_argument("--words", action="store_true", help="word starts for selected scenes")
    parser.add_argument("--lines", help="only lines A-B of one scene, e.g. --lines 2-4")
    parser.add_argument("--api", nargs="+", help="signatures by name, kit for active exports, used for direct calls in the selected scenes")
    code = parser.add_mutually_exclusive_group()
    code.add_argument("--source", action="store_true", help="include selected scene declarations")
    code.add_argument("--cues", action="store_true", help="show source lines using a selected narration cue")
    code.add_argument("--cue-index", action="store_true", help="cue declarations and use locations for a narrated line")
    code.add_argument("--find", help="show source around literal text in the selected scenes, ignoring case")
    args = parser.parse_args(argv)
    brief(args.video, args.selectors, args.words, args.api or (), args.lines,
          source=args.source, find=args.find, cues=args.cues, cue_index=args.cue_index)


if __name__ == "__main__":
    main()
