"""The edit sheet, and an optional CapCut project."""

from __future__ import annotations

import csv
import html
import io
import json
import os
import shutil
import subprocess
from pathlib import Path

from .footage import locate
from .render import FINAL, Renderer, size
from .routing import route
from .schema import Look, Project
from .store import Store, StoreError, write
from .timeline import picture, place, spans

CAPCUT_CLI = "capcut-cli@0.39.2"
CAPCUT_TRANSITIONS = {"dissolve": "dissolve", "whip": "horizontal-blur"}


def clock(frame: int, fps: int) -> str:
    seconds = frame // fps
    return f"{seconds // 60:02}:{seconds % 60:02}:{frame % fps:02}"


def rows(project: Project) -> list[dict]:
    found = []
    for item in place(project):
        shot = item.shot
        asset_id, begin, end = picture(shot)
        look = [f"{k} {v:+g}" for k, v in shot.look.model_dump().items() if v]
        effects = ([f"{shot.camera_effect.move} {shot.camera_effect.amount:g}"] if shot.camera_effect.move != "none" else []) + look
        effects += [f"speed ramp {shot.ramp}"] if shot.ramp != "none" else []
        effects += shot.fx
        effects += [f"speed {shot.speed:g}x"] if shot.speed != 1 else []
        effects += [w for w, on in (("reverse", shot.reverse), ("stabilise", shot.stabilise)) if on]
        effects += [f"hold last frame {shot.hold_end:g}s"] if shot.hold_end else []
        tool = route(shot)
        found.append({
            "section": f"{item.number:02} {item.section.title}", "shot": shot.id,
            "starts": clock(item.start, project.fps), "ends": clock(item.start + item.frames, project.fps),
            "file": project.asset(asset_id).name if asset_id else f"CGI: {shot.generate.graphic}" if shot.generate.graphic else f"NOT MADE: {shot.generate.prompt}",
            "in": f"{begin:.2f}" if asset_id else "", "out": f"{end:.2f}" if asset_id else "",
            "effects": ", ".join(effects + shot.effects),
            "transition in": shot.transition_in.kind, "tool": tool.tool, "by hand": shot.manual,
        })
    return found


def sheet(store: Store, project: Project) -> list[Path]:
    folder, data, cell = store.path / "out", rows(project), html.escape
    text = io.StringIO()
    writer = csv.DictWriter(text, fieldnames=list(data[0]), lineterminator="\n")
    writer.writeheader()
    # A leading =, +, - or @ would run as a formula in a spreadsheet
    writer.writerows([{k: "'" + v if v[:1] in "=+-@" else v for k, v in row.items()} for row in data])
    write(folder / "edit-sheet.csv", "\ufeff" + text.getvalue())
    bounds, sound = spans(project), []
    for number, section in enumerate(project.sections, 1):
        begin = clock(bounds[section.id][0], project.fps)
        sound += [(begin, f"{number:02} Title: {t.text} (+{t.start:g}s for {t.seconds:g}s, {t.position})") for t in section.titles]
        if section.audio.narration:
            sound.append((begin, f"{number:02} Narration: {section.audio.narration}"))
        if section.leave_out:
            sound.append((begin, f"{number:02} Leave out: {'; '.join(section.leave_out)}"))
    for cue in project.music:
        name = project.asset(cue.asset_id).name if cue.asset_id else f"NOT CHOSEN: {cue.prompt}"
        sound.append((clock(bounds[cue.from_section][0], project.fps), f"Music: {name}, until {clock(bounds[cue.to_section][1], project.fps)}"))
    media = "".join(f"<tr><td>{cell(a.name)}<td>{a.licence}<td>{cell(a.licence_note)}<td>{'yes' if a.ai_made else ''}" for a in project.assets)
    body = "".join("<tr>" + "".join(f"<td>{cell(v)}" for v in row.values()) for row in data)
    write(folder / "edit-sheet.html", f"""<!DOCTYPE html><html lang="en"><meta charset="utf-8"><title>{cell(project.title)}: edit sheet</title>
<style>body{{font:14px/1.45 Arial,sans-serif;margin:24px;color:#141414;background:#fff}}table{{border-collapse:collapse;width:100%;margin:8px 0 28px}}
th,td{{border-bottom:1px solid #ccc;padding:6px 8px;text-align:left;vertical-align:top}}th{{background:#f0f0f0}}tr{{break-inside:avoid}}@page{{size:landscape}}</style>
<h1>{cell(project.title)}</h1><p>{project.shape}, {project.fps} fps, {project.seconds:.1f}s. Times are minutes:seconds:frames.</p>
<h2>Shots</h2><table><tr>{''.join(f'<th>{cell(k)}' for k in data[0])}{body}</table>
<h2>Text, sound and notes</h2><table><tr><th>at<th>what{''.join(f'<tr><td>{a}<td>{cell(b)}' for a, b in sorted(sound))}</table>
<h2>Media and licences</h2><table><tr><th>file<th>licence<th>note<th>AI-made{media}</table></html>
""")
    return [folder / "edit-sheet.html", folder / "edit-sheet.csv"]


def capcut_spec(store: Store, project: Project) -> dict:
    """Simple shots stay editable. Anything CapCut's format can't receive is baked into the clip."""
    width, height = size(project, FINAL)
    plain = project.model_copy(deep=True)
    plain.captions.on = False
    for section in plain.sections:
        section.titles = []
        for shot in section.shots:
            shot.transition_in.kind = "cut"
    renderer, fps = Renderer(store, plain, FINAL), project.fps
    video, words, voices, effects = [], [], [], []
    baked = store.path / "out" / "capcut-media"     # CapCut keeps pointing here, so not in the cache
    baked.mkdir(parents=True, exist_ok=True)

    def keep(file: Path) -> str:
        if not (baked / file.name).exists():
            shutil.copyfile(file, baked / file.name)
        return str(baked / file.name)

    for position, item in enumerate(place(project)):
        shot, start, seconds = item.shot, item.start / fps, item.frames / fps
        asset_id, begin, _ = picture(shot)
        simple = (asset_id and project.asset(asset_id).kind == "video" and not shot.reverse and not shot.hold_end
                  and not shot.stabilise and shot.fit == "fill" and shot.camera_effect.move == "none"
                  and shot.look == Look() and not shot.fx and shot.ramp == "none" and not item.section.overlays
                  and abs(project.asset(asset_id).width * height - project.asset(asset_id).height * width) < width * 8
                  and not (shot.ai_edit and shot.ai_edit.asset_id))
        clip = {"ref": shot.id, "start": round(start, 6), "duration": round(seconds, 6), "type": "video"}
        if simple:
            available = (project.asset(asset_id).seconds - begin) / shot.speed
            clip |= {"path": str(locate(store, asset_id)), "sourceStart": begin, "speed": shot.speed,
                     "duration": round(min(seconds, available), 6),
                     "volume": item.section.audio.clip_volume if item.section.audio.clip_audio else 0}
        else:
            clip |= {"path": keep(renderer.shot(position)), "volume": 0}
            sound = renderer.clip_sound(position)
            voices.append({"path": keep(sound), "start": round(start, 6), "duration": round(seconds, 6)})
        video.append(clip)
        if position and shot.transition_in.kind in CAPCUT_TRANSITIONS:
            effects.append({"op": "transition", "target": video[position - 1]["ref"],
                            "slug": CAPCUT_TRANSITIONS[shot.transition_in.kind], "duration": shot.transition_in.seconds})
    tracks = [{"type": "video", "name": "Video", "items": video}]
    if voices:
        tracks.append({"type": "audio", "name": "Clip sound", "items": voices})
    bounds, narration, music = spans(project), [], []
    for section in project.sections:
        begin, end = (f / fps for f in bounds[section.id])
        if section.audio.narration_asset_id:
            narration.append({"path": str(locate(store, section.audio.narration_asset_id)), "start": round(begin, 6),
                              "duration": round(min(project.asset(section.audio.narration_asset_id).seconds, end - begin), 6)})
        for title in section.titles:
            words.append({"text": title.text, "start": round(begin + title.start, 6), "color": title.colour, "fontSize": 15,
                          "duration": round(min(title.seconds, end - begin - title.start), 6),
                          "y": {"top": 0.7, "middle": 0, "bottom": -0.6, "lower_left": -0.6}[title.position]})
    for cue in project.music:
        if cue.asset_id:
            begin, end = bounds[cue.from_section][0] / fps, bounds[cue.to_section][1] / fps
            length = project.asset(cue.asset_id).seconds
            at, offset = begin, cue.start
            while at < end - 0.05:      # CapCut has no loop, so repeat the file
                piece = min(end - at, length - offset)
                if piece <= 0:
                    break
                music.append({"path": str(locate(store, cue.asset_id)), "start": round(at, 6), "sourceStart": offset,
                              "duration": round(piece, 6), "volume": cue.volume})
                at, offset = at + piece, 0
    tracks += [{"type": kind, "name": name, "items": items} for kind, name, items in
               (("audio", "Narration", narration), ("audio", "Music", music), ("text", "Titles", words)) if items]
    ratio = {"vertical": "9:16", "wide": "16:9", "square": "1:1"}[project.shape]
    from .text import srt
    captions = srt(store, project) if project.captions.on else ""
    if captions:
        write(store.path / "out" / "captions.srt", captions)
        effects.append({"op": "captions", "path": str(store.path / "out" / "captions.srt")})
    return {"name": f"{store.name}-{store.version():04}", "width": width, "height": height, "fps": fps, "ratio": ratio,
            "tracks": tracks, **({"operations": effects} if effects else {})}


def capcut(store: Store, project: Project, send: bool) -> str:
    """Write the CapCut description, and with `send`, make the project in CapCut. CapCut must be closed."""
    spec = store.path / "out" / "capcut.json"
    write(spec, json.dumps(capcut_spec(store, project), indent=2, ensure_ascii=False) + "\n")
    if not send:
        return f"Wrote {spec}. Nothing was added to CapCut."
    folder = Path(os.environ.get("CAPCUT_DRAFT_DIR") or
                  Path(os.environ.get("LOCALAPPDATA", "")) / "CapCut" / "User Data" / "Projects" / "com.lveditor.draft")
    if not folder.is_dir():
        raise StoreError(f"CapCut isn't installed, or has never been opened (looked in {folder}).")
    if not any(p.is_dir() and any(p.glob("draft_*.json")) for p in folder.iterdir()):
        raise StoreError("Make one empty project in CapCut first and close CapCut. Its format is copied from there.")
    npx = shutil.which("npx")
    if not npx:
        raise StoreError("CapCut export needs Node.js. The edit sheet works without it.")
    done = subprocess.run([npx, "--yes", CAPCUT_CLI, "compile", str(spec), "--drafts", str(folder)],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
    if done.returncode:
        raise StoreError("CapCut export failed. The edit sheet still works.\n" + (done.stderr or done.stdout).strip()[-600:])
    return "Added to CapCut. Open it and check it, because this format is unofficial.\n" + done.stdout.strip()[-600:]
