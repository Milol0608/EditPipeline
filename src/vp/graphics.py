"""Animated graphics: an HTML file rendered frame by frame to a transparent clip.

The file sits in the project's `media` folder, or in this repository's `graphics` folder, and defines `window.draw(t, seconds)`, which sets
the whole picture for time `t`. It is loaded without network access. `window.data` holds the overlay's
`text`, `x` and `y`, and `solid`, which is true when the graphic is the whole shot and not laid over one.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import threading
from pathlib import Path
from uuid import uuid4

from .ff import MediaError
from .store import Store, StoreError

SHARED = Path(__file__).parents[2] / "graphics"
_one_at_a_time = threading.Lock()
STARTER = """<!DOCTYPE html>
<html><head><meta charset="utf-8"><style>
html,body{margin:0;height:100%;background:transparent;overflow:hidden;font-family:Arial,sans-serif}
#card{position:absolute;left:8vw;bottom:26vh;padding:2.2vmin 4vmin;background:#f0a63a;color:#141414;font-size:6vmin;font-weight:700;border-radius:1.4vmin}
</style></head><body><div id="card">Your text</div><script>
const ease = x => 1 - Math.pow(1 - Math.min(Math.max(x, 0), 1), 3)
window.draw = (t, seconds) => {
  const shown = Math.min(ease(t / 0.4), ease((seconds - t) / 0.3))
  const card = document.getElementById('card')
  card.style.opacity = shown
  card.style.transform = `translateX(${(1 - shown) * -12}vw)`
}
</script></body></html>
"""


def _browser(play):
    for channel in ("msedge", "chrome", None):
        try:
            return play.chromium.launch(channel=channel, args=["--ignore-gpu-blocklist", "--enable-gpu", "--use-angle=default"])
        except Exception:  # noqa: BLE001 - any failure means "try the next browser"
            continue
    raise StoreError("Graphics need Microsoft Edge or Google Chrome.")


def build(store: Store, name: str, seconds: float, width: int, height: int, fps: int, data: dict | None = None) -> Path:
    source = next((p for p in (store.path / "media" / name, SHARED / name) if p.exists()), None)
    if not source:
        raise StoreError(f"There is no graphic called {name} in {store.path / 'media'} or {SHARED}")
    handed = json.dumps(data or {}, sort_keys=True).replace("<", "\\u003c")
    page_text = source.read_text(encoding="utf-8").replace("<head>", f"<head><script>window.data={handed}</script>", 1)
    key = hashlib.sha256(f"{page_text}|{seconds}|{width}|{height}|{fps}".encode()).hexdigest()[:24]
    target = store.path / "cache" / f"{key}.mov"
    with _one_at_a_time:
        if target.exists():
            return target
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as error:
            raise StoreError("Graphics aren't installed. Run `uv sync --extra graphics`.") from error
        partial = target.with_name(f"{key}.{uuid4().hex[:8]}.part.mov")
        with sync_playwright() as play:
            browser = _browser(play)
            try:
                page = browser.new_page(viewport={"width": width, "height": height})
                page.route("**/*", lambda r: r.abort())
                page.set_content(page_text)
                page.evaluate("document.fonts.ready.then(() => 0)")
                if not page.evaluate("typeof window.draw === 'function'"):
                    raise StoreError(f"{name} must define window.draw(t, seconds)")
                encoder = subprocess.Popen(
                    ["ffmpeg", "-v", "error", "-y", "-f", "image2pipe", "-framerate", str(fps), "-c:v", "png", "-i", "-",
                     "-c:v", "qtrle", str(partial)], stdin=subprocess.PIPE, stderr=subprocess.PIPE)
                try:
                    for frame in range(max(1, round(seconds * fps))):
                        page.evaluate("([t, s]) => { window.draw(t, s) }", [frame / fps, seconds])
                        encoder.stdin.write(page.screenshot(omit_background=True, type="png"))
                finally:
                    encoder.stdin.close()
                    problem = encoder.stderr.read().decode("utf-8", "replace")
                    encoder.wait()
                if encoder.returncode:
                    raise MediaError("Couldn't save the graphic: " + problem[-300:])
            finally:
                browser.close()
        partial.replace(target)
    return target
