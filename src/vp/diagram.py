"""Builds the clickable diagram: a page, its data and its pictures, ready to publish."""

from __future__ import annotations

import hashlib
import json
import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import ff, paid
from .approvals import approved
from .footage import locate
from .routing import maker, routes, why
from .schema import SIZES, Project
from .store import Store, StoreError, write
from .timeline import picture, place, spans
from .voice import peaks

PAGE = Path(__file__).parents[2] / "web" / "diagram" / "index.html"
LIMIT = 32 * 1024 * 1024


def _still(store: Store, project: Project, asset_id: str, at: float, width: int, out: Path) -> str:
    """One small picture, kept in the cache between builds."""
    path, asset = locate(store, asset_id), project.asset(asset_id)
    if path.suffix.lower() == ".svg":
        name = f"{hashlib.sha256(path.read_bytes()).hexdigest()[:16]}.svg"
        shutil.copyfile(path, out / name)
        return f"frames/{name}"
    at = 0 if asset.kind == "image" else max(0, min(at, asset.seconds - 0.1))
    name = hashlib.sha256(f"{store.name}|{asset_id}|{at:.3f}|{width}".encode()).hexdigest()[:16] + ".jpg"
    kept = store.path / "cache" / name
    if not kept.exists():
        seek = [] if asset.kind == "image" else ["-ss", f"{at:.3f}"]
        ff.run(*seek, "-i", path, "-frames:v", 1, "-vf", f"scale={width}:-2:flags=lanczos,format=yuvj420p", "-q:v", 4, kept)
    shutil.copyfile(kept, out / name)
    return f"frames/{name}"


def _from_rough(store: Store, number: int, at: float, width: int, out: Path) -> str | None:
    """A picture of the finished look, once there is a rough cut of this version."""
    made, clip = store.path / "out" / "rough" / "version.txt", store.path / "out" / "rough" / f"{number:02}.mp4"
    if not made.exists() or made.read_text().strip() != str(store.version()) or not clip.exists():
        return None
    name = hashlib.sha256(f"{store.name}|{store.version()}|{number}|{at:.3f}|{width}".encode()).hexdigest()[:16] + ".jpg"
    ff.run("-ss", f"{at:.3f}", "-i", clip, "-frames:v", 1, "-vf", f"scale={width}:-2:flags=lanczos,format=yuvj420p", "-q:v", 4, out / name)
    return f"frames/{name}"


def _status(store: Store, project: Project, section, tools: dict, good: set[str]) -> str:
    if section.id in good:
        return "approved"
    if any(not tools[s.id].ready for s in section.shots) or (section.audio.narration and not section.audio.narration_asset_id):
        return "to make"
    return "ready"


def view(store: Store, project: Project, frames: Path, waiting: bool = False) -> dict:
    tools, good, fps, bounds = routes(project), approved(store, project), project.fps, spans(project)
    shots = {p.shot.id: p for p in place(project)}

    def rough(number: int, at: float, width: int) -> str | None:
        return None if waiting else _from_rough(store, number, at, width, frames)     # the rough cut shows the approved plan

    def section_view(number_section):
        number, section = number_section
        begin, end = (f / fps for f in bounds[section.id])
        made = []
        for shot in section.shots:
            asset_id, a, b = picture(shot)
            at, heard = shots[shot.id], None
            if asset_id and section.audio.clip_audio and project.asset(asset_id).has_audio:
                heard = peaks(locate(store, asset_id), a, b - a)
            made.append(shot.model_dump(mode="json") | {
                "at": at.start / fps, "seconds": at.frames / fps, "tool": tools[shot.id].tool, "reason": tools[shot.id].reason,
                "ready": tools[shot.id].ready, "maker": maker(project, shot), "maker_why": why(project, shot),
                "peaks": heard, "file": project.asset(asset_id).name if asset_id else shot.generate.prompt if shot.generate.graphic else None,
                "available": project.asset(shot.source.asset_id).seconds if shot.source else None,
                "thumb": _still(store, project, asset_id, (a + b) / 2, 200, frames) if asset_id
                else rough(number, at.start / fps - begin + at.frames / fps / 2, 200)})
        keys = [k.model_dump(mode="json") | {
            "image": _still(store, project, k.asset_id, k.at, 420, frames) if k.asset_id
            else rough(number, (end - begin) * (k.slot - 0.5) / 4, 420)}
            for k in sorted(section.key_frames, key=lambda k: k.slot)]
        return section.model_dump(mode="json") | {
            "number": number, "at": begin, "length": end - begin, "shots": made, "key_frames": keys,
            "status": _status(store, project, section, tools, good)}

    with ThreadPoolExecutor(4) as pool:
        sections = list(pool.map(section_view, enumerate(project.sections, 1)))
    settled, reserved = paid.spent(store)
    music = []
    for cue in project.music:
        asset = project.asset(cue.asset_id) if cue.asset_id else None
        music.append(cue.model_dump(mode="json") | {
            "at": bounds[cue.from_section][0] / fps, "until": bounds[cue.to_section][1] / fps,
            "file": asset.name if asset else None, "licence": asset.licence if asset else None})
    return {
        "view": 1, "name": store.name, "version": store.version(), "waiting": waiting, "title": project.title, "brief": project.brief,
        "format": project.format, "shape": project.shape, "size": SIZES[project.shape], "fps": fps,
        "language": project.language, "seconds": sum(p.frames for p in shots.values()) / fps,
        "target": project.target_seconds, "captions": project.captions.model_dump(mode="json"),
        "camera_plan": project.camera_plan.model_dump(mode="json"), "sections": sections, "music": music,
        "credits": {"cap": project.credits_cap, "spent": settled, "reserved": reserved}, "previews": []}


def build(store: Store, project: Project, previews: bool = False, waiting: bool = False) -> tuple[Path, list[str], list[str]]:
    """Returns the folder, the files that are new or changed since last time, and the ones no longer used."""
    if not project.sections:
        raise StoreError("The plan has no sections yet.")
    folder, record = store.path / "out" / "diagram", store.path / "cache" / "diagram.json"
    shutil.rmtree(folder, ignore_errors=True)
    (folder / "frames").mkdir(parents=True)
    data = view(store, project, folder / "frames", waiting)
    if previews and not waiting:
        for clip in sorted((store.path / "out" / "rough").glob("[0-9]*.mp4")):
            if clip.stat().st_size < LIMIT:
                (folder / "previews").mkdir(exist_ok=True)
                shutil.copyfile(clip, folder / "previews" / clip.name)
                data["previews"].append(int(clip.stem))
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    write(store.path / "cache" / "view.json", text)
    # The plan goes inside the page, so it also opens straight from a file
    blank = '<script type="application/json" id="plan">null</script>'
    write(folder / "index.html", PAGE.read_text(encoding="utf-8").replace(
        blank, blank.replace("null", text.replace("<", "\\u003c")), 1))
    now = {p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.rglob("*") if p.is_file()}
    before = json.loads(record.read_text(encoding="utf-8")) if record.exists() else {}
    return folder, sorted(f for f, h in now.items() if before.get(f) != h), sorted(set(before) - set(now))


def published(store: Store, slug: str) -> None:
    """Remember what is online, so next time only the changes are sent."""
    folder = store.path / "out" / "diagram"
    now = {p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.rglob("*") if p.is_file()}
    write(store.path / "cache" / "diagram.json", json.dumps(now))
    write(store.path / "artifact.json", json.dumps({"slug": slug}) + "\n")


def contact_sheet(store: Store, project: Project) -> Path:
    """All key frames in one picture, so they can be checked cheaply before publishing."""
    folder = store.path / "out" / "diagram"
    data = json.loads((store.path / "cache" / "view.json").read_text(encoding="utf-8"))
    pictures = [folder / k["image"] for s in data["sections"] for k in s["key_frames"] if k["image"] and k["image"].endswith(".jpg")]
    if not pictures:
        raise StoreError("There are no footage key frames to show.")
    out = store.path / "analysis" / "key-frames.jpg"
    listing = store.path / "cache" / "key-frames.txt"
    write(listing, "".join(f"file '{p.as_posix()}'\nduration 1\n" for p in pictures))
    ff.run("-f", "concat", "-safe", 0, "-i", listing, "-vf",
           f"scale=180:180:force_original_aspect_ratio=decrease,pad=184:184:(ow-iw)/2:(oh-ih)/2,fps=1,tile=8x{-(-len(pictures) // 8)}",
           "-frames:v", 1, "-q:v", 4, out)
    return out
