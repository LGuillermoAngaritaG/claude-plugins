#!/usr/bin/env python3
"""join.py joins the parts of a series into longer videos (mp4 back to back, one subtitle file, chapters named after
the parts, sources once, a thumbnail from the first part's title scene) and checks YouTube's limits; upload.py --joined
sends them, and --public only with the uploader's --allow-publication.
Run: <workspace>/.venv/bin/python tests/test_join.py (needs ffmpeg and Pillow)."""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

WS = Path(__file__).resolve().parent.parent / "workspace"
sys.dont_write_bytecode = True
SCENES = [("title", 8.9), ("q1", 3.9), ("a1", 8.9), ("recap", 8.9)]  # each scene lasts its clip + 1.1 s: 10, 5, 10, 10


def part(tmp: Path, n: int, title: str) -> None:
    """One finished 35 s part: its source files, and its mp4 and srt as build.sh leaves them."""
    d = tmp / f"src/videos/exam/{n:02d}-{title.lower()}"
    d.mkdir(parents=True)
    (d / "script.json").write_text(json.dumps({"title": title.lower(), "scenes": [{"id": i, "lines": ["One line."]} for i, _ in SCENES]}))
    (d / "timing.json").write_text(json.dumps({i: [{"file": "x.wav", "dur": dur}] for i, dur in SCENES}))
    (d / "references.md").write_text(f"# References\n\n## Question {n}: Case {n}\n<!-- scenes: q1 a1 -->\n\n## Recap\n<!-- scenes: recap -->\n\n"
                                     f"## Sources\n- The study guide\n- Docs page {n}. https://example.com/{n}\n")
    parts = tmp / "videos/exam/parts"
    parts.mkdir(parents=True, exist_ok=True)
    # a dark frame with the title card's picture on the right, and a thin run of text that reaches past x 1100
    picture = "drawbox=x=1300:y=300:w=400:h=400:color=white:t=fill,drawbox=x=1110:y=500:w=50:h=30:color=white:t=fill"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c=0x101418:s=1920x1080:r=5:d=35,{picture}",
                    "-f", "lavfi", "-i", "sine=f=440:d=35", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-shortest", str(parts / f"{d.name}.mp4")], check=True)
    (parts / f"{d.name}.srt").write_text("1\n00:00:00,500 --> 00:00:02,000\nOne line.\n\n2\n00:00:30,000 --> 00:00:34,000\nLast line.\n")


def demo(tmp: Path) -> None:
    (tmp / "scripts").mkdir()
    for f in ("join.py", "publish.py", "check.py", "thumbnail.py", "upload.py"):
        shutil.copy(WS / "scripts" / f, tmp / "scripts" / f)
    (tmp / "public/fonts").mkdir(parents=True)
    shutil.copy(WS / "public/fonts/Montserrat.ttf", tmp / "public/fonts/Montserrat.ttf")
    (tmp / "src/channels").mkdir(parents=True)
    (tmp / "src/channels/demo.json").write_text(json.dumps({"name": "Demo", "about": "Demo: things explained.", "tags": ["demo"],
                                                            "youtube_category": "28", "thumbnail": {"ink": "#ffffff", "hot": "#ffd84d", "edge": "#000000"}}))
    for n, title in enumerate(["Alpha", "Beta", "Gamma", "Delta"], 1):
        part(tmp, n, title)
    (tmp / "src/videos/exam/join.json").write_text(json.dumps({
        "channel": "demo", "title": "Demo Exam Prep", "about": "a study series for the demo exam",
        "intro_end": "Pause and answer each question first.", "note": "Not affiliated.", "tags": ["exam prep"],
        "min_minutes": 1, "words": [["FIRST", "TWO"], ["LAST", "TWO"]], "playlist": "PLdemo"}))


def length(f: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)], capture_output=True, text=True)
    return float(r.stdout)


def test_join() -> None:
    from PIL import Image
    tmp = Path(tempfile.mkdtemp())
    try:
        demo(tmp)
        run = lambda *a: subprocess.run([sys.executable, str(tmp / "scripts/join.py"), "exam", *a], capture_output=True, text=True)
        r = run()
        assert r.returncode == 0 and "2 video(s), 0 problem(s)" in r.stdout, r.stdout + r.stderr
        out = tmp / "videos/exam/long"
        assert abs(length(out / "01-parts-01-02.mp4") - 70) < 0.5, length(out / "01-parts-01-02.mp4")  # four 35 s parts in runs of 1 minute or more
        srt = (out / "02-parts-03-04.srt").read_text()
        assert srt.count(" --> ") == 4 and "\n00:00:35,500 --> 00:00:37,000\n" in srt and srt.startswith("1\n"), srt  # part 4 moved by part 3
        meta = json.loads((out / "upload/01-parts-01-02.json").read_text())
        assert meta["title"] == "Demo Exam Prep 1/2: Alpha and Beta" and meta["privacy"] == "private" and meta["category_id"] == "28", meta
        text = meta["description"]
        assert text.startswith("Video 1 of 2 of a study series for the demo exam. It holds parts 1 and 2 of 4: alpha (question 1) and beta (question 2)."), text
        assert "0:00 Part 1: Alpha\n0:10 Question 1: Case 1\n0:25 Part 1 recap\n0:35 Part 2: Beta\n0:45 Question 2: Case 2\n1:00 Part 2 recap" in text, text
        assert text.count("- The study guide") == 1 and "https://example.com/2" in text, text  # each source once
        assert "All 2 videos: https://www.youtube.com/playlist?list=PLdemo" in text and text.endswith("Demo: things explained."), text
        assert meta["tags"][:2] == ["demo", "exam prep"] and meta["thumbnail"].endswith("01-parts-01-02.jpg"), meta
        assert Image.open(out / "01-parts-01-02.jpg").size == (1280, 720)
        # A chapter under 10 seconds is refused: the last part's answer is cut, so its question lasts 5 + 4 s. (Its
        # recap still runs to the end of the file, whatever its timing says.)
        d = tmp / "src/videos/exam/04-delta"
        (d / "timing.json").write_text(json.dumps({i: [{"file": "x.wav", "dur": 2.9 if i == "a1" else dur}] for i, dur in SCENES}))
        r = run("--no-video")
        assert r.returncode == 1 and '02-parts-03-04: the chapter "Question 4: Case 4" lasts 9 s' in r.stdout, r.stdout + r.stderr
    finally:
        shutil.rmtree(tmp)


def test_upload_joined() -> None:
    tmp = Path(tempfile.mkdtemp())
    try:
        demo(tmp)
        out = tmp / "videos/exam/long/upload"
        out.mkdir(parents=True)
        for name in ("01-parts-01-02", "02-parts-03-04"):
            (out.parent / f"{name}.mp4").write_bytes(b"x")
            (out / f"{name}.json").write_text(json.dumps({"title": name, "description": "d", "privacy": "private", "video_type": "long"}))
        fake = tmp / "uploader"
        fake.write_text(f"""#!{sys.executable}
import json, sys
a = sys.argv[1:]
meta = json.load(open(a[a.index("--metadata") + 1]))
open("{tmp}/calls", "a").write(" ".join([a[a.index("--channel") + 1], meta["title"], meta["privacy"]] + a[a.index("--metadata") + 2:]) + "\\n")
if a[-1] == "--dry-run":
    print(json.dumps({{"result": "dry_run", "channel_name": "Demo", "privacy": meta["privacy"]}}))
else:
    print(json.dumps({{"result": "uploaded", "video_id": "ID" + meta["title"][:2], "actual_privacy": meta["privacy"]}}))
""")
        fake.chmod(0o755)
        run = lambda *a: subprocess.run([sys.executable, str(tmp / "scripts/upload.py"), "exam", "--joined", *a], capture_output=True, text=True, env={"YOUTUBE_UPLOADER": str(fake)})
        r = run()
        assert r.returncode == 0 and r.stdout.count("dry run ok") == 2, r.stdout + r.stderr
        r = run("--public", "--execute")
        assert r.returncode == 0, r.stdout + r.stderr
        calls = (tmp / "calls").read_text().splitlines()
        assert calls == ["demo 01-parts-01-02 private --dry-run", "demo 02-parts-03-04 private --dry-run",
                         "demo 01-parts-01-02 public --allow-publication --execute", "demo 02-parts-03-04 public --allow-publication --execute"], calls
        ids = json.loads((out / "ids.json").read_text())
        assert ids["02-parts-03-04"]["video_id"] == "ID02" and ids["02-parts-03-04"]["actual_privacy"] == "public", ids
        r = run("--public", "--execute")  # again: both are up, nothing is sent
        assert r.stdout.count("up already") == 2 and len((tmp / "calls").read_text().splitlines()) == 4, r.stdout
    finally:
        shutil.rmtree(tmp)


if __name__ == "__main__":
    test_join()
    test_upload_joined()
    print("test_join: ok")
