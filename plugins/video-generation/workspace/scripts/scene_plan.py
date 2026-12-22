"""Expand selected drawings into ordinary chapter TSX. No source evaluation or runtime plan."""
from collections import defaultdict
from dataclasses import dataclass
import json
import math
import re

import check


def loads(text):
    def unique(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError(f"duplicate key {key!r}")
            result[key] = value
        return result

    plan = json.loads(text, object_pairs_hook=unique)
    if not isinstance(plan, dict) or not plan:
        raise ValueError("A scene plan is a nonempty object keyed by scene id.")
    return plan


def fields(obj, required, optional=""):
    if not isinstance(obj, dict):
        raise ValueError("expected an object with " + required)
    missing = set(required.split()) - obj.keys()
    unknown = obj.keys() - set((required + " " + optional).split())
    if missing or unknown:
        raise ValueError(f"missing {sorted(missing)}, unknown {sorted(unknown)}")


def array(xs, lo, hi):
    if not isinstance(xs, list) or not lo <= len(xs) <= hi:
        raise ValueError(f"expected an array of {lo} to {hi} entries")
    return xs


def literal(text, limit=100):
    if (not isinstance(text, str) or not text.strip() or len(text) > limit or not text.isprintable()
            or "UNFINISHED_SCENE" in text):
        raise ValueError(f"expected one non-empty line of text up to {limit} characters, got {text!r}")
    return json.dumps(text, ensure_ascii=False)


def child(text, limit):
    """Keep simple labels editable as JSX text. Preserve whitespace and special characters exactly."""
    quoted = literal(text, limit)
    if text != text.strip() or not re.fullmatch(r"[\w .!?,:%–—-]+", text):
        return "{" + quoted + "}"
    return text


def color(name):
    if name not in ("white", "blue", "teal", "green", "yellow", "gold", "red", "purple", "grey"):
        raise ValueError(f"unknown kit color {name!r}")
    return "C." + name


def lines(items):
    return "[\n" + ",\n".join("          " + item for item in items) + "\n        ]"


def properties(obj, *names):
    return "".join(f", {name}: {literal(obj[name])}" for name in names if name in obj)


def bar_scale(rows, illustration=False):
    """Use one quantity for both the printed amount and the geometry, in a common unit."""
    values = [r["value"] for r in rows]
    if any(type(x) not in (int, float) or not 0 <= x <= 1e12 for x in values) or max(values) == 0:
        raise ValueError("use nonnegative amounts up to 1 trillion with a nonzero maximum")
    units, labels = set(), []
    for row, x in zip(rows, values):
        label = row.get("show", str(x))
        literal(label, 10)
        labels.append(label)
        match = re.fullmatch(r"([$€£¥]?)((?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]+)?) ?(%|[a-zA-Z]+)?", label)
        if not match:
            # A labelled illustration may compare equal totals without inventing numbers.
            if (illustration and len(set(values)) == 1 and not any(c.isnumeric() for c in label)
                    and all(other.get("show") == label for other in rows)):
                continue
            raise ValueError(f"give the amount in {label!r} as one number with an optional unit")
        if float(match[2].replace(",", "")) != x:
            raise ValueError(f"bar label {label!r} disagrees with value {x}")
        units.add((match[1], match[3]))
    if len(units) > 1:
        raise ValueError("give every bar in the same unit")
    return max(values), labels


@dataclass
class Expanded:
    body: str
    imports: dict
    sound: str
    questions: list
    words: int


class Scene:
    def __init__(self, scene, script, timing, folder, exam):
        self.sid = scene["id"]
        self.scene, self.folder, self.exam = scene, folder, exam
        self.clips = timing.get(self.sid) if isinstance(timing, dict) else None
        if (not isinstance(self.clips, list) or not self.clips or len(self.clips) != len(scene["lines"])
                or any(not isinstance(c, dict) or type(c.get("dur")) not in (int, float)
                       or not math.isfinite(c["dur"]) or c["dur"] <= 0 for c in self.clips)):
            raise ValueError("voice and align this scene first with scripts/build.sh --voice-only")
        self.b, self.duration = check.scene_time(script, timing, scene)
        self.imports = defaultdict(set)
        self.bindings = {}
        self.by_line = defaultdict(list)
        self.questions = []
        self.times = {"0": 0}
        self.holds = {}
        self.follow = set()
        self.until = "dur"
        self.start, self.end = 0, self.duration

    def use(self, module, *names):
        self.imports[module].update(names)

    def anchor(self, cue):
        if type(cue) is int:
            if not 0 <= cue < len(self.b):
                raise ValueError(f"line {cue} outside the scene")
            if self.b[cue] > self.duration - 1.2:
                raise ValueError(f"leave at least 1.2 seconds after b[{cue}] before the scene ends")
            name = f"b[{cue}]"
            self.times[name] = self.b[cue]
            return name
        offset, row = check.exact_cue(self.scene, self.clips, cue)
        i, token = cue[:2]
        args = f"{i}, {literal(token)}"
        if len(cue) == 3:
            args += f", {cue[2]}, {json.dumps(row, ensure_ascii=False)}"
        call = "cueAt(words, " + args + ")"
        if call not in self.bindings:
            self.use("../../../kits/cues", "cueAt")
            name = "beat" + str(len(self.bindings) + 1)
            self.bindings[call] = name
            self.by_line[i].append(name)
            self.times[name] = self.b[i] + offset
        return self.bindings[call]

    def at(self, cue, *, after=None):
        key = self.anchor(cue)
        if not self.start <= self.times[key] < self.end:
            raise ValueError(f"cue {cue!r} is outside its shot")
        if after is not None and self.times[key] <= self.times[after]:
            raise ValueError(f"cue {cue!r} must come after {after} ({self.times[after]:.2f}s)")
        if isinstance(cue, list) and after == f"b[{cue[0]}]":
            self.follow.add((after, key))
        return key

    def reserve(self, at, seconds, until=None):
        """Keep room for the reveal, a readable hold and any final scene fade."""
        end = self.end if until is None else self.times[until]
        if end - self.times[at] + 1e-8 < seconds:
            raise ValueError(f"leave at least {seconds:g} seconds after {at} for the reveal before the cut")
        pair = (at, until or self.until)
        self.holds[pair] = max(seconds, self.holds.get(pair, 0))

    def ask(self, at, question, delay=1, until=None):
        # Inspect THIS state, even if a switch back follows closely.
        end = self.end if until is None else self.times[until]
        stop = end - (0.3 if end == self.duration else 0)
        if stop - self.times[at] < 1 / 30:
            raise ValueError(f"no frame available to review {at} before the next change")
        t = min(stop - 1 / 30, self.times[at] + delay)
        self.questions.append(f"{self.sid}:{t:.3f} {question}")

    def flow(self, shot, start):
        fields(shot, "kind columns", "cut routes feed feedLabel lanes illustration")
        cols = array(shot["columns"], 2, 4)
        feed = shot.get("feed")
        if "feed" in shot and (type(feed) is not int or not 0 < feed < len(cols) - 1):
            raise ValueError("feed must identify an interior column containing a shared source and operation")
        rows, widths, names, reveals = [], [], [], []
        icons = False
        for i, col in enumerate(cols):
            nodes, width = [], 0
            for node in array(col, 2 if i == feed else 1, 2):
                fields(node, "label at", "sub icon color hot data states meterTo")
                label = literal(node["label"])
                at = self.at(node["at"])
                tone = color(node.get("color", ("blue", "teal", "green", "gold")[i]))
                props = properties(node, "icon", "sub")
                if "icon" in node:
                    if not self.exam:
                        raise ValueError("icons require the exam series' Ico. Omit icon for math.")
                    if not icons:
                        module = (self.folder.parent / "_shared.tsx").read_text()
                        icons = set(re.findall(r"^  (\w+):\s*<", module, re.M))
                    if node["icon"] not in icons:
                        raise ValueError(f"unknown series icon {node['icon']!r}")
                    self.use("../_shared", "Ico")
                if "hot" in node:
                    hot = [self.at(c, after=at) for c in array(node["hot"], 1, 12)]
                    props += ", hot: [" + ", ".join(hot) + "]"
                if "data" in node:
                    if {"sub", "states", "meterTo"} & node.keys():
                        raise ValueError("use a table without sub, states or meterTo")
                    data = array(node["data"], 2, 4)
                    count = len(array(data[0], 2, 4))
                    for record in data:
                        for cell in array(record, count, count):
                            literal(cell, 20)
                    width = max(width, 20 + sum(28 + 17 * max(map(len, col)) for col in zip(*data)))
                    props += ", data: " + json.dumps(data, ensure_ascii=False)
                captions = [node.get("sub", "")]
                if "states" in node:
                    states, last = [], at
                    for entry in array(node["states"], 1, 14):
                        cue, message = array(entry, 2, 2)
                        previous = last
                        last = self.at(cue, after=last)
                        if states or "sub" in node:
                            self.reserve(previous, 0.8, last)
                        states.append(f"{{at: {last}, text: {literal(message)}}}")
                        captions.append(message)
                    self.reserve(last, 1.1)
                    props += ", states: [" + ", ".join(states) + "]"
                if "meterTo" in node:
                    finish = self.at(node["meterTo"], after=at)
                    self.reserve(finish, 0.8)
                    props += ", meterTo: " + finish
                names.append(node["label"])
                width = max(width, 260, (132 if "icon" in node else 64) +
                            max(len(node["label"]) * 19, max(map(len, captions)) * 16))
                nodes.append(f"{{label: {label}, at: {at}, color: {tone}{props}}}")
                reveals.append(at)
            rows.append("[" + ", ".join(nodes) + "]")
            widths.append(width)
        if sum(widths) + 92 * (len(widths) - 1) > 1680:
            raise ValueError(f"shorten the flow labels or split the shot: {', '.join(names)}")
        opts = " icon={Ico}" if icons else ""
        if "illustration" in shot:
            opts += " illustration={" + literal(shot["illustration"], 40) + "}"
        if feed is not None:
            opts += f" feed={{{feed}}}"
        if "feedLabel" in shot:
            if feed is None or "data" in cols[feed][1] or "meterTo" in cols[feed][1]:
                raise ValueError("feedLabel needs a feed above a simple operation")
            cue, label = array(shot["feedLabel"], 2, 2)
            at = self.at(cue)
            for node in cols[feed]:
                if self.times[at] < self.times[self.anchor(node["at"])]:
                    raise ValueError("feedLabel cannot appear before both connected steps")
            reveals.append(at)
            opts += f" feedLabel={{{{at: {at}, text: {literal(label, 14)}}}}}"
            self.ask(at, f"Does {label} name the operation on the correct arrow?")
        if "lanes" in shot:
            if (feed is not None or len(cols) < 3 or any(len(c) != 2 for c in cols[-2:])
                    or any("meterTo" in item or "data" in item for col in cols[-2:] for item in col)):
                raise ValueError("lanes group the final two double columns without tables or meters")
            labels = [literal(s, 32) for s in array(shot["lanes"], 2, 2)]
            opts += " lanes={[" + ", ".join(labels) + "]}"
        if "routes" in shot:
            if not any(len(col) == 2 and i != feed for i, col in enumerate(cols)):
                raise ValueError("routes need two branches")
            switches, previous = [], None
            for entry in array(shot["routes"], 1, 16):
                cue, row = array(entry, 2, 2)
                if row != "both" and (type(row) is not int or row not in (0, 1)):
                    raise ValueError("use 0 for the upper route, 1 for the lower, or both")
                at = self.at(cue, after=previous)
                switches.append((at, row))
                previous = at
            routes = []
            for j, (at, row) in enumerate(switches):
                routes.append(f"{{at: {at}, row: {json.dumps(row)}}}")
                until = switches[j + 1][0] if j + 1 < len(switches) else None
                selected = {0: "the upper path", 1: "the lower path", "both": "both paths"}[row]
                self.reserve(at, 0.5 if until else 0.8, until)
                self.ask(at, f"Does the diagram select {selected}?", until=until)
            opts += " routes={[" + ", ".join(routes) + "]}"
        last = max(reveals, key=self.times.get)
        self.reserve(last, 1.5)
        self.ask(last, f"Do the connections explain the roles of {', '.join(names)}?")
        self.use("../../../kits/lesson", "Flow")
        return f"<Flow t={{t}} start={{{start}}}{opts} columns={{{lines(rows)}}} />"

    def quantities(self, shot, start):
        divide = shot["kind"] == "divide"
        fields(shot, "kind rows" + (" result at" if divide else ""), "cut illustration")
        rows, values, reveals = [], [], []
        for i, row in enumerate(array(shot["rows"], 2, 2 if divide else 4)):
            fields(row, "label value at", "color labelAt" if divide else "color labelAt count show")
            label = literal(row["label"], 18)
            value, count = row["value"], row.get("count", 1)
            if (type(value) not in (int, float) or not 0 <= value <= 1e12
                    or divide and value == 0 or type(count) is not int or not 1 <= count <= 40):
                raise ValueError("use finite nonnegative values, positive operands and 1 to 40 equal parts")
            label_at = self.at(row["labelAt"]) if "labelAt" in row else None
            at = self.at(row["at"], after=label_at)
            tone = color(row.get("color", ("blue", "teal", "gold", "purple")[i]))
            props = properties(row, "show")
            if label_at:
                props += f", labelAt: {label_at}"
            rows.append(f"{{label: {label}, value: {value}, color: {tone}, at: {at}, count: {count}{props}}}")
            values.append(value)
            reveals.append(at)
        _, labels = bar_scale(shot["rows"], "illustration" in shot)
        opts = " illustration={" + literal(shot["illustration"], 40) + "}" if "illustration" in shot else ""
        last = max(reveals, key=self.times.get)
        final_bar = last
        if divide:
            ratio = values[0] / values[1]
            if not 0.001 <= ratio <= 1e9:
                raise ValueError("rescale the units for a readable quotient between 0.001 and 1 billion")
            last = self.at(shot["at"], after=last)
            opts += " divide={{at: " + last + ", label: " + literal(shot["result"], 18) + "}}"
        self.use("../../../kits/lesson", "Quantities")
        self.ask(last, f"Do the bars show {' vs '.join(labels)} in the spoken units?", 1)
        if divide:
            self.reserve(last, 1.4)
        self.reserve(final_bar, 1.65)
        return f"<Quantities t={{t}} start={{{start}}}{opts} rows={{{lines(rows)}}} />"

    def sets(self, shot, start):
        fields(shot, "kind rows", "cut pick")
        rows, times = [], []
        for item in array(shot["rows"], 2, 2):
            fields(item, "label at part", "whole reveal percent twice")
            at = self.at(item["at"])
            part, whole = item["part"], item.get("whole")
            if type(part) is not int or not 1 <= part <= 10:
                raise ValueError("use 1 to 10 highlighted counters")
            props = ""
            if "whole" in item:
                if type(whole) is not int or not part <= whole <= 10:
                    raise ValueError("whole must include the highlighted counters, up to 10")
                props = f", whole: {whole}"
            last = at
            for key in ("reveal", "twice", "percent"):
                if key in item:
                    if whole is None or key == "twice" and whole > 5:
                        raise ValueError(f"{key} needs a whole that fits on screen after the reveal")
                    last = self.at(item[key], after=last)
                    props += f", {key}: {last}"
            rows.append(f"{{label: {literal(item['label'], 24)}, part: {part}, at: {at}{props}}}")
            times.append(last)
        end = max(times, key=self.times.get)
        opt = ""
        if "pick" in shot:
            index, cue = array(shot["pick"], 2, 2)
            if type(index) is not int or index not in (0, 1):
                raise ValueError("pick needs a zero-based group index")
            end = self.at(cue, after=end)
            opt = f" pick={{{{i: {index}, at: {end}}}}}"
        self.use("../../../kits/lesson", "Sets")
        self.reserve(end, 1.5)
        self.ask(end, "Can you count the marked objects and verify each fraction?")
        return f"<Sets t={{t}} start={{{start}}}{opt} rows={{{lines(rows)}}} />"

    def lesson(self, plan, question):
        fields(plan, "head shots", "notes traps rule sound")
        title = child(plan["head"], 63)
        self.use("../../../kit", "C")
        if self.exam:
            self.use("../_shared", "QHead")
            result = [f"<QHead t={{t}} n={{{question}}}>{title}</QHead>"]
        else:
            self.use("../../../kit", "Head")
            result = [f"<Head t={{t}}>{title}</Head>"]
        shots = array(plan["shots"], 1, 8)
        cuts = ["0"]
        for i, shot in enumerate(shots):
            if not isinstance(shot, dict) or ("cut" in shot) != (i > 0):
                raise ValueError("add cut to each shot after the first, only")
            if i:
                cuts.append(self.at(shot["cut"], after=cuts[-1]))
        for i, (shot, start) in enumerate(zip(shots, cuts)):
            end = cuts[i + 1] if i + 1 < len(shots) else None
            self.start = self.times[start]
            self.end = self.times[end] if end else self.duration
            self.until = end or "dur"
            if shot.get("kind") == "flow":
                drawing = self.flow(shot, start)
            elif shot.get("kind") in ("bars", "divide"):
                drawing = self.quantities(shot, start)
            elif shot.get("kind") == "sets":
                drawing = self.sets(shot, start)
            else:
                raise ValueError("choose flow, bars, divide or sets, or leave the scene for hand drawing")
            guards = ([f"t >= {start}"] if i else []) + ([f"t < {end}"] if end else [])
            result.append("{" + " && ".join(guards) + " && " + drawing + "}" if guards else drawing)
        self.start, self.end = 0, self.duration
        self.until = "dur"
        if "notes" in plan:
            self.use("../../../kits/lesson", "Notes")
            previous, notes = None, []
            for note in array(plan["notes"], 1, 30):
                cue, label = array(note, 2, 2)
                at = self.at(cue, after=previous)
                if previous:
                    self.reserve(previous, 0.85, at)
                previous = at
                notes.append(f"{{at: {previous}, text: {literal(label, 72)}}}")
            # Let the rule stand alone unless the author timed notes to its own line.
            last_line = cue[0] if isinstance(cue, list) else cue
            end = self.anchor(len(self.b) - 1) if "rule" in plan and last_line < len(self.b) - 1 else None
            self.reserve(previous, 1.15, end)
            until = f" until={{{end}}}" if end else ""
            result.append("<Notes t={t} beats={" + lines(notes) + "}" + until + " />")
        if "traps" in plan:
            if not self.exam:
                raise ValueError("traps require --exam and a series Cross")
            self.use("../_shared", "Cross")
            self.use("../../../kits/lesson", "Traps")
            entries = []
            for trap in array(plan["traps"], 1, 2):
                label, cue, reason, strike = array(trap, 4, 4)
                at = self.at(cue)
                reject = self.at(strike, after=at)
                self.reserve(reject, 1.2)
                entries.append(f"{{label: {literal(label, 33)}, at: {at}, reject: {reject}, why: {literal(reason, 42)}}}")
                self.ask(reject, f"Does the cross reject {label} while the reason stays readable?")
            result.append("<Traps t={t} cross={Cross} choices={" + lines(entries) + "} />")
        if "rule" in plan:
            at = self.at(len(self.b) - 1)
            self.reserve(at, 1.4)
            rule = child(plan["rule"], 68)
            if self.exam:
                self.use("../_shared", "Rule")
                if len(plan["rule"].split()) > 8:
                    raise ValueError("keep the exam rule to eight words or fewer")
                result.append(f"<Rule t={{t}} at={{{at}}}>{rule}</Rule>")
            else:
                self.use("../../../kit", "Txt", "ramp")
                result.append(f"<Txt x={{960}} y={{975}} size={{44}} color={{C.teal}} o={{ramp(t, {at})}}>{rule}</Txt>")
            self.ask(at, "Can you read the entire takeaway before the cut?")
        return result

    def recap(self, plan):
        fields(plan, "kind items", "next heading sound")
        self.use("../../../kit", "C", "Recap")
        items = []
        for item in array(plan["items"], 3, 5):
            tone, message = array(item, 2, 2)
            items.append("[" + color(tone) + ", " + literal(message, 60) + "]")
        if len(self.b) != len(items) + int("next" in plan):
            raise ValueError("give each recap item and optional next title one line of narration")
        for line in range(len(self.b)):
            self.at(line)
        opts = "".join(f" {key}={{{literal(plan[key])}}}" for key in ("next", "heading") if key in plan)
        last = self.at(len(self.b) - 1)
        self.reserve(last, 1.4)
        self.ask(last, "Are all the recap items visible, in spoken order?")
        return ["<Recap t={t} b={b} items={" + lines(items) + "}" + opts + " />"]

    def thing(self, item):
        if ("art" in item) == ("prop" in item):
            raise ValueError("each item needs one art key or one kit prop")
        clock = ""
        if "time" in item:
            time = item["time"]
            if (item.get("prop") != "Clock" or not isinstance(time, str)
                    or not re.fullmatch(r"(?:0?[1-9]|1[0-2]):[0-5][0-9]", time)):
                raise ValueError('time needs a Clock and a 12-hour reading like "9:30"')
            hour, minute = map(int, time.split(":"))
            clock = f" hours={{{hour} + {minute} / 60}}"
        if "art" in item:
            art = json.loads((self.folder / "art.json").read_text())
            name = literal(item["art"])
            entry = art.get(item["art"]) if isinstance(art, dict) else None
            if not isinstance(entry, dict) or not isinstance(entry.get("src"), str) or not entry["src"].strip():
                raise ValueError(f"missing art.json entry {name}")
            self.use("./art.json", "art")
            return f"art: art[{name}]"
        name = item["prop"]
        if name not in ("Coin", "Person", "Phone", "Clock", "Calendar"):
            raise ValueError(f"unknown prop {name!r}. Use Coin, Person, Phone, Clock, Calendar or an art key.")
        self.use("../../../kits/props", name)
        return f"draw: <{name} x={{0}} y={{0}} s={{200}}{clock} />"

    def explainer(self, plan):
        kind = plan.get("kind")
        if kind == "Ask":
            fields(plan, "kind at question", "sound")
            at = self.at(plan["at"])
            self.reserve(at, 2.0)
            props = f"at={{{at}}} question={{{literal(plan['question'], 160)}}}"
        elif kind == "BigNumber":
            fields(plan, "kind at show label", "then sound")
            at = self.at(plan["at"])
            self.reserve(at, 1.7)
            props = f"at={{{at}}} show={{{literal(plan['show'])}}} label={{{literal(plan['label'])}}}"
            if "then" in plan:
                then = plan["then"]
                fields(then, "at label", "art prop time")
                at = self.at(then["at"], after=at)
                # The panel adds up to 40 copies, staggered 45 ms apart.
                self.reserve(at, 3.3)
                props += " then={{at: " + at + ", thing: {" + self.thing(then) + "}, label: " + literal(then["label"]) + "}}"
        else:
            options = {"Process": ("steps", "active", 5), "VideoMap": ("chapters", "current", 5),
                       "Compare": ("items", "win", 4), "Timeline": ("events", "now", 5)}
            if not isinstance(kind, str) or kind not in options:
                raise ValueError("choose Process, Compare, Timeline, VideoMap, BigNumber or Ask for an explainer")
            name, emphasis, limit = options[kind]
            fields(plan, "kind " + name, "sound " + emphasis + (" loop" if kind == "Process" else ""))
            entries = array(plan[name], 2, limit)
            rows, at, bars = [], None, kind == "Compare" and any(isinstance(e, dict) and "value" in e for e in entries)
            for item in entries:
                needs = " when" if kind == "Timeline" else " value" if bars else ""
                fields(item, "at label" + needs, "art prop time show" if bars else "art prop time")
            if bars:
                maximum, labels = bar_scale(entries)
            for i, item in enumerate(entries):
                at = self.at(item["at"], after=at)
                data = self.thing(item) + properties(item, "label", "when")
                if bars:
                    data += f", value: {item['value'] / maximum}, show: {literal(labels[i])}"
                rows.append(f"{{at: {at}, {data}}}")
            props = name + "={" + lines(rows) + "}"
            if bars:
                # Keep the baseline above the lower edge. Upright bars run horizontally.
                self.use("../../../kits/explainer", "useTall")
                props += " h={useTall() ? undefined : 940}"
            elif kind == "Process" and len(rows) == 3 and "loop" not in plan:
                # A vertical stack needs room for the arrowhead and moving dots below each label.
                self.use("../../../kits/explainer", "useTall")
                props += " maxSize={useTall() ? 160 : undefined}"
            self.reserve(at, 1.95 if bars else 1.5 if kind == "Timeline" else 1.3)
            if "loop" in plan:
                at = self.at(plan["loop"], after=at)
                props += f" loop={{{at}}}"
            if emphasis in plan:
                if emphasis == "now":
                    at = self.at(plan[emphasis], after=at)
                    props += f" now={{{at}}}"
                else:
                    index, cue = array(plan[emphasis], 2, 2)
                    if type(index) is not int or not 0 <= index < len(rows):
                        raise ValueError(f"{emphasis} needs a zero-based index in {name}")
                    at = self.at(cue, after=at)
                    props += f" {emphasis}={{{{i: {index}, at: {at}}}}}"
            self.reserve(at, 1.8 if emphasis == "current" and emphasis in plan else 1.3)
        detail = f" ({' vs '.join(labels)})" if kind == "Compare" and bars else ""
        self.ask(at, f"Check {kind}{detail} in the intended shape. Are labels, images and the last reveal legible?", 1.5)
        self.use("../../../kits/parts", kind)
        return [f"<{kind} t={{t}} {props} />"]

    def expand(self, plan, kind, question):
        if not isinstance(plan, dict):
            raise ValueError("expected a drawing object")
        if kind == "explainer":
            drawing = self.explainer(plan)
        elif kind == "math" and plan.get("kind") == "recap":
            drawing = self.recap(plan)
        elif kind == "math":
            if self.exam and not question:
                raise ValueError("an exam answer must follow its question card")
            drawing = self.lesson(plan, question)
        else:
            raise ValueError("scene plans currently draw math, exam and explainer scenes")
        sound = ""
        if "sound" in plan:
            name, cue = array(plan["sound"], 2, 2)
            if name not in ("chime", "tick"):
                raise ValueError("choose tick or chime")
            visual = set(self.times)
            at = self.at(cue)
            if at not in visual:
                raise ValueError("tie the sound to a visual cue in this scene")
            call = next((call for call, key in self.bindings.items() if key == at), at)
            sound = f"(b, dur, words) => [{{at: {call}, name: '{name}', vol: 0.22}}]"
        body = ["({t, b, words, dur}) => {"]
        body.extend(f"  const {name} = {call};" for call, name in self.bindings.items())
        # A rewrite can exchange two unique words without losing either. Pin their
        # relative order while leaving the actual seconds free to follow a retake.
        for first, second in sorted(self.follow):
            self.use("../../../kits/cues", "cueOrder")
            body.append(f"  cueOrder({first}, {second});")
        for i, names in sorted(self.by_line.items()):
            if len(names) < 2:
                continue
            names = sorted(names, key=self.times.get)
            if len({self.times[name] for name in names}) < len(names):
                raise ValueError(f"two different word cues coincide in line {i}. Reuse one cue or realign.")
            self.use("../../../kits/cues", "cueOrder")
            body.append(f"  cueOrder({', '.join(names)});")
        for (at, until), seconds in self.holds.items():
            self.use("../../../kits/cues", "cueHold")
            body.append(f"  cueHold({at}, {until}, {seconds:g});")
        body += ["  return (", "    <>", *("      " + row for row in drawing), "    </>", "  );", "}"]
        return Expanded("\n".join(body), self.imports, sound, self.questions, len(self.bindings))


def compile_plan(plan, script, timing, folder, cards, exam):
    """Validate all scenes before any chapter writer runs. Omitted scenes stay visibly unfinished."""
    if not isinstance(plan, dict) or not plan:
        raise ValueError("A scene plan is a nonempty object keyed by scene id.")
    unknown = plan.keys() - {s["id"] for s in script["scenes"]}
    if unknown or plan.keys() & cards:
        raise ValueError(f"unknown scenes {sorted(unknown)}, automatic cards {sorted(plan.keys() & cards)}")
    compiled, question = {}, None
    for scene in script["scenes"]:
        sid = scene["id"]
        if sid in cards:
            question = int(re.search(r"\d+$", sid)[0])
        if sid not in plan:
            continue
        try:
            builder = Scene(scene, script, timing, folder, exam)
            compiled[sid] = builder.expand(plan[sid], script.get("type", "math"), question)
        except ValueError as e:
            raise ValueError(f"{sid}: {e}") from e
    if exam:
        needed = {"Ask"}.union(*(v.imports.get("../_shared", ()) for v in compiled.values()))
        shared = folder.parent / "_shared.tsx"
        module = shared.read_text() if shared.is_file() else ""
        exports = set(re.findall(r"^export\s+(?:const|function)\s+(\w+)", module, re.M))
        if needed - exports:
            raise ValueError(f"the exam plan needs these named exports in {shared}: {', '.join(sorted(needed - exports))}")
    return compiled
