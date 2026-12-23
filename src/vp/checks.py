"""Looks for problems before a video is called finished."""

from __future__ import annotations

import re
from pathlib import Path

from . import ff
from .render import FINAL, size
from .routing import routes
from .schema import Project
from .timeline import place


def plan_problems(project: Project) -> tuple[list[str], list[str]]:
    """(must fix, worth knowing) from the plan alone."""
    stop, note = [], []
    used: set[str] = set()
    for number, section in enumerate(project.sections, 1):
        where = f"{number:02} {section.title}"
        for shot in section.shots:
            for part in (shot.source, shot.generate, shot.ai_edit):
                if part and part.asset_id:
                    used.add(part.asset_id)
        used |= {o.asset_id for o in section.overlays if o.asset_id}
        audio = section.audio
        if audio.narration and not audio.narration_asset_id:
            stop.append(f"{where}: narration is written but not recorded")
        if audio.narration_asset_id:
            used.add(audio.narration_asset_id)
            length = project.asset(audio.narration_asset_id).seconds
            if length > section.seconds + 0.05:
                stop.append(f"{where}: narration is {length - section.seconds:.1f}s longer than the section")
    for shot_id, chosen in routes(project).items():
        if not chosen.ready:
            stop.append(f"shot {shot_id}: not made yet ({chosen.reason})")
        elif chosen.tool == "by hand":
            note.append(f"shot {shot_id}: to do by hand - {chosen.reason}")
    for cue in project.music:
        if cue.asset_id:
            used.add(cue.asset_id)
        else:
            stop.append(f"music {cue.id}: no file chosen yet")
    for asset in project.assets:
        if asset.id in used and asset.licence == "unclear":
            stop.append(f"{asset.name}: licence is unclear")
    made = [a.name for a in project.assets if a.id in used and a.ai_made]
    if made:
        note.append(f"AI-made media used, which platforms may ask you to label: {', '.join(made)}")
    if abs(project.seconds - project.target_seconds) > project.target_seconds * 0.05:
        note.append(f"length is {project.seconds:.1f}s, target is {project.target_seconds:g}s")
    return stop, note


def file_problems(project: Project, file: Path, shape: str) -> tuple[list[str], list[str]]:
    stop, note = [], []
    info, frames = ff.probe(file), sum(p.frames for p in place(project))
    if (info["width"], info["height"]) != size(project, FINAL, shape):
        stop.append(f"size is {info['width']}x{info['height']}")
    if abs(info["fps"] - project.fps) > 0.01:
        stop.append(f"frame rate is {info['fps']}")
    if info["frames"] != frames:
        stop.append(f"{info['frames']} frames, expected {frames}")
    log = ff.run("-i", file, "-vf", "scale=320:-2,blackdetect=d=0.5:pix_th=0.06,freezedetect=n=0.0005:d=2",
                 "-af", "silencedetect=noise=-50dB:d=2,ebur128=peak=true", "-f", "null", "-")
    for start, length in re.findall(r"black_start:([\d.]+).*?black_duration:([\d.]+)", log):
        note.append(f"black picture at {float(start):.1f}s for {float(length):.1f}s")
    note += [f"still picture from {float(t):.1f}s" for t in re.findall(r"freeze_start: ([\d.]+)", log)]
    note += [f"silence from {max(float(t), 0):.1f}s" for t in re.findall(r"silence_start: ([\d.-]+)", log)]
    loud = re.findall(r"I:\s+(-?[\d.]+|-inf) LUFS", log)
    peak = re.findall(r"Peak:\s+(-?[\d.]+|-inf) dBFS", log)
    if loud:
        note.append(f"loudness {loud[-1]} LUFS")
    if peak and float(peak[-1]) > -0.5:
        stop.append(f"sound peaks at {peak[-1]} dBFS and may distort")
    return stop, note
