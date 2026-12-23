"""Finds media, records where it is, and looks at it cheaply on this computer."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import ff
from .schema import Asset, Project
from .store import Store, StoreError, write

VIDEO = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".mts", ".m2ts"}
IMAGE = {".jpg", ".jpeg", ".png", ".webp", ".svg"}
AUDIO = {".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg"}


def kind(path: Path) -> str | None:
    suffix = path.suffix.lower()
    return "video" if suffix in VIDEO else "image" if suffix in IMAGE else "audio" if suffix in AUDIO else None


def fingerprint(path: Path) -> str:
    """Identifies a file by its size and both ends, which is quick even for huge files."""
    size = path.stat().st_size
    digest = hashlib.sha256(str(size).encode())
    with path.open("rb") as file:
        digest.update(file.read(1 << 20))
        if size > 1 << 21:
            file.seek(-(1 << 20), 2)
            digest.update(file.read())
    return digest.hexdigest()[:20]


def locations(store: Store) -> dict:
    file = store.path / "footage.json"
    return json.loads(file.read_text(encoding="utf-8")) if file.exists() else {}


def locate(store: Store, asset_id: str) -> Path:
    entry = locations(store).get(asset_id)
    if not entry:
        raise StoreError(f"There is no file recorded for '{asset_id}'. Add it with `vp footage` or `vp import`.")
    path = Path(entry["path"])
    path = path if path.is_absolute() else store.path / path
    if not path.exists():
        raise StoreError(f"'{asset_id}' is missing: {path}\nIf it moved, run `vp footage {store.name} <new folder>`.")
    return path


def _describe(asset_id: str, path: Path, licence: str, note: str, ai_made: bool) -> Asset:
    what = kind(path)
    info = ff.probe(path) if path.suffix.lower() != ".svg" else {"seconds": 0, "width": 0, "height": 0, "fps": 0, "has_audio": False}
    return Asset(id=asset_id, kind=what, name=path.name, seconds=0 if what == "image" else info["seconds"],
                 width=info["width"], height=info["height"], fps=0 if what == "image" else info["fps"],
                 has_audio=info["has_audio"], licence=licence, licence_note=note, ai_made=ai_made)


def _next_id(project: Project, places: dict, what: str) -> str:
    """Never reuses an id, even one that was undone, because older versions still point to its file."""
    used = {a.id for a in project.assets} | set(places)
    return next(i for n in range(1, 100_000) if (i := f"{what[0]}{n:03}") not in used)


def add_folder(store: Store, folder: Path, licence: str = "own", note: str = "") -> tuple[list[Asset], list[str]]:
    """Add every media file in a folder. Files already known are matched by content, so moved footage is found again."""
    folder = folder.resolve()
    files = [folder] if folder.is_file() else sorted(p for p in folder.rglob("*") if p.is_file())
    files = [p for p in files if kind(p) and p.suffix.lower() != ".svg"]
    if not files:
        raise StoreError(f"No video, image or audio files in {folder}")
    project, places, added, skipped = store.load(), locations(store), [], []
    current = {a.id for a in project.assets}
    known = {entry["print"]: asset_id for asset_id, entry in places.items() if asset_id in current}
    with ThreadPoolExecutor(8) as pool:
        prints = list(pool.map(fingerprint, files))
    for path, mark in zip(files, prints, strict=True):
        if mark in known:
            places[known[mark]]["path"] = str(path)
            continue
        try:
            asset = _describe(_next_id(project, places, kind(path)), path, licence, note, False)
        except ff.MediaError as error:
            skipped.append(str(error))
            continue
        project.assets.append(asset)
        added.append(asset)
        known[mark] = asset.id
        places[asset.id] = {"path": str(path), "print": mark}
    write(store.path / "footage.json", json.dumps(places, indent=2) + "\n")
    if added:
        store.save(project, "footage added")
    return added, skipped


def take(store: Store, project: Project, file: Path, licence: str, note: str, ai_made: bool = False) -> Asset:
    """Copy one file into the project and add it to `project`. The caller saves the plan."""
    if not kind(file):
        raise StoreError(f"{file.name} isn't a video, image or audio file this can use")
    places = locations(store)
    asset_id = _next_id(project, places, kind(file))
    target = store.path / "media" / f"{asset_id}{file.suffix.lower()}"
    shutil.copyfile(file, target)
    asset = _describe(asset_id, target, licence, note, ai_made)
    asset.name = file.name
    project.assets.append(asset)
    places[asset_id] = {"path": f"media/{target.name}", "print": fingerprint(target)}
    write(store.path / "footage.json", json.dumps(places, indent=2) + "\n")
    return asset


def _look(store: Store, asset: Asset) -> dict:
    """Contact sheet, scene changes and quiet stretches for one clip."""
    path, folder = locate(store, asset.id), store.path / "analysis"
    count = min(24, max(4, round(asset.seconds / 2)))
    step = asset.seconds / count
    tile = "scale=240:240:force_original_aspect_ratio=decrease,pad=240:240:(ow-iw)/2:(oh-ih)/2"
    stamp = "drawtext=text='%{pts\\:hms}':fontsize=18:fontcolor=white:box=1:boxcolor=black@0.7:x=4:y=h-24"
    quick = ["-skip_frame", "nokey"] if asset.seconds > 600 else []
    sheet = folder / f"{asset.id}.jpg"
    ff.run(*quick, "-i", path, "-vf", f"fps=1/{step:.4f}:start_time=0,{tile},{stamp},tile=6x{-(-count // 6)}",
           "-frames:v", 1, "-q:v", 4, sheet)
    log = ff.run(*quick, "-i", path, "-vf", "scale=320:-2,scdet=threshold=12", "-an", "-f", "null", "-")
    scenes = [round(float(t), 2) for t in re.findall(r"lavfi\.scd\.time: ?([\d.]+)", log)]
    quiet = []
    if asset.has_audio:
        log = ff.run("-i", path, "-vn", "-af", "silencedetect=noise=-35dB:d=0.7", "-f", "null", "-")
        starts = [float(x) for x in re.findall(r"silence_start: ([\d.-]+)", log)]
        ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", log)] + [asset.seconds]
        quiet = [[round(max(a, 0), 2), round(b, 2)] for a, b in zip(starts, ends)]
    result = {"asset": asset.id, "name": asset.name, "seconds": round(asset.seconds, 2),
              "size": f"{asset.width}x{asset.height}", "fps": asset.fps, "scenes": scenes[:200], "quiet": quiet[:200],
              "sheet": str(sheet)}
    write(folder / f"{asset.id}.json", json.dumps(result, indent=1) + "\n")
    return result


def analyse(store: Store) -> list[dict]:
    """Look at clips that haven't been looked at yet."""
    (store.path / "analysis").mkdir(exist_ok=True)
    clips = [a for a in store.load().assets if a.kind == "video" and a.seconds > 0]
    todo = [a for a in clips if not (store.path / "analysis" / f"{a.id}.json").exists()]
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda a: _look(store, a), todo))
    return [json.loads((store.path / "analysis" / f"{a.id}.json").read_text(encoding="utf-8")) for a in clips]
