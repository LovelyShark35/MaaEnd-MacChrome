#!/usr/bin/env python3
"""Exercise MaaFramework's plugin entry point against a loopback-only Chrome page."""
import argparse
import ctypes as c
import json
import os
import queue
import shutil
import subprocess
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
CHROME = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
FRAMEWORK = Path("/Applications/MaaEnd.app/Contents/MacOS/maafw/libMaaFramework.dylib")
PAGE = b"""<!doctype html><meta charset=utf-8>
<style>html,body{margin:0;background:#196e39 url('/fixture') 0 0 / 100% 100% no-repeat;
width:100%;height:100%;}</style><body><script>
for(const event of ['mousedown','mouseup','keydown','keyup'])
  addEventListener(event, e => fetch('/event', {method:'POST',body:JSON.stringify({
    event, x:e.clientX, y:e.clientY, key:e.key, code:e.code
  })}));
</script>
"""
P = c.c_void_p
S = c.c_char_p
B = c.c_uint8
I = c.c_int32
N = c.c_int64
Z = c.c_uint64


def exercise(args, events, url, profile):
    lib = c.CDLL(str(args.framework), mode=c.RTLD_GLOBAL)

    def bind(name, result, *types):
        function = getattr(lib, "Maa" + name)
        function.restype = result
        function.argtypes = types
        return function

    import sys
    sys.path.insert(0, str(ROOT))
    from install import LIBRARY
    settings = json.dumps({"profile": str(profile), "node": args.node, "testUrl": url}).encode()
    plugin = profile.parents[1] / "适配版/MaaEnd Chrome.app/Contents/MacOS/chrome-controller" / LIBRARY
    assert profile.is_absolute()
    controller = bind("CustomControllerCreateFromLibrary", P, S, S)(os.fsencode(plugin), settings)
    assert controller, "MaaFramework did not load plugin"

    def post(action, *values):
        operation = bind("ControllerPost" + action, N, P, *([I] * len(values)))(controller, *values)
        status = bind("ControllerWait", I, P, N)(controller, operation)
        assert status == 3000, (action, operation, status)

    image = bind("ImageBufferCreate", P)()
    try:
        post("Connection")
        if args.width < 1280 or round(args.height * 1280 / args.width) < 750:
            # A narrow dedicated window must be restored before mapping input.
            args.width, args.height = 1280, 768
        post("Screencap")
        assert bind("ControllerCachedImage", B, P, P)(controller, image)
        width = bind("ImageBufferWidth", I, P)(image)
        height = bind("ImageBufferHeight", I, P)(image)
        assert (width, height) == (1280, 720), (width, height)
        if args.output:
            data = bind("ImageBufferGetEncoded", P, P)(image)
            size = bind("ImageBufferGetEncodedSize", Z, P)(image)
            args.output.write_bytes(c.string_at(data, size))
        post("Click", 319, 360)
        post("ClickKey", 27)
        post("TouchDown", 0, 200, 140, 0)
        post("TouchMove", 0, 260, 160, 0)
        post("TouchUp", 0)
        result = {}
        for _ in range(6):
            event = events.get(timeout=5)
            result.setdefault(event["event"], []).append(event)
        first_click, drag = sorted(result["mousedown"], key=lambda e: -e["x"])
        assert (first_click["x"], first_click["y"]) == (319 * args.width // 1280, args.height // 2), first_click
        assert drag["x"] == 200 * args.width // 1280, drag
        assert any(event["x"] == 260 * args.width // 1280 for event in result["mouseup"]), result
        assert result["keydown"][0]["key"] == result["keyup"][0]["key"] == "Escape", result
        post("KeyDown", 87)
        try:
            post("RelativeMove", 12, -5)
            post("RelativeMove", -12, 5)
        finally:
            post("KeyUp", 87)
        movement = [events.get(timeout=5) for _ in range(2)]
        assert {e["event"] for e in movement} == {"keydown", "keyup"}, movement
        assert all(e["code"] == "KeyW" for e in movement), movement
        print("PASS held W and relative move commands")
        print(f"PASS MaaFramework plugin, {width}x{height} frame, click, drag, Escape")
    finally:
        bind("ImageBufferDestroy", None, P)(image)
        bind("ControllerDestroy", None, P)(controller)


def run(args):
    events = queue.Queue()
    fixture = args.fixture.read_bytes() if args.fixture else b""

    page = PAGE
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            data = fixture if self.path == "/fixture" else page
            mime = "image/jpeg" if self.path == "/fixture" else "text/html"
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self):
            events.put(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(204)
            self.end_headers()

        def log_message(self, *_args):
            pass

    with tempfile.TemporaryDirectory(prefix="maa-chrome-smoke-") as directory:
        project = Path(directory) / "before"
        dest = project / "适配版/MaaEnd Chrome.app/Contents/MacOS/chrome-controller"
        dest.mkdir(parents=True)
        for name in ("libMaaEndChromeController.dylib", "chrome-bridge.mjs"):
            shutil.copy2(ROOT / "controller" / name, dest / name)
        moved = project.rename(Path(directory) / "移动后 项目")
        profile = moved / "work/chrome-profile"
        profile.mkdir(parents=True)
        with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            url = f"http://127.0.0.1:{server.server_port}/"
            # Headless Chrome on macOS reserves 87 CSS pixels for its browser frame.
            command = [str(args.chrome), "--headless", "--disable-gpu", "--no-first-run",
                       "--disable-background-networking", "--no-proxy-server",
                       "--remote-debugging-address=127.0.0.1", "--remote-debugging-port=0",
                       f"--user-data-dir={profile}", f"--window-size={args.width},{args.height + 87}",
                       f"--force-device-scale-factor={args.scale}", url]
            with (Path(directory) / "chrome.log").open("w+") as log:
                chrome = subprocess.Popen(command, stdout=log, stderr=log)
                try:
                    for _ in range(100):
                        if chrome.poll() is not None:
                            log.seek(0)
                            raise RuntimeError(log.read())
                        try:
                            port = (profile / "DevToolsActivePort").read_text().splitlines()[0]
                            with urlopen(f"http://127.0.0.1:{port}/json/list", timeout=1) as response:
                                if any(page["url"] == url for page in json.load(response)):
                                    break
                        except (OSError, IndexError):
                            pass
                        time.sleep(0.1)
                    else:
                        raise RuntimeError("Chrome did not expose the offline fixture")
                    exercise(args, events, url, profile)
                finally:
                    if chrome.poll() is None:
                        chrome.terminate()
                        try:
                            chrome.wait(timeout=5)
                        except subprocess.TimeoutExpired:
                            chrome.kill()
                            chrome.wait()
                    server.shutdown()
                    # Chrome helpers may finish writing the test profile after
                    # the browser exits. Let them settle before temp cleanup.
                    time.sleep(1.5)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node", default=shutil.which("node"))
    parser.add_argument("--chrome", type=Path, default=CHROME)
    parser.add_argument("--framework", type=Path, default=FRAMEWORK)
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=755)
    parser.add_argument("--scale", type=int, choices=[1, 2], default=2)
    parser.add_argument("--fixture", type=Path, help="Optional local JPEG for the offline browser page")
    parser.add_argument("--output", type=Path, help="Write the MaaFramework cached image as PNG")
    run(parser.parse_args())
