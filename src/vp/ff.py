"""Runs FFmpeg and FFprobe."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path


class MediaError(Exception):
    """FFmpeg couldn't do it; the message holds the useful end of its output."""


def run(*args: object, cwd: Path | None = None) -> str:
    """Run FFmpeg and return its log."""
    command = ["ffmpeg", "-hide_banner", "-nostdin", "-y", *map(str, args)]
    result = subprocess.run(command, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode:
        raise MediaError("FFmpeg failed:\n" + "\n".join(result.stderr.strip().splitlines()[-8:]))
    return result.stderr


def raw(*args: object) -> bytes:
    """Run FFmpeg and return what it writes to standard output."""
    result = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", *map(str, args), "-"], capture_output=True)
    if result.returncode:
        raise MediaError("FFmpeg failed:\n" + result.stderr.decode("utf-8", "replace")[-800:])
    return result.stdout


def probe(path: Path) -> dict:
    """Length, size, frame rate and whether there is sound."""
    command = ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)]
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode:
        raise MediaError(f"Can't read {path.name}: {result.stderr.strip()[-300:]}")
    data = json.loads(result.stdout)
    streams = data.get("streams", [])
    video = next((s for s in streams if s["codec_type"] == "video"
                  and not s.get("disposition", {}).get("attached_pic")), None)
    info = {"seconds": float(data.get("format", {}).get("duration") or 0), "width": 0, "height": 0, "fps": 0.0,
            "has_audio": any(s["codec_type"] == "audio" for s in streams), "has_video": video is not None,
            "frames": 0, "codec": video["codec_name"] if video else ""}
    if video:
        top, _, bottom = video.get("avg_frame_rate", "0/1").partition("/")
        info["fps"] = round(float(top) / float(bottom), 3) if float(bottom or 0) else 0.0
        width, height = video["width"], video["height"]
        turned = any(abs(int(s.get("rotation", 0))) % 180 == 90 for s in video.get("side_data_list", []))
        info["width"], info["height"] = (height, width) if turned else (width, height)
        info["frames"] = int(video.get("nb_frames") or 0)
    return info
