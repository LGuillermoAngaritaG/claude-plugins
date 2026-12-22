#!/usr/bin/env python3
"""Starts a video: src/videos/<series>/<id>/ with a script.json and an index.tsx that import the right look, pass the
type check, and hold two placeholder scenes. Replace the lines and the scenes, then run the voice step. It also writes an
empty timing.json (the voice step overwrites it) and, for the types with pictures, an empty art.json (art.py fills it).

An explainer also gets facts.json, where every claim of the narration is listed with its source, and references.md,
those sources in readable form for the video's description. With --channel <name>, an explainer is made for a channel
of src/channels/<name>.json: its script gets the channel and its voice and speed, its index.tsx the channel's look.
A sketch, story, cutout or particles Short (the shorts plugin) can take --channel too: the channel and its voice, not its look;
a diagram Short (the shorts plugin) takes the channel like an explainer and lists its facts and real pages the same way;
a cutout designs its own character (character.txt) for scripts/cutout_draw.sh.

An app ad (app) shows the real screens of an app, filmed by scripts/capture.mjs (the ad-video skill, references/app-ads.md).

A news briefing (news) is an explainer with segments and one scene per story, each shown on its real page.

The free lane (free, or free-short for upright) is for a look that does not exist yet: the video draws its own, in its own
folder, and starts as a test of 10 to 30 seconds ("lane": "test"). Facts, readable text, sound and motion are still
checked. When the user likes the test, set "lane" to "free" and write the whole video. A look that became a kit,
src/kits/<name>.tsx, starts a video by its own name (docs/pipeline.md, The free lane).

Usage: python3 scripts/new.py <math | sketch | story | cutout | particles | diagram | ad | app | explainer | explainer-short | news | free | free-short | <kit>> <series/id> "<title>" [--channel <name>]
"""
import datetime
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACE = {"cutout": [0.2, 0.3, 0.8], "particles": [0.3, 0.25, 0.5], "diagram": [0.2, 0.15, 0.35], "sketch": [0.3, 0.2, 0.5], "story": [0.25, 0.15, 0.35], "ad": [0.2, 0.15, 0.35], "app": [0.15, 0.15, 0.35], "explainer": [0.35, 0.25, 0.6], "explainer-short": [0.3, 0.2, 0.5]}

HEAD = """import React from 'react';
import {{SceneProps, VideoDef}} from '../../../engine';
{imports}
import script from './script.json';
import timing from './timing.json';
"""
SCENES = {
    "math": (
        "import {C, Recap, TitleCard} from '../../../kit';",
        """
// The title card takes a moving picture of the subject on the right: draw it inside <TitleCard>.
const Title: React.FC<SceneProps> = ({t}) => <TitleCard t={t} kicker="{series}" title="{short}" sub="One line on what this video answers" />;

const Sum: React.FC<SceneProps> = ({t, b}) => <Recap t={t} b={b} items={[[C.blue, 'First point'], [C.gold, 'Second point']]} />;
""",
        "{title: Title, recap: Sum}",
        "",
    ),
    "sketch": (
        "import {lin} from '../../../kit';\nimport {Note, SKETCH} from '../../../kits/sketch';\nimport art from './art.json';",
        """
// Each scene draws one main picture of art.json with <Sketch> inside <Svg>, paired with scratch() in `sounds`.
const Hook: React.FC<SceneProps> = ({t}) => <Note x={540} y={700} size={120} p={lin(t, 0.2, 0.8)}>{short}</Note>;

const End: React.FC<SceneProps> = ({t}) => <Note x={540} y={700} size={90} p={lin(t, 0.2, 0.8)}>the point</Note>;
""",
        "{hook: Hook, end: End}",
        "  look: SKETCH,\n  art,\n",
    ),
    "cutout": (
        "import {CUTOUT, Key, Layer, Pose, Sprite, breath, camAt, swapAt} from '../../../kits/cutout';\nimport sprites from './sprites.json';",
        """
// One continuous scene: a 2.5D camera over flat layers, the cast's poses swapped on words (scripts/cutout_draw.sh and
// cutout_prep.py make sprites.json). See the shorts plugin's cutout-video skill and its example.
const S = sprites as unknown as Record<string, Sprite>;

const All: React.FC<SceneProps> = ({t}) => {
  const keys: Key[] = [[0, 540, 960, 1], [99, 540, 960, 1.05]];
  const cam = camAt(t, keys);
  const her = swapAt(t, [[0, 'hero']]);
  return (
    <Layer cam={cam} z={1000}>
      {S[her.name] && <Pose s={S[her.name]} hx={540} hy={760} hr={230} sx={her.sx} sy={her.sy * breath(t)} />}
    </Layer>
  );
};
""",
        "{all: All}",
        "  look: CUTOUT,\n  art: S,\n",
    ),
    "particles": (
        "import {Anchor, Ground, PARTICLES, Pill, World, camAt} from '../../../kits/particles';",
        """
// The particle look: 3D objects printed in dots, particles with depth, a camera that always moves (shorts plugin,
// particle-video skill: read its example's ace.tsx before you write a scene). People only as Cutout pictures.
const Hook: React.FC<SceneProps> = ({t}) => {
  const cam = camAt(t, [[0, [0.6, 0, 8.6], [0, 0, 0], 35], [99, [0, 0, 7.6], [0, 0, 0], 35]]);
  return (
    <Ground>
      <World cam={cam}>
        <Pill r={0.36} len={1.7} rot={[0.3, t * 0.5, 0.6]} />
      </World>
      <Anchor t={t} word="{upper}" icon="pill" sub="THE SECTION'S NUMBER AND NAMES" source="THE SOURCE" />
    </Ground>
  );
};

const End: React.FC<SceneProps> = ({t}) => <Hook t={t} b={[0]} dur={1} words={[]} />;
""",
        "{hook: Hook, end: End}",
        "  look: PARTICLES,\n",
    ),
    "diagram": (
        "import {Shot} from '../../../kits/news';\nimport {DIAGRAM, Edge, Group, Node, Packet, Proof, View, clock, sceneOf, whooshes} from '../../../kits/diagram';\nimport shotsJson from './shots.json';",
        """
// The diagram look (shorts plugin, diagram-video skill: read its example before you draw). One diagram for the whole
// video, parts in boxes for where they live, every event in whole-video seconds from the clock (W(scene, line, word));
// each scene draws the same diagram under its own heading, the camera from VIEW.
const {T0} = clock(script, timing as never);
const SH = shotsJson as unknown as Record<string, Shot>;

const Diagram: React.FC<{G: number}> = ({G}) => (
  <>
    <Group t={G} x={-460} y={-110} w={920} h={220} at={0} label="WHERE IT LIVES" />
    <Edge t={G} pts={[[-120, 0], [120, 0]]} at={0.4} flow={1.2} />
    <Node t={G} x={-270} y={0} at={0} icon="user" label="YOU" />
    <Node t={G} x={270} y={0} at={0.2} icon="cpu" label="{upper}" state="on" />
    <Packet t={G} pts={[[-120, 0], [120, 0]]} at={1} text="REQUEST" />
  </>
);

const VIEW: View[] = [[0, 0, 0, 1], [99, 0, 0, 0.95]];
const HOT = ['{short}'];
const Hook = sceneOf(T0, 'hook', '{upper}', 'THE SECTION LINE', Diagram, VIEW, (G) => SH.page && <Proof G={G} at={1} off={3} shot={SH.page} date="Read Mon 1, 2026" />);
const End = sceneOf(T0, 'end', '{upper}', 'THE SECTION LINE', Diagram, VIEW);
const moves = whooshes(T0, VIEW);
""",
        "{hook: Hook, end: End}",
        "  look: DIAGRAM(HOT),\n  sounds: {hook: () => moves('hook'), end: () => moves('end')},\n",
    ),
    "story": (
        "import {STORY, StoryTitle} from '../../../kits/story';\nimport art from './art.json';",
        """
// Every scene fills the screen with a <Shot> of art.json that moves the whole time: p={lin(t, 0, dur)}.
const Title: React.FC<SceneProps> = ({t}) => <StoryTitle t={t} kind="A fictional story" title={['{upper}']} />;

const End: React.FC<SceneProps> = () => null;
""",
        "{title: Title, end: End}",
        "  look: STORY,\n  art,\n  bed: {name: 'drone', vol: 0.4},\n",
    ),
    "ad": (
        "import {AD, EndCard, Headline} from '../../../kits/ad';\nimport art from './art.json';",
        """
// Footage first: <Clip src="art/{video}/clips/<name>.mp4" /> (scripts/clips.py) or a <Shot> of art.json.
const Hook: React.FC<SceneProps> = ({t}) => <Headline t={t} at={0.1}>{short}</Headline>;

const End: React.FC<SceneProps> = ({t}) => <EndCard t={t} name="Product" line="One line on what it does" cta="Try it free" url="example.com" />;
""",
        "{hook: Hook, end: End}",
        "  look: AD,\n  art,\n",
    ),
    "app": (
        "import {Brand, End as EndCard, Title, app, appLook} from '../../../kits/app';",
        """
// The colours of the app's own page. Move BRAND, the screens and the end card to ../_shared.tsx when the series has a
// second ad. Screens: write ../capture.mjs, run scripts/capture.mjs, then show them with <Screen views marks taps>.
const BRAND: Brand = {{ground: '#f6f5f1', ink: '#141512', hot: '#2563eb', lights: ['rgba(37,99,235,.16)']}};
const logo = 'art/{series_id}/logo.png';

const Hook: React.FC<SceneProps> = ({t}) => <Title t={t} em="its second half.">{short}</Title>;

const End: React.FC<SceneProps> = ({t}) => <EndCard t={t} logo={logo} name="App" line="One line on what it does" cta="Try it free" url="example.com" />;
""".replace("{{", "{").replace("}}", "}"),
        "{hook: Hook, end: End}",
        "  look: appLook(BRAND),\n  art: {logo: {src: logo}},\n",
    ),
    "explainer": (
        "import {EXPLAIN, Label, ease} from '../../../kits/explainer';\nimport art from './art.json';",
        """
// Each moment takes the medium that explains it best: a 3D <Stage>, a <Picture> of art.json, a <Clip> (an AI clip),
// or 2D (<Svg2D>, <Label>, <Counter>, <Bar>). See the explainer-video skill.
const Hook: React.FC<SceneProps> = ({t}) => <Label x={960} y={480} size={96} o={ease(t, 0.2, 0.6)}>{short}</Label>;

const End: React.FC<SceneProps> = ({t}) => <Label x={960} y={480} size={72} o={ease(t, 0.2, 0.6)}>the point</Label>;
""",
        "{hook: Hook, end: End}",
        "  look: EXPLAIN,\n  art,\n",
    ),
    "explainer-short": (
        "import {EXPLAIN_V, Label, ease} from '../../../kits/explainer';\nimport art from './art.json';",
        """
// Upright, for Shorts: text between y = 220 and 1340, the captions own 1380 to 1500. See the explainer-video skill.
const Hook: React.FC<SceneProps> = ({t}) => <Label x={540} y={600} size={88} o={ease(t, 0.2, 0.6)}>{short}</Label>;

const End: React.FC<SceneProps> = ({t}) => <Label x={540} y={600} size={72} o={ease(t, 0.2, 0.6)}>the point</Label>;
""",
        "{hook: Hook, end: End}",
        "  look: EXPLAIN_V,\n  art,\n",
    ),
    "news": (
        "import {said} from '../../../engine';\nimport {EXPLAIN, Label, ease} from '../../../kits/explainer';\nimport {Page, Segment, Shot} from '../../../kits/news';\nimport art from './art.json';\nimport shots from './shots.json';",
        """
// A briefing: segment names, then one scene per story, each its real page (scripts/shots.mjs) with the marker on the
// scene's "cue" word. A story scene is one line here: copy it for each story. Only the hype check and numbers need
// scene code of their own. See the news-video skill.
type Story = {id: string; lines: string[]; shot?: string; cue?: string; date?: string};
const Page1: React.FC<SceneProps & {id: string}> = ({id, t, b, dur, words}) => {
  const s = script.scenes.find((x) => x.id === id) as Story;
  const cue = (s.cue ?? '').toLowerCase();
  const i = Math.max(0, s.lines.findIndex((l) => l.toLowerCase().split(/[^a-z0-9']+/).some((w) => cue && w.startsWith(cue))));
  return <Page shot={(shots as Record<string, Shot>)[s.shot ?? '']} t={t} p={t / dur} date={s.date ?? ''} mark={cue ? said(words, i, cue) : undefined} o={ease(t, 0, 0.5)} />;
};

const Hook: React.FC<SceneProps> = ({t}) => <Label x={960} y={480} size={96} o={ease(t, 0.2, 0.6)}>{short}</Label>;

const Shipped: React.FC<SceneProps> = ({t}) => <Segment t={t}>What actually shipped</Segment>;

const Story1: React.FC<SceneProps> = (p) => <Page1 id="story1" {...p} />;

const Hype: React.FC<SceneProps> = ({t}) => <Segment t={t}>Hype check</Segment>;

const Story2: React.FC<SceneProps> = (p) => <Page1 id="story2" {...p} />;

const End: React.FC<SceneProps> = ({t}) => <Label x={960} y={480} size={72} o={ease(t, 0.2, 0.6)}>the point</Label>;
""",
        "{hook: Hook, shipped: Shipped, story1: Story1, hype: Hype, story2: Story2, end: End}",
        "  look: EXPLAIN,\n  art,\n",
    ),
}

FREE = """
// The free lane: this video draws its own look. Nothing here has to stay, except a `look` with a `safe` area and a
// `minText` that can be read, captions in a Short, and something that moves all the time.
%s
const Hook: React.FC<SceneProps> = ({t}) => (
  <div data-box="" style={{position: 'absolute', left: %d, top: %d + 60 * Math.sin(2 * t), transform: 'translate(-50%%, -50%%)', font: '900 80px Montserrat, sans-serif', whiteSpace: 'nowrap', color: '#1b1b1b'}}>{short}</div>
);

const End: React.FC<SceneProps> = (p) => <Hook {...p} />;
"""
SCENES["free"] = (
    "import {Look} from '../../../engine';\nimport {font} from '../../../kits/shared';",
    FREE % ("font('Montserrat', 'Montserrat.ttf', '100 900');\nconst LOOK: Look = {w: 1920, h: 1080, bg: '#f3efe6', safe: [90, 50, 1830, 1050], minText: 28, fonts: ['900 60px Montserrat'], cut: true};", 960, 540),
    "{hook: Hook, end: End}",
    "  look: LOOK,\n",
)
SCENES["free-short"] = (
    "import {Look} from '../../../engine';\nimport {captions, font} from '../../../kits/shared';",
    FREE % ("font('Montserrat', 'Montserrat.ttf', '100 900');\nconst Words = captions({y: 1440, size: 72, family: 'Montserrat, sans-serif', weight: 900, color: '#1b1b1b', hot: () => '#c0392b', shadow: 'none'});\n"
            "const LOOK: Look = {w: 1080, h: 1920, bg: '#f3efe6', safe: [70, 220, 1010, 1520], minText: 44, fonts: ['900 60px Montserrat'], cut: true, overlay: Words};", 540, 800),
    "{hook: Hook, end: End}",
    "  look: LOOK,\n",
)


BUILT_IN = set(SCENES)


def grown(kind: str) -> bool:
    """A look that grew out of the free lane into a kit: src/kits/<kind>.tsx with a Look named like the file."""
    f = ROOT / "src/kits" / f"{kind}.tsx"
    name = kind.upper().replace("-", "_")
    if not re.fullmatch(r"[a-z][a-z0-9-]*", kind) or not f.exists() or not re.search(rf"export const {name}\b", f.read_text()):
        return False
    SCENES[kind] = (f"import {{{name}}} from '../../../kits/{kind}';", """
// See src/kits/%s.tsx and the videos that use it.
const Hook: React.FC<SceneProps> = () => null;

const End: React.FC<SceneProps> = () => null;
""" % kind, "{hook: Hook, end: End}", f"  look: {name},\n")
    return True


def camel(vid_id: str) -> str:
    words = re.sub(r"^\d+[a-z]?-", "", vid_id).split("-")
    name = words[0] + "".join(w.title() for w in words[1:])
    reserved = ("arguments as await break case catch class const continue debugger default delete do else enum eval "
                "export extends false finally for function if implements import in instanceof interface let new null "
                "package private protected public return static super switch this throw true try typeof var void while "
                "with yield script timing art channel app sceneOf ease lin camAt sprites shots swapAt breath").split()
    if name in reserved or not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_]*", name):
        return "part" + vid_id.replace("-", "")
    return name


def main() -> None:
    channel = None
    if "--channel" in sys.argv[:-1]:
        k = sys.argv.index("--channel")
        channel = sys.argv[k + 1]
        del sys.argv[k : k + 2]
    if len(sys.argv) != 4 or not (sys.argv[1] in SCENES or grown(sys.argv[1])) or sys.argv[2].count("/") != 1:
        sys.exit(__doc__)
    kind, video, title = sys.argv[1:]
    series, vid_id = video.split("/")
    if not re.fullmatch(r"[\w-]+", series) or not re.fullmatch(r"\d\d[a-z]?-[a-z0-9-]+", vid_id):
        sys.exit(f'the id "{vid_id}" must start with two digits and use lower case and dashes, like 01-heartbeat')
    d = ROOT / "src/videos" / video
    if (d / "script.json").exists() or (d / "index.tsx").exists():
        sys.exit(f"{d.relative_to(ROOT)} already has a video")  # a folder with only the review.json of guided-video is fine
    first, last = ("title", "recap") if kind == "math" else ("title", "end") if kind == "story" else ("all", None) if kind == "cutout" else ("hook", "end")
    script = {"title": title}
    free = kind in ("free", "free-short")
    kit = kind if kind not in BUILT_IN else None  # a look that grew out of the free lane
    if free or kit:
        tall = kind == "free-short" or kit and re.search(r"\bh:\s*1920", (ROOT / "src/kits" / f"{kit}.tsx").read_text())
        script |= {"type": kit or "free"} | ({"shape": "upright"} if tall else {}) | ({"lane": "test"} if free else {}) | {"pace": [0.3, 0.2, 0.5]}
    elif kind == "news":
        script |= {"type": "explainer", "format": "news", "pace": PACE["explainer"], "images": {}, "shots": {}}
    elif kind == "diagram":
        script |= {"type": "diagram", "pace": PACE[kind], "shots": {}}
    elif kind.startswith("explainer"):
        script |= {"type": "explainer"} | ({"shape": "upright"} if kind == "explainer-short" else {}) | {"pace": PACE[kind], "images": {}}
    elif kind != "math":
        script |= {"type": kind, "pace": PACE[kind]} | ({} if kind in ("cutout", "particles", "app") else {"images": {}})  # their pictures are in sprites.json
    if kind == "story":
        script["case"] = "fiction"
    script["scenes"] = [{"id": first, "lines": ["The first line: the hook."]}, {"id": last, "lines": ["The last line."]}] if last else [{"id": first, "lines": ["The first line: the hook.", "The last line."]}]
    if kind == "news":
        story = lambda n: {"id": f"story{n}", "shot": f"story{n}", "cue": "word", "date": "Mon 1, 2026", "lines": ["What happened, said with a word to mark on the page."]}
        script["scenes"][1:1] = [{"id": "shipped", "lines": ["First, what actually shipped."]}, story(1), {"id": "hype", "lines": ["Now, the hype check."]}, story(2)]
    imports, scenes, table, extra = SCENES[kind]
    if channel:
        if kind in ("math", "ad", "app"):
            sys.exit("--channel is not for math, ad and app videos")
        profile = ROOT / "src/channels" / f"{channel}.json"
        if not profile.exists():
            sys.exit(f"no channel profile {profile.relative_to(ROOT)} (explainer-video skill, references/channels.md)")
        p = json.loads(profile.read_text())
        script = {"title": title, "channel": channel} | {k: v for k, v in script.items() if k != "title"}
        script |= {k: p[k] for k in ("voice", "speed") if k in p} | {"made": datetime.date.today().isoformat()}  # variety.py
        script["scenes"] = script.pop("scenes")
        if kind not in ("sketch", "story", "cutout", "particles"):  # those keep their own look; the channel gives them its voice
            imports += f"\nimport channel from '../../../channels/{channel}.json';"
            extra += "  channel,\n"
    short = title if len(title) <= 18 else title[:18].rsplit(" ", 1)[0]
    fill = {"series": series.replace("-", " ").capitalize(), "short": short, "upper": short.upper(),
            "video": video, "series_id": series}
    # A product title can contain quotes, braces and angle brackets. Use a JS
    # string literal both in code and inside a JSX expression.
    def insert(m):
        key = m[2]
        if key in ("video", "series_id"):
            return fill[key]
        value = json.dumps(fill[key], ensure_ascii=False)
        return value if m[1] == "'" else "{" + value + "}"
    scenes = re.sub(r"""(['"]?)\{(short|upper|series|video|series_id)\}\1""", insert, scenes)
    tsx = HEAD.format(imports=imports) + scenes + f"\nexport const {camel(vid_id)}: VideoDef = {{\n  id: '{vid_id}',\n{extra}  script,\n  timing,\n  scenes: {table},\n}};\n"
    if kind == "app":  # the wrapper puts every scene on the app's ground, with its captions
        tsx = tsx.replace(": VideoDef = {\n", ": VideoDef = app(BRAND, {\n").removesuffix("};\n") + "});\n"
    d.mkdir(parents=True, exist_ok=True)
    (d / "script.json").write_text(json.dumps(script, indent=1, ensure_ascii=False) + "\n")
    (d / "timing.json").write_text("{}\n")
    if kind in ("cutout", "particles"):
        (d / "sprites.json").write_text("{}\n")
    elif kind not in ("math", "diagram", "app") and not free and not kit:
        (d / "art.json").write_text("{}\n")
    if kind in ("news", "diagram"):
        (d / "shots.json").write_text("{}\n")
    sourced = kind.startswith("explainer") or kind in ("news", "diagram") or free
    if sourced:
        (d / "facts.json").write_text('{\n "claims": []\n}\n')
    if sourced or channel:  # a channel's sketch or story Short lists its sources in its description too
        (d / "references.md").write_text(f"# {title}: references\n\nEvery source behind the facts, by chapter, for the description. Open access unless marked.\n\n## To go deeper\n\n## <Chapter>\n<!-- scenes: <scene ids> -->\n")
    (d / "index.tsx").write_text(tsx)
    # chapters.py can replace this exact starter once. Never overwrite authored scene code.
    starter = ROOT / "out/build/starters" / f"{video}.sha256"
    starter.parent.mkdir(parents=True, exist_ok=True)
    starter.write_text(hashlib.sha256(tsx.encode()).hexdigest())
    print(f"{d.relative_to(ROOT)}: script.json, index.tsx, timing.json" + ("" if kind in ("math", "app") or free or kit else ", sprites.json" if kind in ("cutout", "particles") else ", shots.json" if kind == "diagram" else ", art.json") + (", facts.json" if sourced else "") + (", references.md" if sourced or channel else ""))


if __name__ == "__main__":
    main()
