#!/usr/bin/env python3
"""Puts the screens scripts/capture.mjs took side by side in one picture, to look at them before writing scenes.

Usage: python3 scripts/screens.py <series> [<top> <height>] [<name> ...]   (CSS px; default: 0 1500, every screen)
       -> out/screens/<series>.png
"""
import json
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
series, *rest = sys.argv[1:] or sys.exit(__doc__)
top, height = (int(rest.pop(0)), int(rest.pop(0))) if rest and rest[0].isdigit() else (0, 1500)
screens = json.loads((ROOT / "src/videos" / series / "screens.json").read_text())
names = rest or list(screens)
sheet = Image.new("RGB", (sum(screens[n]["w"] + 10 for n in names), height), "#888")
x = 0
for n in names:
    s = screens[n]
    k = Image.open(ROOT / "public" / s["src"]).convert("RGB")
    z = k.width / s["w"]
    part = k.crop((0, int(top * z), k.width, int(min(s["h"], top + height) * z)))
    sheet.paste(part.resize((s["w"], round(part.height / z))), (x, 0))
    x += s["w"] + 10
out = ROOT / "out/screens" / f"{series}.png"
out.parent.mkdir(parents=True, exist_ok=True)
sheet.save(out)
print(out.relative_to(ROOT), *names)
