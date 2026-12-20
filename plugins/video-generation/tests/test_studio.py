# End-to-end check of server.py and studio.py against a fake ComfyUI, all on localhost.
# Run: python tests/test_studio.py

import json
import socket
import sys
import tempfile
import threading
import time
import types
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

REF = Path(__file__).parent.parent / "skills/ai-clips/references"
sys.path.insert(0, str(REF))
import studio  # noqa: E402

calls = []


class FakeComfy(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _reply(self, obj, ctype="application/json"):
        body = obj if isinstance(obj, bytes) else json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.startswith("/history/bad"):
            return self._reply({"bad": {"status": {"completed": False, "status_str": "error", "messages": [["execution_error", {"node_type": "KSampler", "exception_message": "out of memory"}]]}, "outputs": {}}})
        if self.path.startswith("/history/"):
            pid = self.path.split("/")[-1]
            return self._reply({pid: {"status": {"completed": True, "status_str": "success"}, "outputs": {"75": {"images": [{"filename": "clip.mp4", "subfolder": "video", "type": "output"}]}}}})
        if self.path.startswith("/view"):
            return self._reply(b"VIDEO", "video/mp4")
        self._reply({"queue_running": [], "queue_pending": []})

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        calls.append(self.path)
        if self.path == "/prompt":
            wf = json.loads(body)["prompt"]
            calls.append(wf)
            return self._reply({"prompt_id": "bad" if "FAIL" in json.dumps(wf) else "ok1"})
        if self.path == "/upload/image":
            assert b"PNGDATA" in body
            return self._reply({"name": "first.png", "subfolder": "", "type": "input"})
        self._reply({})


def start(handler):
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{httpd.server_address[1]}"


def demo():
    killed = []
    colab = types.ModuleType("google.colab")
    colab.runtime = types.SimpleNamespace(unassign=lambda: killed.append(1))
    sys.modules["google"] = types.ModuleType("google")
    sys.modules["google.colab"] = colab

    srv = {}
    exec(compile((REF / "server.py").read_text(), "server.py", "exec"), srv)
    srv["COMFY_URL"] = start(FakeComfy)
    srv["STATE"]["phase"] = "ready"
    url = start(srv["Handler"])

    try:
        urllib.request.urlopen(url + "/status")
        raise AssertionError("no key must be refused")
    except urllib.error.HTTPError as e:
        assert e.code == 401

    s = studio.Server(url, srv["KEY"])
    assert s.json("/status")["phase"] == "ready"

    tmp = Path(tempfile.mkdtemp())
    pic = tmp / "first.png"
    pic.write_bytes(b"PNGDATA")
    job = {"model": "ltx", "shots": [
        {"name": "Text Shot", "prompt": "a cat", "seed": 1, "aspect": "9:16"},
        {"name": "bad", "prompt": "FAIL", "seed": 2},
        {"name": "picture", "prompt": "a dog", "seed": 3, "image": str(pic)},
    ]}
    result = studio.run(s, job, tmp / "out")
    assert [d["shot"] for d in result["done"]] == ["text_shot", "picture"], result
    assert [f["shot"] for f in result["failed"]] == ["bad"] and "out of memory" in result["failed"][0]["error"], result
    assert (tmp / "out/01_text_shot_seed1.mp4").read_bytes() == b"VIDEO"
    assert json.loads((tmp / "out/result.json").read_text())["failed"]

    sent = [c for c in calls if isinstance(c, dict)]
    assert sent[0]["409"]["inputs"]["aspect_ratio"] == "9:16 (Portrait Widescreen)" and "img" not in sent[0]
    assert sent[2]["img"]["inputs"]["image"] == "first.png" and sent[2]["405:377"]["inputs"]["video_latent"] == ["405:357", 0]

    # The same job again into the same folder renders only the shot that failed.
    queued = calls.count("/prompt")
    again = studio.run(s, job, tmp / "out")
    assert calls.count("/prompt") == queued + 1 and [d["shot"] for d in again["done"]] == ["text_shot", "picture"], again

    # A dead server stops the run instead of failing every shot in turn.
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    dead = studio.Server(f"http://127.0.0.1:{sock.getsockname()[1]}", "k", grace_s=0)
    sock.close()
    try:
        studio.run(dead, job, tmp / "out2")
        raise AssertionError("a dead server must stop the run")
    except studio.ServerGone:
        pass
    assert json.loads((tmp / "out2/result.json").read_text())["done"] == []

    assert studio.build_workflow("sfx", {"prompt": "door slam", "seed": 1, "seconds": 3})["6"]["inputs"]["text"] == "door slam"
    music = studio.build_workflow("music", {"prompt": "lofi", "seed": 1, "seconds": 20})
    assert music["94"]["inputs"]["tags"] == "lofi" and music["98"]["inputs"]["seconds"] == 20.0
    assert studio.build_workflow("tts", {"prompt": "hi [laugh]", "seed": 1})["4"]["class_type"] == "FL_ChatterboxTurboTTS"
    es = studio.build_workflow("tts", {"prompt": "hola", "seed": 1, "language": "es"}, "me.wav")
    assert es["4"]["inputs"]["language"] == "Spanish (es)" and es["4"]["inputs"]["audio_prompt"] == ["voice", 0]

    s.json("/unload", {})
    assert "/free" in calls
    assert studio.kill(s, wait_s=0) is False
    end = time.time() + 5  # the server answers first and lets the GPU go in a thread
    while not killed and time.time() < end:
        time.sleep(0.01)
    assert killed == [1]
    print("ok")


if __name__ == "__main__":
    demo()
