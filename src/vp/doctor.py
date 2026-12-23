"""Checks that this computer can run the pipeline."""

from __future__ import annotations

import shutil
import subprocess
import sys
from importlib.util import find_spec

FILTERS = ["ass", "drawtext", "loudnorm", "scdet", "sidechaincompress", "vidstabtransform", "xfade", "zoompan"]


def _output(*command: str) -> str:
    return subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30).stdout


def check() -> list[tuple[bool, str]]:
    results = [(sys.version_info[:2] == (3, 13), f"Python {sys.version.split()[0]}")]
    for tool in ("ffmpeg", "ffprobe", "uv", "git"):
        found = shutil.which(tool) is not None
        results.append((found, tool if found else f"{tool} is not installed, or this app needs a restart"))
    if shutil.which("ffmpeg"):
        names = {line.split()[1] for line in _output("ffmpeg", "-hide_banner", "-filters").splitlines()
                 if len(line.split()) > 2}
        missing = [f for f in FILTERS if f not in names]
        results.append((not missing, "FFmpeg filters" + (f" missing: {', '.join(missing)}" if missing else "")))
    for package, what in {"playwright": "graphics", "kokoro_onnx": "voice", "faster_whisper": "speech"}.items():
        found = find_spec(package) is not None
        results.append((found, f"{what} package" + ("" if found else " missing, run setup again")))
    return results
