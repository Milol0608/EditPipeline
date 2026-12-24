"""Picks a tool for each shot. Free local tools win whenever they can do the job. See plan section 4."""

from __future__ import annotations

from dataclasses import dataclass

from .schema import Project, Shot


@dataclass(frozen=True)
class Route:
    tool: str        # ffmpeg | higgsfield | by hand
    reason: str
    ready: bool      # nothing left to make
    fallback: str = ""


def route(shot: Shot, higgsfield: bool = True) -> Route:
    if shot.generate and shot.generate.graphic and not shot.generate.asset_id:
        return Route("graphics", "CGI drawn in code, free and local", True)
    if shot.generate:
        if shot.generate.asset_id:
            return Route("ffmpeg", "the new shot is already made", True)
        if higgsfield:
            return Route("higgsfield", "this shot doesn't exist yet", False, "footage, a moving still, or a placeholder card")
        return Route("by hand", "this shot doesn't exist and Higgsfield is off", False, "a placeholder card is shown")
    if shot.ai_edit:
        if shot.ai_edit.asset_id:
            return Route("ffmpeg", "the AI edit is already made", True)
        if higgsfield:
            return Route("higgsfield", "changes what is in the footage", False, "the original footage")
        return Route("by hand", "needs an AI edit and Higgsfield is off", False, "the original footage is shown")
    if shot.manual:
        return Route("by hand", shot.manual, True, "the FFmpeg version is used until then")
    return Route("ffmpeg", "cuts, moves, looks and text are free and local", True)


def routes(project: Project, higgsfield: bool = True) -> dict[str, Route]:
    return {shot.id: route(shot, higgsfield) for section in project.sections for shot in section.shots}
