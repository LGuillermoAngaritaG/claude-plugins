#!/usr/bin/env python3
"""Checks a video before rendering: scenes match the script, and every timed cue lands inside its scene.

Usage: check.py <series | series/id> [...]   Exits 1 if anything is wrong.
Keep direct line and word cues visible in each scene for preflight.
"""
import json
import math
import os
import re
import sys
from pathlib import Path

PACE = [0.4, 0.3, 0.7]  # same as src/engine.tsx: the pause before, between and after the lines of a scene
ROOT = Path(__file__).resolve().parent.parent
LOOKS = {"sketch": "SKETCH", "story": "STORY", "ad": "AD", "app": "APP", "explainer": "EXPLAIN", "cutout": "CUTOUT", "particles": "PARTICLES", "diagram": "DIAGRAM"}  # the "type" of a script.json and the look its VideoDef must name
SHORT = (45, 150)  # seconds of a Short made on its own (the shorts plugin), as long as its idea needs; "seconds": [min, max] in script.json for another brief
# Words that state a number. In an explainer each one must appear in a claim of facts.json, which says where it comes from.
NUMBER_WORDS = {"eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety", "hundred", "thousand", "million", "billion", "percent", "quarter", "third"}


def plain(line: str) -> str:
    """A line without its voice tags (<short pause>, <gasp>, <sigh> ...): what is said and shown. The Google voice
    performs the tags; every tool that turns lines into words reads them through this."""
    return re.sub(r"\s+", " ", re.sub(r"<[^<>]*>", " ", line)).strip()


def numbers(line: str) -> set[str]:
    """The numbers a line of narration states: digits, and number words from twelve up, percent, a quarter, a third."""
    words = [w.rstrip(".,") for w in re.findall(r"[a-z]+|\d[\d.,]*", plain(line).lower())]  # "in 2017." states 2017
    return {w for w in words if w[0].isdigit() or w in NUMBER_WORDS or w.rstrip("s") in NUMBER_WORDS}


def upright(script: dict) -> bool:
    """A Short, 1080 x 1920: a sketch, a story, a cutout, a particles or diagram video, any other video with "shape": "upright", or one cut from a long video."""
    return script.get("type") in ("sketch", "story", "cutout", "particles", "diagram") or script.get("shape") == "upright" or bool(script.get("from"))


def closing(vid: str, script: dict) -> int:
    """A channel with a "closing" line (src/channels/<name>.json) ends each of its videos on it. A Short is left out:
    one cut from a longer video does not end the video, and the description of every Short carries the channel's note."""
    if not script.get("channel") or upright(script):
        return 0
    p = ROOT / "src/channels" / f"{script['channel']}.json"
    if not p.exists():
        print(f'{vid}: "channel": "{script["channel"]}" has no profile {p.relative_to(ROOT)}')
        return 1
    line = json.loads(p.read_text()).get("closing")
    last = plain(script["scenes"][-1]["lines"][-1]) if script["scenes"][-1]["lines"] else ""
    if line and line.lower() not in last.lower():
        print(f'{vid}: the channel ends each video on "{line}"; the last line says "{last[:60]}"')
        return 1
    return 0


WPM = 155  # the slowest pace of a channel video, words a minute with pauses: at 135 to 146 the user watched at 1.1x


def viewer(vid: str, script: dict, timing: dict) -> int:
    """Once voiced, a channel's explainer keeps a pace of at least WPM words a minute. A Short cut from a long video is
    left out. How it opens and ends is free: scripts/variety.py only stops what the channel's last videos already did."""
    if not script.get("channel") or script.get("from"):
        return 0
    scenes, bad = script["scenes"], 0
    if all(timing.get(s["id"]) for s in scenes):
        words = sum(len(plain(line).split()) for s in scenes for line in s["lines"])
        wpm = words / sum(scene_time(script, timing, s)[1] for s in scenes) * 60
        if wpm < WPM:
            print(f'{vid}: {wpm:.0f} words a minute is slow (at least {WPM}): a faster "speed" for the local voice, a brisker "style" for a Google voice, or shorter pauses')
            bad += 1
    return bad


TEST = (10, 30)  # seconds of a test of the free lane


def free_look(vid: str, script: dict) -> int:
    """A video of the free lane draws its own look, in its folder or its series. Readable text is not free: the
    smallest text, and in an upright video the area YouTube's buttons and title leave clear."""
    d = ROOT / "src/videos" / vid
    src = "\n".join(f.read_text() for f in [*sorted(d.glob("*.tsx")), *sorted(d.parent.glob("_*.tsx"))])
    safe = re.search(r"\bsafe:\s*\[\s*(\d+),\s*(\d+),\s*(\d+),\s*(\d+)\s*\]", src)
    small = re.search(r"\bminText:\s*(\d+)", src)
    if not re.search(r"\blook[:,]", (d / "index.tsx").read_text()) or not safe or not small:
        print(f"{vid}: a free video sets its own `look` with `safe: [x0, y0, x1, y1]` and `minText`, written as numbers")
        return 1
    bad = 0
    if int(small[1]) < 28:
        print(f"{vid}: minText {small[1]} is too small to read on a phone (at least 28)")
        bad += 1
    x0, y0, x1, y1 = map(int, safe.groups())
    if upright(script) and (x0 < 70 or y0 < 220 or x1 > 1010 or y1 > 1520):
        print(f"{vid}: `safe` {[x0, y0, x1, y1]} runs under YouTube's own buttons and title (inside 70, 220, 1010, 1520)")
        bad += 1
    return bad


def news(vid: str, script: dict) -> int:
    """A news briefing (news-video skill): every claim has the "date" its source was published, every story's page was
    taken (scripts/shots.mjs), and every story's "cue" is said in its scene, because the page's marker waits for it."""
    d = ROOT / "src/videos" / vid
    bad = 0
    f = d / "facts.json"
    for c in json.loads(f.read_text()).get("claims", []) if f.exists() else []:
        if not c.get("date"):
            print(f'{vid}: a news claim has the "date" its source was published: {json.dumps(c)[:80]}')
            bad += 1
    shots = json.loads((d / "shots.json").read_text()) if (d / "shots.json").exists() else {}
    for s in script["scenes"]:
        name = s.get("shot")
        if name and not (name in shots and (ROOT / "public" / shots[name]["src"]).exists()):
            print(f'{vid}/{s["id"]}: its page "{name}" is not taken: list it in "shots" and run scripts/shots.mjs')
            bad += 1
        cue = s.get("cue", "").lower()
        if cue and not any(w.startswith(cue) for line in s["lines"] for w in re.findall(r"[a-z0-9']+", plain(line).lower())):
            print(f'{vid}/{s["id"]}: its "cue" "{s["cue"]}" is not said in its lines')
            bad += 1
    return bad


def facts(vid: str, script: dict) -> int:
    """An explainer lists every claim and its source in facts.json; every number of the narration must be in a claim."""
    f = ROOT / "src/videos" / vid / "facts.json"
    if not f.exists():
        print(f'{vid}: an explainer needs facts.json: {{"claims": [{{"says": "...", "source": "https://..."}}]}}')
        return 1
    claims = json.loads(f.read_text()).get("claims", [])
    bad = 0
    for c in claims:
        if not c.get("says") or not c.get("source"):
            print(f'{vid}: every claim in facts.json has "says" and "source": {json.dumps(c)[:80]}')
            bad += 1
    said = " ".join(c.get("says", "") for c in claims).lower()
    for s in script["scenes"]:
        for i, line in enumerate(s["lines"]):
            missing = sorted(n for n in numbers(line) if n not in said)
            if missing:
                print(f'{vid}/{s["id"]} {i}: says {", ".join(missing)}, which no claim of facts.json covers')
                bad += 1
    # The sources, readable, for the video's description; a Short (short.py) carries only its chapters' part of them.
    refs = ROOT / "src/videos" / vid / "references.md"
    if not refs.exists():
        print(f"{vid}: an explainer lists its sources for the description in references.md (explainer-video skill, Stage 1)")
        return bad + 1
    if not script.get("from"):
        listed = refs.read_text()
        for url in sorted({u.rstrip(";,") for c in claims for u in re.findall(r"https?://\S+", c.get("source", ""))}):
            if url not in listed:
                print(f"{vid}: the source {url} of facts.json is not in references.md")
                bad += 1
    return bad


def cues(clips: list, pace: list = PACE) -> tuple[list[float], float]:
    """When each narration line of a scene starts, and how long the scene lasts, in seconds."""
    lead, gap, tail = pace
    b, t, last = [], lead, 0.0
    for clip in clips:
        b.append(t)
        last = clip.get("gap", gap)
        t += clip["dur"] + last
    return b, t - last + tail


def scene_time(script: dict, timing: dict, scene: dict) -> tuple[list[float], float]:
    """Match the engine's layout, including a hold without a voice and JS Math.round at half frames."""
    b, dur = cues(timing[scene["id"]], script.get("pace", PACE))
    return b, math.floor((dur + scene.get("hold", 0)) * 30 + 0.5) / 30


def cue_key(word):
    """Ignore sentence punctuation, retain signs, decimal points, units and internal punctuation."""
    return word.lower().lstrip("!?:;…¿¡\"'“”‘’").rstrip(".,!?:;…¿¡\"'“”‘’")


def exact_cue(scene, clips, cue):
    """Resolve a planned [line, word, optional zero-based occurrence]. Match kits/cues.ts."""
    if (not isinstance(cue, list) or len(cue) not in (2, 3) or type(cue[0]) is not int
            or not isinstance(cue[1], str) or len(cue[1].split()) != 1 or cue[1] != cue[1].strip()
            or len(cue) == 3 and (type(cue[2]) is not int or cue[2] < 0)):
        raise ValueError("expected [line, word] or [line, word, occurrence], counting from zero")
    line, word = cue[:2]
    if not any(c.isalnum() for c in cue_key(word)) or not 0 <= line < len(scene["lines"]):
        raise ValueError(f"invalid cue {cue!r}")
    clip = clips[line] if isinstance(clips, list) and line < len(clips) else None
    row = clip.get("words") if isinstance(clip, dict) else None
    # align.py rounds word boundaries to hundredths and clip length to milliseconds.
    # A 3.477 second recording can legitimately end with a word at 3.48.
    if (not isinstance(row, list) or not row or type(clip.get("dur")) not in (int, float)
            or not math.isfinite(clip["dur"]) or clip["dur"] <= 0 or any(
            not isinstance(w, list) or len(w) != 3 or not isinstance(w[0], str) or
            any(type(x) not in (int, float) or not math.isfinite(x) for x in w[1:]) or
            not 0 <= w[1] <= w[2] <= clip["dur"] + 0.0055 for w in row)
            or any(a[1] > b[1] for a, b in zip(row, row[1:]))
            or [w[0] for w in row] != plain(scene["lines"][line]).split()):
        raise ValueError(f"line {line} needs current aligned words. Run scripts/build.sh --voice-only")
    hits = [w[1] for w in row if cue_key(w[0]) == cue_key(word)]
    n = cue[2] if len(cue) == 3 else 0
    if n >= len(hits) or len(cue) == 2 and len(hits) != 1:
        times = ", ".join(f"{s:g}s" for s in hits) or "none"
        raise ValueError(f"{cue!r} needs one exact match. Line {line} matches at {times}. "
                         "Choose a unique word or specify its zero-based occurrence.")
    return hits[n], " ".join(cue_key(w[0]) for w in row)


def check_exact(scene, clips, body, clock=None):
    """Check literal cueAt calls, including the sound callback beside each generated scene."""
    bad = []
    if not any(name in body for name in ("cueAt", "cueOrder", "cueHold")):
        return bad
    positions = {}
    for m in re.finditer(r'''"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\\n])*'|//[^\n]*|/\*[\s\S]*?\*/|(\bcueAt\s*\()''', body):
        if not m[1]:
            continue
        # The generator uses JSON literals, so even a quote in a spoken word is unambiguous.
        try:
            first = re.match(r"\s*words\s*,\s*", body[m.end():])
            if not first:
                raise ValueError("use the scene's words directly")
            start = m.end() + first.end()
            args = []
            for _ in range(4):
                start += len(body[start:]) - len(body[start:].lstrip())
                value, end = json.JSONDecoder().raw_decode(body, start)
                args.append(value)
                sep = re.match(r"\s*([,)])", body[end:])
                if not sep:
                    raise ValueError("expected a literal cueAt call")
                if sep[1] == ")":
                    break
                start = end + sep.end()
            if len(args) not in (2, 4) or sep[1] != ")":
                raise ValueError("cueAt needs a word and line, plus both occurrence and aligned text when repeated")
            when, text = exact_cue(scene, clips, args[:3])
            if len(args) == 4 and text != args[3]:
                raise ValueError(f"line {args[0]} changed. Recheck the occurrence of {args[1]!r}")
            binding = re.search(r"\bconst\s+(\w+)\s*=\s*$", body[body.rfind("\n", 0, m.start()) + 1:m.start()])
            if binding:
                positions[binding[1]] = (args[0], when)
        except ValueError as e:
            bad.append(f"cueAt: {e}")
    b, end = clock or cues(clips)
    times = {f"b[{i}]": t for i, t in enumerate(b)}
    times.update({name: b[i] + offset for name, (i, offset) in positions.items()})
    times["dur"] = end
    for ordered in re.findall(r"^\s*cueOrder\(([^)]*)\)", body, re.M):
        points = [times.get(name.strip()) for name in ordered.rstrip().rstrip(",").split(",")]
        if None in points or any(x >= y for x, y in zip(points, points[1:])):
            bad.append(f"check the reveal order in cueOrder({ordered}) after changing the narration")
    if "cueHold" in body:
        for spec in re.findall(r"^\s*cueHold\(([^)]*)\)", body, re.M):
            try:
                first, stop, seconds = (x.strip() for x in spec.rstrip().rstrip(",").split(","))
                minimum = float(seconds)
                if not 0 < minimum or not times[stop] - times[first] + 1e-8 >= minimum:
                    bad.append(f"leave at least {seconds} seconds after {first} for the reveal before the cut")
            except (KeyError, ValueError):
                bad.append(f"check the start, end and seconds in cueHold({spec})")
    return bad


def write_timing(path: Path, timing: dict) -> None:
    """Keep one clip per line and avoid invalidating the bundler when the voice did not change."""
    body = ",\n".join(f' {json.dumps(k)}: [\n' + ",\n".join("  " + json.dumps(c, ensure_ascii=False) for c in v) + "\n ]" for k, v in timing.items())
    text = "{\n" + body + "\n}\n"
    if path.is_file():
        old = path.read_text()
        if text == old:
            return
        # TTS and alignment add clip fields in different orders. Preserve an
        # equivalent file byte for byte, including the ordered list of scenes.
        try:
            previous = json.loads(old)
        except ValueError:
            previous = None
        if (isinstance(previous, dict) and list(previous) == list(timing)
                and json.dumps(previous, sort_keys=True) == json.dumps(timing, sort_keys=True)):
            return
    tmp = path.with_suffix(f".{os.getpid()}.tmp")
    try:
        tmp.write_text(text)
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def table(vid: str) -> None:
    """Prints the timing of a video: what a scene needs to place its cues. Called by the voice step."""
    d = ROOT / "src/videos" / vid
    script = json.loads((d / "script.json").read_text())
    timing = json.loads((d / "timing.json").read_text())
    words = sum(len(plain(line).split()) for s in script["scenes"] for line in s["lines"])
    start, rows = 0.0, []
    for scene in script["scenes"]:
        b, dur = scene_time(script, timing, scene)
        rows.append(f"  {scene['id']:<12} {int(start // 60)}:{start % 60:04.1f}  {dur:5.1f}   " + "  ".join(f"{x:.1f}" for x in b))
        start += dur
    print(f"{vid}: {words} words, {int(start // 60)}:{int(start % 60):02d} with pauses")
    print("  scene        starts  lasts   b[0], b[1], ... = when each line starts, in seconds into the scene")
    print("\n".join(rows))


def podcast_terms(vid: str, plan: dict, timing: dict) -> int:
    """The diagrams in podcastVideo are built from plan.json, including repeated word cues."""
    bad = 0
    for topic in plan["scenes"]:
        sid = topic["id"]
        clips = timing.get(sid, [])
        if len(topic["terms"]) > 6:
            print(f"{vid}/{sid}: at most six terms fit")
            bad += 1
        for term in topic["terms"]:
            line, n = term["line"], term.get("n", 0)
            cue = re.sub(r"[\W_]", "", term["cue"].lower())
            words = clips[line].get("words", []) if 0 <= line < len(clips) else []
            if not cue or n < 0 or sum(re.sub(r"[\W_]", "", w[0].lower()).startswith(cue) for w in words) <= n:
                print(f"{vid}/{sid}: line {line} needs cue {term['cue']!r} occurrence {n + 1} for {term['term']}")
                bad += 1
    return bad


def check(vid: str, *, preview=()) -> int:
    return sum(findings(vid, preview=preview))


def findings(vid: str, *, preview=()) -> tuple[int, int]:
    """Count blocking and editorial findings separately. Both fail a build.

    Pacing, runtime and viewer questions can be revised while inspecting a
    valid picture. Missing evidence, bad cues and incomplete scenes cannot.
    """
    d = ROOT / "src/videos" / vid
    src = (d / "index.tsx").read_text()
    script = json.loads((d / "script.json").read_text())
    timing = json.loads((d / "timing.json").read_text())
    m = re.search(r"\bscenes\s*:\s*\{([^}]*)\}", src)
    podcast = re.search(r"= podcastVideo\('([^']+)', plan, script, timing,", src)
    if not m and not podcast:
        print(f"{vid}: no `scenes: {{id: Component, ...}}` map found")
        return 1, 0
    # `id: Component`; an id with a dash is quoted: `'now-wins': A.scenes['now-wins']`.
    def pairs(text):
        out = {}
        for pair in text.split(","):
            if not pair.strip():
                continue
            k, sep, value = pair.partition(":")
            name = k.strip().strip("'\"")
            if not re.fullmatch(r"[\w-]+", name) or name in out or (sep and not value.strip()):
                return {}
            out[name] = value.strip() if sep else name
        return out
    if podcast:
        # podcastVideo constructs the map and checks every imported diagram when the composition loads.
        plan = json.loads((d / "plan.json").read_text())
        if [s["id"] for s in plan["scenes"]] != [s["id"] for s in script["scenes"]]:
            print(f"{vid}: plan.json and script.json scenes differ")
            return 1, 0
        mapping = {s["id"]: "" for s in plan["scenes"]}
    else:
        mapping = pairs(m.group(1))
    def scenes_in(code: str) -> dict:
        parts = re.split(r"\nconst (\w+): React\.FC<SceneProps>", code.split("\nexport const")[0])  # what follows is not part of the last scene
        return {parts[i]: parts[i + 1] for i in range(1, len(parts) - 1, 2)}

    def drawing_bodies(d, src, mapping):
        bodies = scenes_in(src)
        # A long video coded in several scene files maps `hook: A.scenes.hook`: read each scene in the file it is written in.
        chapter_files = {}
        for comp in mapping.values():
            ref = re.fullmatch(r"(\w+)\.scenes(?:\.(\w+)|\[['\"]([\w-]+)['\"]\])", comp)
            imp = ref and re.search(rf"""import \* as {ref.group(1)} from ['"]\./([\w-]+)['"]""", src)
            if imp and (d / f"{imp.group(1)}.tsx").exists():
                filename = imp.group(1)
                if filename not in chapter_files:
                    code = (d / f"{filename}.tsx").read_text()
                    local = re.search(r"export const scenes[^=]*= \{([^}]*)\}", code)
                    chapter_files[filename] = (pairs(local.group(1)) if local else {}, scenes_in(code))
                names, parts = chapter_files[filename]
                bodies[comp] = parts.get(names.get(ref.group(2) or ref.group(3), ""), "")
        return bodies

    bodies = drawing_bodies(d, src, mapping)
    # A Short uses the parent's drawings, but its OWN line and word clocks.
    # Check inherited exact anchors even when the parent itself is cached.
    inherited_cues = {}
    if script.get("from") and re.fullmatch(r"[\w-]+/[\w-]+", script["from"]):
        folder = ROOT / "src/videos" / script["from"]
        entry = folder / "index.tsx"
        if entry.is_file():
            code = entry.read_text()
            table = re.search(r"\bscenes\s*:\s*\{([^}]*)\}", code)
            if table:
                refs = pairs(table[1])
                parent = drawing_bodies(folder, code, refs)
                inherited_cues = {sid: parent.get(ref, "") for sid, ref in refs.items() if sid in mapping}

    bad = podcast_terms(vid, plan, timing) if podcast else 0
    # Chapter authors can check their own completed scenes while other files
    # are in progress. Full previews and builds must reject every placeholder.
    def unfinished(folder):
        return {sid for f in folder.glob("*.tsx") for sid in re.findall(r"UNFINISHED_SCENE ([\w-]+)", f.read_text())}
    pending = unfinished(d)
    if script.get("from") and re.fullmatch(r"[\w-]+/[\w-]+", script["from"]):
        inherited = unfinished(ROOT / "src/videos" / script["from"])
        pending.update(inherited.intersection(s["id"] for s in script["scenes"]))
    if preview and not any(p.startswith("@") for p in preview):
        pending.intersection_update(re.split(r"[:#]", p, 1)[0] for p in preview)
    if pending:
        print(f"{vid}: finish the visuals for {', '.join(sorted(pending))}")
        bad += len(pending)
    if (podcast.group(1) != d.name if podcast else f"id: '{d.name}'" not in src):
        print(f"{vid}: the VideoDef `id` must be the folder name")
        bad += 1
    if re.search(r'tex="[^"\n]*\\\\[A-Za-z]', src):
        print(f'{vid}: a tex="..." attribute has a doubled backslash; inside quotes write one, as in tex="\\frac{{a}}{{b}}"')
        bad += 1
    kind = script.get("type", "math")
    # A look that grew out of the free lane is a kit of its own name: "papercraft" is PAPERCRAFT of src/kits/papercraft.tsx.
    grown = kind not in LOOKS and re.fullmatch(r"[a-z][a-z0-9-]*", kind) and (ROOT / "src/kits" / f"{kind}.tsx").exists()
    look = (kind.upper().replace("-", "_") if grown else LOOKS.get(kind, "?")) + ("_V" if kind == "explainer" and script.get("shape") == "upright" else "")
    # Full-bleed app footage can have its own phone-safe look, checked by the layout probe.
    custom_app = kind == "app" and re.search(r"look:\s*(?:appLook\(|\{[^{}]*\bsafe:\s*\[[^\]]+\][^{}]*\bminText:)", src)
    test = script.get("lane") == "test"
    if kind == "free":
        bad += free_look(vid, script) + (0 if script.get("case") == "fiction" else facts(vid, script)) + (0 if test else closing(vid, script))
    elif kind != "math" and not custom_app and (not (kind in LOOKS or grown) or not re.search(rf"look: {look}\b", src)):
        print(f'{vid}: "type": "{kind}" needs `look: {look}` in its VideoDef (types: math, {", ".join(LOOKS)}; "free" for a look of its own)')
        bad += 1
    editorial = 0
    if kind == "explainer":
        bad += facts(vid, script) + closing(vid, script)
        editorial += viewer(vid, script, timing)
    import variety  # it reads scripts through this file
    for problem in variety.problems(vid, script):
        print(f"{vid}: {problem}")
        editorial += 1
    if script.get("format") == "news":
        bad += news(vid, script)
    if kind == "story" and script.get("case") not in ("fiction", "real"):
        print(f'{vid}: a story says what it is: "case": "fiction" or "case": "real"')
        bad += 1
    if script.get("case") == "real" and not script.get("sources"):
        print(f'{vid}: a real case lists where every fact comes from, in "sources"')
        bad += 1
    # Keep the sound gate when a planned chapter owns the callback.
    sounds = set(re.findall(r"name: '([a-z][\w-]*)'", src))
    for body in (*bodies.values(), *inherited_cues.values()):
        for callback in re.findall(r"^const sound\d+: NonNullable<VideoDef\['sounds'\]>.{0,}", body, re.M):
            sounds.update(re.findall(r"""\bname:\s*['"]([a-z][\w-]*)['"]""", callback))
    for name in sounds:
        if not (ROOT / "public/sfx" / f"{name}.wav").exists():
            print(f"{vid}: no sound named {name} in public/sfx")
            bad += 1
    for name in script.get("images", {}):
        if not list((ROOT / "public/art" / vid).glob(f"{name}.*")):
            print(f"{vid}: image {name} is not made yet, run scripts/art.py")
            bad += 1
    # Real footage is credited from footage.json, so every piece a scene plays must have come in through footage.py.
    listed = json.loads((d / "footage.json").read_text()) if (d / "footage.json").exists() else {}
    for name in sorted({n for f in d.glob("*.tsx") for n in re.findall(r"/footage/([\w-]+)\.mp4", f.read_text())}):
        if name not in listed or not (ROOT / "public/art" / vid / "footage" / f"{name}.mp4").exists():
            print(f"{vid}: footage {name} did not come in through scripts/footage.py, so nobody knows where it is from")
            bad += 1
    ids = [s["id"] for s in script["scenes"]]
    if not ids or len(ids) != len(set(ids)):
        print(f"{vid}: use a nonempty list of scenes with distinct ids")
        bad += 1
    for sid in ids:
        if sid not in mapping:
            print(f"{vid}/{sid}: in the script but not in the scenes map")
            bad += 1
    total = 0.0
    for scene in script["scenes"]:
        sid = scene["id"]
        if not isinstance(timing.get(sid), list) or len(timing[sid]) != len(scene["lines"]):
            print(f"{vid}/{sid}: timing.json is stale, run the tts step again")
            bad += 1
            continue
        b, dur = scene_time(script, timing, scene)
        if dur <= 0:
            print(f"{vid}/{sid}: empty scene, give it a positive hold or a voice")
            bad += 1
        total += dur
        for i, plus in re.findall(r"(?<![\w.])b\[(\d+)\](?: \+ ([\d.]+))?", bodies.get(mapping.get(sid, ""), "")):
            i, plus = int(i), float(plus or 0)
            if i >= len(b):
                print(f"{vid}/{sid}: uses b[{i}] but the scene has {len(b)} lines")
                bad += 1
            elif b[i] + plus > dur - 1.2:
                print(f"{vid}/{sid}: b[{i}] + {plus:g} = {b[i] + plus:.1f}s, but the scene ends at {dur:.1f}s")
                bad += 1
        body = bodies.get(mapping.get(sid, ""), "")
        for error in check_exact(scene, timing[sid], body + "\n" + inherited_cues.get(sid, ""), (b, dur)):
            print(f"{vid}/{sid}: {error}")
            bad += 1
        # A cue on a word the line does not say stops the whole scene from rendering (said() throws): catch it here.
        key = lambda w: re.sub(r"[\W_]", "", w.lower())
        for i, word in re.findall(r"said\(words, (\d+), '([^']+)'\)", body):
            clip = timing[sid][int(i)] if int(i) < len(timing[sid]) else {}
            if "words" in clip and not any(key(str(w[0])).startswith(key(word)) for w in clip["words"]):
                print(f'{vid}/{sid}: cues on "{word}", which line {i} does not say')
                bad += 1
            elif "cueAt(" in body and sum(key(str(w[0])).startswith(key(word)) for w in clip.get("words", [])) > 1:
                print(f'{vid}/{sid}: ambiguous said() prefix "{word}" on line {i}. Prefer an exact cueAt anchor.')
    voiced = all(isinstance(timing.get(s["id"]), list) and len(timing[s["id"]]) == len(s["lines"]) for s in script["scenes"])
    lo, hi = TEST if test else script.get("seconds", SHORT)
    if (test or upright(script)) and not script.get("from") and voiced and not lo <= total <= hi:
        print(f'{vid}: {total:.0f} s, but a {"test" if test else "Short"} is {lo} to {hi} s: cut or add lines and voice it again' + ("" if test else ' (or "seconds" in script.json)'))
        editorial += 1
    words = sum(len(plain(line).split()) for s in script["scenes"] for line in s["lines"])
    print(f"{vid}: {len(ids)} scenes, {words} words, {int(total // 60)}:{int(total % 60):02d}, {bad + editorial} problem(s)")
    return bad, editorial


def expand(args: list[str]) -> list[str]:
    """`series/id` stays as it is; a bare `series` becomes all its videos."""
    out = []
    for a in args:
        found = [a] if "/" in a else sorted(f"{a}/{p.parent.name}" for p in (ROOT / "src/videos" / a).glob("*/script.json"))
        if not found or not (ROOT / "src/videos" / found[0] / "script.json").exists():
            sys.exit(f"no video or series named {a} in src/videos")
        out += found
    return out


if __name__ == "__main__":
    sys.exit(1 if sum(check(v) for v in expand(sys.argv[1:])) else 0)
