"""Works out where everything falls. Never stored, so it can't disagree with the plan."""

from __future__ import annotations

from dataclasses import dataclass

from .schema import Project, Section, Shot


@dataclass(frozen=True)
class Placed:
    section: Section
    number: int
    shot: Shot
    start: int    # first frame on the timeline
    frames: int


def place(project: Project) -> list[Placed]:
    placed, at = [], 0
    for number, section in enumerate(project.sections, 1):
        for shot in section.shots:
            frames = max(1, round(shot.seconds * project.fps))
            placed.append(Placed(section, number, shot, at, frames))
            at += frames
    return placed


def spans(project: Project) -> dict[str, tuple[int, int]]:
    """First and last-plus-one frame of each section."""
    found: dict[str, tuple[int, int]] = {}
    for item in place(project):
        first = found.get(item.section.id, (item.start, 0))[0]
        found[item.section.id] = (first, item.start + item.frames)
    return found


def picture(shot: Shot) -> tuple[str | None, float, float]:
    """The asset to show, and its in and out points. None means there is no file: a graphic, or nothing yet."""
    if shot.source:
        length = shot.source.end - shot.source.start
        if shot.ai_edit and shot.ai_edit.asset_id:
            return shot.ai_edit.asset_id, 0, length
        return shot.source.asset_id, shot.source.start, shot.source.end
    return shot.generate.asset_id, 0, shot.generate.seconds
