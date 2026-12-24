"""Turns the plan into video, one cached piece per shot."""

from __future__ import annotations

import copy
import hashlib
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from . import ff, text
from .footage import fingerprint, locate
from .schema import SIZES, Look, Project, Shot
from .store import Store, StoreError
from .timeline import Placed, picture, place, spans

RATE = 48000
XFADE = {"dissolve": "fade", "black": "fadeblack", "white": "fadewhite", "whip": "hblur", "slide": "slideleft", "zoom": "zoomin"}


@dataclass(frozen=True)
class Quality:
    name: str
    scale: float
    crf: int
    preset: str


ROUGH = Quality("rough", 0.5, 27, "veryfast")
FINAL = Quality("final", 1, 18, "medium")


def settle(partial: Path, target: Path) -> None:
    """Put a finished file in place. If an identical job got there first, keep that one."""
    try:
        os.replace(partial, target)
    except PermissionError:
        if not target.exists():
            raise
        partial.unlink()


def _even(value: float) -> int:
    return max(2, round(value / 2) * 2)


def size(project: Project, quality: Quality, shape: str | None = None) -> tuple[int, int]:
    width, height = SIZES[shape or project.shape]
    return _even(width * quality.scale), _even(height * quality.scale)


def _camera(shot: Shot, width: int, height: int, done: int, frames: int) -> str | None:
    """A moving window over the picture. `done` frames have already played, for the tail under a transition."""
    move, a = shot.camera_effect.move, shot.camera_effect.amount
    if move == "none":
        return None
    t = f"(on+{done})"
    p = f"min({t}/{max(frames - 1, 1)},1)"
    smooth = f"({p}*{p}*(3-2*{p}))"
    zoom = {"push_in": f"(1+{a}*{smooth})", "pull_out": f"(1+{a}*(1-{smooth}))",
            "punch": f"(1+{a}*min(max(({p}-0.4)*{frames}/4,0),1))"}.get(move, f"(1+{a})")
    room = f"(1-1/{zoom})"
    cx, cy = f"(0.5+({shot.focus_x}-0.5)*{room})", f"(0.5+({shot.focus_y}-0.5)*{room})"
    if move in ("pan_left", "pan_right"):
        cx = f"(0.5+{room}*({smooth}-0.5)*{1 if move == 'pan_right' else -1})"
    elif move in ("pan_up", "pan_down"):
        cy = f"(0.5+{room}*({smooth}-0.5)*{1 if move == 'pan_down' else -1})"
    elif move == "shake":
        cx = f"(0.5+{room}*0.5*sin({t}*2.3)*cos({t}*0.9))"
        cy = f"(0.5+{room}*0.5*sin({t}*1.7+1))"
    elif move == "handheld":
        cx = f"(0.5+{room}*0.45*sin({t}*0.06)*cos({t}*0.023))"
        cy = f"(0.5+{room}*0.45*sin({t}*0.047+1))"
    left, right = f"{width}*({cx}-0.5/{zoom})", f"{width}*({cx}+0.5/{zoom})"
    top, bottom = f"{height}*({cy}-0.5/{zoom})", f"{height}*({cy}+0.5/{zoom})"
    return (f"perspective=x0='{left}':y0='{top}':x1='{right}':y1='{top}':x2='{left}':y2='{bottom}'"
            f":x3='{right}':y3='{bottom}':sense=source:interpolation=cubic:eval=frame")


def _look(look: Look, height: int) -> list[str]:
    found = []
    if look.warmth:
        found.append(f"colortemperature=temperature={round(6500 - look.warmth * (2500 if look.warmth > 0 else 4500))}")
    if look.tint > 0:       # rebuild the red that water takes away; greys and whites stay neutral
        t = look.tint
        found.append(f"colorchannelmixer=rr={1 - t * 0.6:.3f}:rg={t * 0.6:.3f}:gg={1 - t * 0.35:.3f}:gr={t * 0.35:.3f}")
    elif look.tint:
        found.append(f"colorbalance=gs={-look.tint * 0.2:.3f}:gm={-look.tint * 0.25:.3f}")
    if look.brightness or look.contrast or look.saturation:
        found.append(f"eq=brightness={look.brightness * 0.3:.3f}:contrast={1 + look.contrast * 0.6:.3f}"
                     f":saturation={1 + look.saturation:.3f}")
    if look.blur:
        found.append(f"gblur=sigma={look.blur * height / 40:.2f}")
    return found


def _fx(shot: Shot, label: str, height: int, fps: int) -> str:
    """Finishing effects, in a fixed order so grain and vignette always sit on top."""
    found = ""
    if "glow" in shot.fx:
        found += (f",format=gbrp,split[{label}g1][{label}g2];[{label}g2]gblur=sigma={height / 60:.1f},eq=brightness=-0.12[{label}g3];"
                  f"[{label}g1][{label}g3]blend=all_mode=screen:all_opacity=0.45,format=yuv420p")
    if "glitch" in shot.fx:
        push = max(2, round(height * 0.009))
        early = f"between(n,0,{round(fps * 0.13)})"
        found += (f",format=gbrp,rgbashift=rh=-{push}:bh={push}:gv={push // 3}:enable='{early}'"
                  f",rgbashift=rh={push // 2}:bh=-{push // 2}:enable='between(n,{round(fps * 0.17)},{round(fps * 0.24)})',format=yuv420p")
    if "flash" in shot.fx:
        found += ",fade=t=in:st=0:d=0.16:color=white"
    if "vignette" in shot.fx:
        found += ",vignette=angle=PI/4.6"
    if "grain" in shot.fx:
        found += ",noise=alls=7:allf=t"
    return found


class Renderer:
    def __init__(self, store: Store, project: Project, quality: Quality, shape: str | None = None):
        if not project.sections:
            raise StoreError("The plan has no sections yet.")
        self.store, self.project, self.quality, self.shape = store, project, quality, shape or project.shape
        self.width, self.height = size(project, quality, self.shape)
        self.fps, self.cache = project.fps, store.path / "cache"
        self.placed, self.events = place(project), text.events(store, project)
        self.prints: dict[str, str] = {}
        self._used: list[str] = []

    # Cache

    def _source(self, asset_id: str) -> Path:
        path = locate(self.store, asset_id)
        if asset_id not in self.prints:
            self.prints[asset_id] = fingerprint(path)
        return path

    def _cached(self, suffix: str, args: list, extra: str = "") -> Path:
        """Run FFmpeg once per distinct request. The name covers the command, the files and any text drawn."""
        key = hashlib.sha256(json.dumps([[str(a) for a in args], extra,
                                         [self.prints[p] for p in self._used]]).encode()).hexdigest()[:24]
        target = self.cache / f"{key}{suffix}"
        if not target.exists():
            partial = self.cache / f"{key}.{uuid4().hex[:8]}.part{suffix}"
            ff.run(*args, partial.name, cwd=self.cache)
            settle(partial, target)
        return target

    def _job(self) -> Renderer:
        """A copy that keeps its own list of files used, so jobs can run side by side."""
        job = copy.copy(self)
        job._used = []
        return job

    # Picture

    def _input(self, shot: Shot, frames: int, tail: bool) -> tuple[list, bool]:
        asset_id, begin, end = picture(shot)
        if asset_id is None and shot.generate.graphic:
            from .graphics import build
            path = build(self.store, shot.generate.graphic, end, self.width, self.height, self.fps,
                         {"solid": True, "text": shot.generate.prompt})
            if tail:
                return ["-ss", f"{max(0, end - 2 / self.fps):.4f}", "-i", path], True
            return ["-i", path], False
        if asset_id is None:
            return ["-f", "lavfi", "-t", frames / self.fps, "-i",
                    f"color=c=0x26323a:s={self.width}x{self.height}:r={self.fps}"], True
        path, asset = self._source(asset_id), self.project.asset(asset_id)
        self._used.append(asset_id)
        if asset.kind == "image":
            return ["-loop", 1, "-framerate", self.fps, "-t", frames / self.fps + 1, "-i", path], True
        frame = 1 / (asset.fps or 30)
        if tail:
            if shot.reverse or shot.hold_end or (asset.seconds and asset.seconds - end < 2 * frame):
                begin = begin if shot.reverse else max(0, min(end, asset.seconds or end) - 3 * frame)
                return ["-ss", f"{begin:.4f}", "-t", f"{1.5 * frame:.4f}", "-i", path], True
            return ["-ss", f"{end:.4f}", "-t", f"{frames / self.fps * shot.speed + 0.5:.4f}", "-i", path], False
        return ["-ss", f"{begin:.4f}", "-t", f"{end - begin:.4f}", "-i", path], False

    def _frame(self, shot: Shot, index: int, label: str, frames: int, still: bool, done: int, total: int) -> str:
        """The filters for one shot, from raw input to finished size."""
        zoom = 1 + shot.camera_effect.amount if shot.camera_effect.move != "none" else 1
        width, height = _even(self.width * zoom), _even(self.height * zoom)
        first = []
        if shot.stabilise and not still:
            first.append("deshake=rx=32:ry=32:edge=mirror")
        if shot.reverse and not still:
            first.append("reverse")
        if shot.ramp != "none" and not still and not done:
            _, begin, end = picture(shot)
            whole = end - begin
            share = f"min((PTS-STARTPTS)*TB/{whole:.4f},1)"
            curve = f"pow({share},1.9)" if shot.ramp == "in" else f"(1-pow(1-{share},1.9))"
            first.append(f"setpts='{whole / shot.speed:.4f}*{curve}/TB'")
        else:
            first.append("setpts=PTS-STARTPTS" if still else f"setpts=(PTS-STARTPTS)/{shot.speed}")
        first.append(f"fps={self.fps}")
        chain = f"[{index}:v]" + ",".join(first)
        cover = f"scale={width}:{height}:force_original_aspect_ratio=increase:flags=lanczos,crop={width}:{height}"
        if shot.fit == "blur":
            chain += (f",split[{label}a][{label}b];[{label}a]{cover},gblur=sigma={height / 40:.1f},eq=brightness=-0.12[{label}c];"
                      f"[{label}b]scale={width}:{height}:force_original_aspect_ratio=decrease:flags=lanczos[{label}d];"
                      f"[{label}c][{label}d]overlay=(W-w)/2:(H-h)/2")
        else:
            chain += f",{cover}:(iw-ow)*{shot.focus_x}:(ih-oh)*{shot.focus_y}"
        chain += ",setsar=1,format=yuv420p,tpad=stop=-1:stop_mode=clone"
        camera = _camera(shot, width, height, done, total)
        if camera:
            chain += f",{camera},scale={self.width}:{self.height}:flags=lanczos"
        looks = _look(shot.look, self.height)
        if looks:
            chain += "," + ",".join(looks)
        if done:            # under a transition the opening effects are long over
            shot = shot.model_copy(update={"fx": [f for f in shot.fx if f not in ("glitch", "flash")]})
        chain += _fx(shot, label, self.height, self.fps)
        return f"{chain},trim=end_frame={frames},setpts=PTS-STARTPTS,settb=1/{self.fps},fps={self.fps},format=yuv420p[{label}]"

    def _card(self, shot: Shot) -> list:
        """Words for a shot that hasn't been made, so nobody mistakes it for finished work."""
        words, rows, row = shot.generate.prompt.split(), [], ""
        for word in words[:40]:
            if len(row) + len(word) > 26:
                rows.append(row)
                row = ""
            row = f"{row} {word}".strip()
        body = "\\N".join(text._safe(r) for r in [*rows, row])
        return [(0, 1e6, "Caption", "{\\an5}PLACEHOLDER\\N\\N" + body)]

    def shot(self, position: int) -> Path:
        item = self.placed[position]
        shot, frames = item.shot, item.frames
        return self._job()._shot(position, item, shot, frames)

    def _shot(self, position: int, item: Placed, shot: Shot, frames: int) -> Path:
        inputs, still = self._input(shot, frames, False)
        graph, count, last = [self._frame(shot, 0, "main", frames, still, 0, frames)], 1, "main"
        kind = shot.transition_in.kind
        if kind != "cut" and position:
            before = self.placed[position - 1]
            length = min(max(2, round(shot.transition_in.seconds * self.fps)), frames - 1)
            if length > 1:
                more, frozen = self._input(before.shot, length, True)
                inputs += more
                graph.append(self._frame(before.shot, 1, "tail", length, frozen, before.frames, before.frames))
                graph.append(f"[tail][main]xfade=transition={XFADE[kind]}:duration={length / self.fps:.5f}:offset=0[mixed]")
                count, last = 2, "mixed"
        begin, seconds = item.start / self.fps, frames / self.fps
        section_start = next(p.start for p in self.placed if p.section.id == item.section.id) / self.fps
        for number, overlay in enumerate(item.section.overlays):
            a = section_start + overlay.start - begin
            b = a + overlay.seconds
            if b <= 0 or a >= seconds:
                continue
            if overlay.graphic:
                from .graphics import build
                path = build(self.store, overlay.graphic, overlay.seconds, self.width, self.height, self.fps,
                             {"text": overlay.text, "x": overlay.x, "y": overlay.y, "solid": False})
                image = False
            else:
                path, image = self._source(overlay.asset_id), self.project.asset(overlay.asset_id).kind == "image"
                self._used.append(overlay.asset_id)
            inputs += (["-loop", 1, "-framerate", self.fps, "-t", overlay.seconds] if image else ["-ss", f"{max(0, -a):.4f}"])
            inputs += ["-i", path]
            graph.append(f"[{count}:v]fps={self.fps},scale={self.width}:{self.height}:force_original_aspect_ratio=decrease,"
                         f"format=yuva420p,setpts=PTS-STARTPTS+{max(a, 0):.4f}/TB[o{number}]")
            graph.append(f"[{last}][o{number}]overlay=(W-w)/2:(H-h)/2:eof_action=pass"
                         f":enable='between(t,{a:.4f},{b - 0.5 / self.fps:.4f})'[w{number}]")
            count, last = count + 1, f"w{number}"
        shown = [(a - begin, b - begin, s, t) for a, b, s, t in self.events]
        if shot.generate and not shot.generate.asset_id and not shot.generate.graphic:
            shown = self._card(shot) + shown
        words = text.subtitles(shown, 0, seconds, self.width, self.height) or ""
        if words:
            name = hashlib.sha256(words.encode()).hexdigest()[:24] + ".ass"
            if not (self.cache / name).exists():
                partial = self.cache / f"{name}.{uuid4().hex[:8]}.part"
                partial.write_text(words, encoding="utf-8")
                settle(partial, self.cache / name)
            graph.append(f"[{last}]ass={name}[text]")
            last = "text"
        return self._cached(".mp4", [
            *inputs, "-filter_complex", ";".join(graph), "-map", f"[{last}]", "-frames:v", frames, "-an",
            "-c:v", "libx264", "-preset", self.quality.preset, "-crf", self.quality.crf, "-pix_fmt", "yuv420p",
            "-g", self.fps * 2, "-threads", 4, "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
            "-video_track_timescale", self.fps * 512])

    # Sound

    def _samples(self, frames: int) -> int:
        return frames * RATE // self.fps

    def clip_sound(self, position: int) -> Path:
        item = self.placed[position]
        shot, audio, samples = item.shot, item.section.audio, self._samples(item.frames)
        asset_id, begin, end = picture(shot)
        if shot.ai_edit and shot.source:
            asset_id, begin, end = shot.source.asset_id, shot.source.start, shot.source.end
        worker = self._job()
        if not (asset_id and audio.clip_audio and audio.clip_volume and self.project.asset(asset_id).has_audio):
            return worker._cached(".wav", ["-f", "lavfi", "-i", f"anullsrc=r={RATE}:cl=stereo", "-af",
                                           f"atrim=end_sample={samples}", "-c:a", "pcm_s16le"])
        path, speed, steps = self._source(asset_id), shot.speed, []
        worker._used.append(asset_id)
        while speed > 2:
            steps.append("atempo=2")
            speed /= 2
        while speed < 0.5:
            steps.append("atempo=0.5")
            speed /= 0.5
        steps.append(f"atempo={speed:.5f}")
        length = (end - begin) / shot.speed
        chain = (["areverse"] if shot.reverse else []) + steps + [
            f"aresample={RATE}", "aformat=channel_layouts=stereo", f"volume={audio.clip_volume}",
            "afade=t=in:d=0.01", f"afade=t=out:st={max(0, length - 0.015):.4f}:d=0.015", "apad", f"atrim=end_sample={samples}"]
        return worker._cached(".wav", ["-ss", f"{begin:.4f}", "-t", f"{end - begin:.4f}", "-i", path, "-vn", "-af",
                                       ",".join(chain), "-c:a", "pcm_s16le"])

    def _join(self, parts: list[Path], suffix: str) -> Path:
        listing = "".join(f"file '{p.name}'\n" for p in parts)
        key = hashlib.sha256(listing.encode()).hexdigest()[:24]
        target = self.cache / f"{key}{suffix}"
        if not target.exists():
            (self.cache / f"{key}.txt").write_text(listing, encoding="utf-8")
            partial = self.cache / f"{key}.part{suffix}"
            ff.run("-f", "concat", "-safe", 0, "-i", f"{key}.txt", "-c", "copy", partial.name, cwd=self.cache)
            os.replace(partial, target)
        return target

    def mix(self) -> Path:
        """Clip sound, narration and music for the whole video, so music never restarts at a cut."""
        self._used = []
        total = self._samples(sum(p.frames for p in self.placed))
        with ThreadPoolExecutor(6) as pool:
            clips = self._join(list(pool.map(self.clip_sound, range(len(self.placed)))), ".wav")
        inputs, graph, bounds = ["-i", clips.name], ["[0:a]anull[bed]"], spans(self.project)
        count, beds, voices = 1, ["[bed]"], []
        for cue in self.project.music:
            if not cue.asset_id:
                continue
            begin, end = bounds[cue.from_section][0], bounds[cue.to_section][1]
            seconds = (end - begin) / self.fps
            fade = min(1.5, seconds / 4)
            inputs += ["-stream_loop", -1, "-ss", cue.start, "-i", self._source(cue.asset_id)]
            self._used.append(cue.asset_id)
            graph.append(f"[{count}:a]aresample={RATE},aformat=channel_layouts=stereo,atrim=end_sample={self._samples(end - begin)},"
                         f"volume={cue.volume},afade=t=in:d=0.05,afade=t=out:st={seconds - fade:.3f}:d={fade:.3f},"
                         f"adelay=delays={self._samples(begin)}S:all=1[m{count}]")
            beds.append(f"[m{count}]")
            count += 1
        for section in self.project.sections:
            if not section.audio.narration_asset_id:
                continue
            begin, end = bounds[section.id]
            inputs += ["-i", self._source(section.audio.narration_asset_id)]
            self._used.append(section.audio.narration_asset_id)
            graph.append(f"[{count}:a]aresample={RATE},aformat=channel_layouts=stereo,atrim=end_sample={self._samples(end - begin)},"
                         f"adelay=delays={self._samples(begin)}S:all=1[n{count}]")
            voices.append(f"[n{count}]")
            count += 1
        graph.append(f"{''.join(beds)}amix=inputs={len(beds)}:normalize=0:duration=longest,apad,atrim=end_sample={total}[under]")
        last = "under"
        if voices:
            graph.append(f"{''.join(voices)}amix=inputs={len(voices)}:normalize=0:duration=longest,apad,atrim=end_sample={total},"
                         "asplit[voice][key]")
            graph.append("[under][key]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=400[ducked]")
            graph.append("[ducked][voice]amix=inputs=2:normalize=0:duration=longest[all]")
            last = "all"
        graph.append(f"[{last}]alimiter=limit=0.95:level=0[out]")
        script = ";".join(graph)
        how = ["-filter_complex", script]
        if len(script) > 8000:      # Windows limits the length of a command
            name = hashlib.sha256(script.encode()).hexdigest()[:24] + ".graph"
            (self.cache / name).write_text(script, encoding="utf-8")
            how = ["-/filter_complex", name]
        loose = self._cached(".wav", [*inputs, *how, "-map", "[out]", "-c:a", "pcm_s16le"])
        self._used = []
        log = ff.run("-i", loose.name, "-af", "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-", cwd=self.cache)
        found = json.loads(re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", log)[0])
        if found["input_i"] == "-inf" or float(found["input_i"]) < -60:
            return loose
        level = (f"loudnorm=I=-14:TP=-1.5:LRA=11:linear=true:measured_I={found['input_i']}:measured_TP={found['input_tp']}"
                 f":measured_LRA={found['input_lra']}:measured_thresh={found['input_thresh']}:offset={found['target_offset']}")
        return self._cached(".wav", ["-i", loose.name, "-af", f"{level},aresample={RATE},atrim=end_sample={total}",
                                     "-c:a", "pcm_s16le"], "level")

    # Whole videos

    def pictures(self) -> list[Path]:
        with ThreadPoolExecutor(max(1, (os.cpu_count() or 4) // 4)) as pool:
            return list(pool.map(self.shot, range(len(self.placed))))

    def _finish(self, picture_file: Path, sound: Path, out: Path, begin: int, frames: int) -> Path:
        partial = out.with_name(f"{out.stem}.part{out.suffix}")
        ff.run("-i", picture_file, "-ss", f"{begin / self.fps:.6f}", "-t", f"{frames / self.fps:.6f}", "-i", sound,
               "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", partial)
        os.replace(partial, out)
        return out

    def sections(self) -> list[Path]:
        """One video per section, for approval."""
        pictures, sound, made = self.pictures(), self.mix(), []
        folder = self.store.path / "out" / self.quality.name
        folder.mkdir(parents=True, exist_ok=True)
        for old in folder.glob("[0-9]*.mp4"):
            old.unlink()
        for number, section in enumerate(self.project.sections, 1):
            here = [i for i, p in enumerate(self.placed) if p.section.id == section.id]
            begin, frames = self.placed[here[0]].start, sum(self.placed[i].frames for i in here)
            made.append(self._finish(self._join([pictures[i] for i in here], ".mp4"), sound, folder / f"{number:02}.mp4", begin, frames))
        return made

    def whole(self, out: Path) -> Path:
        out.parent.mkdir(parents=True, exist_ok=True)
        return self._finish(self._join(self.pictures(), ".mp4"), self.mix(), out, 0, sum(p.frames for p in self.placed))
