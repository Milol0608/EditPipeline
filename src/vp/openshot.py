"""An OpenShot project the user can open and change, built through OpenShot's own command line (ADR-019).

Colour and framing are made with FFmpeg first. Trims, speed, zooms, transitions, titles and sound stay
editable in OpenShot. Changes made there never come back to the plan.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4

from . import ff, text
from .footage import locate
from .render import FINAL, Renderer, _look
from .schema import Project, Shot
from .store import Store, StoreError, write
from .timeline import picture, place, spans

LOWER, UPPER, OVER, WORDS, SOUND = (n * 1_000_000 for n in range(1, 6))
HANDLE = 1.0        # spare seconds kept on each side of a clip, so it can be made longer
MOST = 240          # OpenShot takes at most 256 commands at once
LIVE_MOVES = {"none", "push_in", "pull_out", "punch"}
FONT = "Arial"      # Arial Black and other separate heavy families export as plain Arial in OpenShot 4.3
PLACES = {"top": (0, -0.36), "middle": (0, 0), "bottom": (0, 0.34), "lower_left": (0, 0.3)}


def find() -> Path | None:
    names = [os.environ.get("OPENSHOT_CLI"), shutil.which("openshot-cli")]
    names += [Path(os.environ[v]) / "OpenShot Video Editor" / "openshot-cli.exe" for v in ("ProgramFiles", "ProgramFiles(x86)") if v in os.environ]
    return next((Path(n) for n in names if n and Path(n).is_file()), None)


class Session:
    """A hidden OpenShot of our own, so a window the user has open is never touched."""

    def __enter__(self) -> Session:
        self.cli, self.id = find(), None
        if not self.cli:
            raise StoreError("OpenShot 4.1 or newer isn't installed. Get it from https://www.openshot.org/download, "
                             "or set OPENSHOT_CLI to its openshot-cli file.")
        self.id = self.run("session", "start")["session_id"]
        return self

    def __exit__(self, *_) -> None:
        if self.id:
            try:
                self.run("session", "stop", "--discard")
            except StoreError:
                pass

    def run(self, *args, wait: int = 120):
        head = [str(self.cli), *(["--session", self.id] if self.id else []), "--timeout", str(wait)]
        try:
            done = subprocess.run([*head, *map(str, args)], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=wait + 60)
        except subprocess.TimeoutExpired as error:
            raise StoreError(f"OpenShot took too long: {' '.join(map(str, args[:2]))}.") from error
        try:
            reply = json.loads(done.stdout if done.returncode == 0 else done.stderr)
        except ValueError:
            reply = {}
        if done.returncode or not reply.get("ok"):
            why = reply.get("error", {}).get("message") or (done.stderr or done.stdout).strip()[-400:]
            raise StoreError(f"OpenShot refused '{' '.join(map(str, args[:2]))}': {why}")
        return reply["result"].get("data", reply["result"])


class Build:
    """Turns the plan into groups of OpenShot commands. Needs FFmpeg, but not OpenShot."""

    def __init__(self, store: Store, project: Project, media: Path):
        self.store, self.project, self.media, self.fps = store, project, media, project.fps
        plain = project.model_copy(deep=True)
        plain.captions.on = False
        for section in plain.sections:
            section.titles, section.overlays = [], []
            for shot in section.shots:
                shot.transition_in.kind = "cut"
        self.renderer = Renderer(store, plain, FINAL)
        self.files: set[Path] = set()
        self.groups: list[list[dict]] = []
        self.notes: list[str] = []
        media.mkdir(parents=True, exist_ok=True)

    def keep(self, file: Path) -> str:
        """OpenShot keeps pointing at its files, so they can't stay in the cache."""
        target = self.media / file.name
        if not target.exists():
            partial = target.with_name(f"{target.name}.{uuid4().hex[:8]}.part")
            shutil.copyfile(file, partial)
            os.replace(partial, target)
        self.files.add(target)
        return target.as_posix()

    # Small helpers for one group of commands. A `$file` is swapped for its id once it is imported.

    def group(self) -> None:
        self.groups.append([])

    def do(self, method: str, name: str | None = None, **params) -> None:
        self.groups[-1].append({"method": method, **({"as": name} if name else {}), "params": params})

    def key(self, name: str, prop: str, at: float, value: float, easing: str | None = None, effect: bool = False) -> None:
        self.do("effects.keyframe.set" if effect else "clip.keyframe.set", id={"$ref": f"{name}.id"}, property=prop, space="clip",
                unit="seconds", at=round(max(at, 0), 4), value=round(value, 5), **({"easing": easing} if easing else {}))

    def flash(self, name: str, seconds: float) -> None:
        self.do("effects.add", f"{name}w", clip_id={"$ref": f"{name}.id"}, type="Brightness")
        self.key(f"{name}w", "brightness", 0, 0.95, effect=True)
        self.key(f"{name}w", "brightness", seconds, 0, effect=True)

    # Picture

    def _live(self, shot: Shot) -> bool:
        asset_id = picture(shot)[0]
        return bool(asset_id and self.project.asset(asset_id).kind == "video" and shot.fit == "fill" and shot.ramp == "none"
                    and not (shot.reverse or shot.hold_end or shot.stabilise) and shot.camera_effect.move in LIVE_MOVES
                    and set(shot.fx) <= {"flash"})

    def _clip(self, position: int) -> tuple[str, float, float, float]:
        """The file for a shot, where the shot starts and ends in it, and how much spare there is after it."""
        item = self.renderer.placed[position]
        shot, length = item.shot, item.frames / self.fps
        if not self._live(shot):
            return self.keep(self.renderer.shot(position)), 0, length, 0
        asset_id, begin, end = picture(shot)
        asset, job = self.project.asset(asset_id), self.renderer._job()
        first, last = max(0, begin - HANDLE), min(asset.seconds or end, end + HANDLE * max(1, shot.speed))
        source, (w, h) = job._source(asset_id), (job.width, job.height)
        job._used.append(asset_id)
        chain = [f"scale={w}:{h}:force_original_aspect_ratio=increase:flags=lanczos",
                 f"crop={w}:{h}:(iw-ow)*{shot.focus_x}:(ih-oh)*{shot.focus_y}", *_look(shot.look, h), f"fps={self.fps}", "setsar=1", "format=yuv420p"]
        made = job._cached(".mp4", ["-ss", f"{first:.4f}", "-t", f"{last - first:.4f}", "-i", source, "-vf", ",".join(chain), "-an",
                                    "-c:v", "libx264", "-preset", "veryfast", "-crf", 17, "-g", self.fps // 2, "-threads", 4,
                                    "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709"])
        return self.keep(made), begin - first, end - first, max(0, last - end)

    def pictures(self) -> None:
        placed = place(self.project)
        with ThreadPoolExecutor(max(1, (os.cpu_count() or 4) // 4)) as pool:
            clips = list(pool.map(self._clip, range(len(placed))))
        fixed = [str(n + 1) for n, item in enumerate(placed) if picture(item.shot)[0] and not self._live(item.shot)]
        if fixed:
            self.notes.append(f"speed and trim are fixed on shots {', '.join(fixed)}, because OpenShot can't take their effects")
        layer = before_layer = LOWER
        for n, item in enumerate(placed):
            shot, live, name = item.shot, self._live(item.shot), f"c{n}"
            file, begin, end, spare = clips[n]
            speed = (end - begin) * self.fps / item.frames if live else 1
            after = placed[n + 1] if n + 1 < len(placed) else None
            under = 0.0                                                     # how long this shot plays on beneath the next
            if after and after.shot.transition_in.kind not in ("cut", "white"):
                under = min(after.shot.transition_in.seconds, (after.frames - 1) / self.fps, spare / speed)
                under = round(under * self.fps) / self.fps
            self.group()
            self.do("clip.add", name, file_id=f"${file}", layer=layer, position=item.start / self.fps, start=round(begin, 6),
                    end=round(end + under * speed, 6), volume=0)
            if abs(speed - 1) > 1e-3:
                self.do("clip.speed", id={"$ref": f"{name}.id"}, mode="forward", factor=round(speed, 6))
            length, busy = item.frames / self.fps, False
            kind = shot.transition_in.kind if n else "cut"
            into = min(shot.transition_in.seconds, length)
            if kind in ("dissolve", "black"):
                wait = into / 2 if kind == "black" else 0
                if layer > before_layer or wait:                            # this shot is on top, so it fades in
                    self.key(name, "alpha", 0, 0)
                    if wait:
                        self.key(name, "alpha", wait, 0)
                    self.key(name, "alpha", into, 1)
            elif kind == "white":
                self.flash(name, into)
            elif kind in ("whip", "slide"):
                self.key(name, "location_x", 0, 1)
                self.key(name, "location_x", into, 0, "ease-out-cubic")
                busy = True
            elif kind == "zoom":
                for prop in ("scale_x", "scale_y"):
                    self.key(name, prop, 0, 1.35)
                    self.key(name, prop, into, 1, "ease-out-cubic")
                busy = True
            move, much = shot.camera_effect.move, shot.camera_effect.amount
            if live and move != "none" and not busy:
                points = {"push_in": [(0, 1), (length, 1 + much)], "pull_out": [(0, 1 + much), (length, 1)],
                          "punch": [(0, 1), (length * 0.4, 1), (length * 0.4 + 4 / self.fps, 1 + much)]}[move]
                for k, (at, zoom) in enumerate(points):
                    ease = "ease-in-out-sine" if k else None
                    self.key(name, "scale_x", at, zoom, ease)
                    self.key(name, "scale_y", at, zoom, ease)
                    self.key(name, "location_x", at, (0.5 - shot.focus_x) * (zoom - 1), ease)
                    self.key(name, "location_y", at, (0.5 - shot.focus_y) * (zoom - 1), ease)
            if live and "flash" in shot.fx and kind != "white":
                self.flash(name, 0.16)
            if under:
                coming = after.shot.transition_in.kind
                if coming == "black" or (coming == "dissolve" and layer == UPPER):      # on top of the next, so it fades out
                    self.key(name, "alpha", length, 1)
                    self.key(name, "alpha", length + under / (2 if coming == "black" else 1), 0)
            before_layer = layer
            if under:                       # the two overlap, so they need different layers
                # Anything that moves in has to be on top
                layer = UPPER if layer == LOWER else (LOWER if after.shot.transition_in.kind in ("dissolve", "black") else UPPER)
            elif after and layer == UPPER:
                layer = LOWER

    # Words and sound

    def words(self) -> None:
        from .graphics import build
        bounds, r = spans(self.project), self.renderer
        for section in self.project.sections:
            begin, end = (f / self.fps for f in bounds[section.id])
            for o in section.overlays:
                seconds = min(o.seconds, end - begin - o.start)
                if seconds <= 0:
                    continue
                file = (build(self.store, o.graphic, o.seconds, r.width, r.height, self.fps, {"text": o.text, "x": o.x, "y": o.y, "solid": False})
                        if o.graphic else locate(self.store, o.asset_id))
                self.group()
                self.do("clip.add", f"o{o.id}", file_id=f"${self.keep(file)}", layer=OVER, position=round(begin + o.start, 4), start=0,
                        end=round(seconds, 4), volume=0)
            for t in section.titles:
                seconds = min(t.seconds, end - begin - t.start)
                if seconds <= 0:
                    continue
                name, (x, y) = f"t{t.id}", PLACES[t.position]
                lines = [line for line in t.text.splitlines() if line.strip()] or [""]
                longest = max(max(len(w) for w in line.split() or [""]) if len(line) > 16 else len(line) for line in lines)
                longest = max(longest, *(len(line) * 0.6 for line in lines))        # long lines wrap onto two
                size = int(min(r.height * 0.075, r.width * 0.86 / max(longest * 0.62, 1)))
                self.group()
                self.do("text.add", name, text=t.text, layer=WORDS, position=round(begin + t.start, 4), duration=round(seconds, 4), place="center",
                        font_family=FONT, font_bold=True, font_size=max(size, 24), color=t.colour, stroke="#101820", stroke_width=max(2, size // 24),
                        width=int(r.width * 0.92), alignment="left" if t.position == "lower_left" else "center")
                self.do("clip.set", id={"$ref": f"{name}.id"}, values={"location_x": x, "location_y": y})
                fade = min(0.2, seconds / 4)
                self.key(name, "alpha", 0, 0)
                self.key(name, "alpha", fade, 1)
                self.key(name, "alpha", seconds - fade, 1)
                self.key(name, "alpha", seconds - 1 / self.fps, 0)

    def _sound(self, name: str, file: Path, at: float, start: float, end: float, volume: float) -> None:
        self.group()
        self.do("clip.add", name, file_id=f"${self.keep(file)}", layer=SOUND, position=round(at, 4), start=round(start, 4),
                end=round(end, 4), volume=volume, audio_only=True)

    def sounds(self) -> None:
        bounds, project = spans(self.project), self.project
        for n, item in enumerate(self.renderer.placed):
            asset_id = item.shot.source.asset_id if item.shot.source else picture(item.shot)[0]
            if asset_id and item.section.audio.clip_audio and item.section.audio.clip_volume and project.asset(asset_id).has_audio:
                self._sound(f"a{n}", self.renderer.clip_sound(n), item.start / self.fps, 0, item.frames / self.fps, 1)
        talking = False
        for section in project.sections:
            begin, end = (f / self.fps for f in bounds[section.id])
            if section.audio.narration_asset_id:
                talking, spoken = True, project.asset(section.audio.narration_asset_id)
                self._sound(f"n{section.id}", locate(self.store, spoken.id), begin, 0, min(spoken.seconds, end - begin), 1)
        for cue in project.music:
            if not cue.asset_id:
                self.notes.append(f"music '{cue.prompt}' has no file yet")
                continue
            at, end = bounds[cue.from_section][0] / self.fps, bounds[cue.to_section][1] / self.fps
            length, offset, n = project.asset(cue.asset_id).seconds, cue.start, 0
            while at < end - 0.05 and length - offset > 0.05:
                piece = min(end - at, length - offset)
                self._sound(f"m{cue.id}x{n}", locate(self.store, cue.asset_id), at, offset, offset + piece, cue.volume)
                at, offset, n = at + piece, 0, n + 1
        if talking and project.music:
            self.notes.append("music doesn't dip under the voice in OpenShot; lower it there")

    def all(self) -> list[list[dict]]:
        self.pictures()
        self.words()
        self.sounds()
        if self.project.captions.on:
            captions = text.srt(self.store, self.project)
            if captions:
                write(self.store.path / "out" / "captions.srt", captions)
                self.notes.append("captions aren't on the timeline; they are in out/captions.srt")
        return self.groups


def batches(groups: list[list[dict]]) -> list[list[dict]]:
    """A name only lasts for one batch, so a clip and its settings always travel together."""
    found: list[list[dict]] = []
    for group in groups:
        if not found or len(found[-1]) + len(group) > MOST:
            found.append([])
        found[-1] += group
    return found


def _free(folder: Path, name: str, suffix: str) -> Path:
    """Never replace a project the user may have changed."""
    number, target = 2, folder / f"{name}{suffix}"
    while target.exists():
        target, number = folder / f"{name}-{number}{suffix}", number + 1
    return target


def make(store: Store, project: Project, export: bool = False) -> tuple[Path, Path | None, list[str]]:
    """Build the project, check its length, save it, and with `export` also make the video."""
    if not project.sections:
        raise StoreError("The plan has no sections yet.")
    if not find():
        Session().__enter__()       # explains how to get OpenShot, before any slow work
    folder = store.path / "out" / "openshot"
    build = Build(store, project, folder / "media")
    groups = build.all()
    if any(i.shot.generate and not i.shot.generate.asset_id and not i.shot.generate.graphic for i in build.renderer.placed):
        build.notes.append("shots that aren't made yet show a placeholder")
    target, video = _free(folder, f"{store.name}-{store.version():04}", ".osp"), None
    script = store.path / "cache" / "openshot.json"
    with Session() as shot:
        width, height = build.renderer.width, build.renderer.height
        shape = _ratio(width, height)
        shot.run("project", "profile", "set", "--json", json.dumps(
            {"width": width, "height": height, "display_ratio": {"num": shape[0], "den": shape[1]}, "fps": {"num": project.fps, "den": 1}}))
        ids = {}
        for file in sorted(build.files):
            ids["$" + file.as_posix()] = shot.run("file", "import", file)["id"]
        for batch in batches(groups):
            for command in batch:
                if command["method"] == "clip.add":
                    command["params"]["file_id"] = ids[command["params"]["file_id"]]
            write(script, json.dumps(batch))
            shot.run("edit", "apply", "--json", f"@{script}")
        length, wanted = shot.run("timeline", "overview")["duration"], sum(p.frames for p in build.renderer.placed) / project.fps
        if abs(length - wanted) > 1.5 / project.fps:
            build.notes.append(f"OpenShot's timeline is {length:.2f}s, but the plan is {wanted:.2f}s")
        shot.run("project", "save", target)
        if export:
            raw = store.path / "cache" / f"{target.stem}.openshot.mp4"
            raw.unlink(missing_ok=True)
            limit = max(600, int(wanted * 20))
            shot.run("export", "start", raw, "--preset", "builtin:format_mp4_x264", "--quality", "high", "--wait", "--wait-timeout", limit, wait=limit)
            video = _free(folder, target.stem, ".mp4")
            # Mixed clips can go over full volume, so bring it to the usual online loudness
            ff.run("-i", raw, "-c:v", "copy", "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-ar", 48000, "-c:a", "aac", "-b:a", "192k",
                   "-movflags", "+faststart", video)
            raw.unlink(missing_ok=True)
    return target, video, build.notes


def _ratio(width: int, height: int) -> tuple[int, int]:
    from math import gcd
    shared = gcd(width, height)
    return width // shared, height // shared


def show(target: Path) -> None:
    """Open the project in the normal OpenShot window."""
    cli = find()
    window = cli.with_name(re.sub("openshot-cli", "openshot-qt", cli.name))
    if not window.is_file():
        raise StoreError(f"Open {target} from OpenShot's File menu.")
    subprocess.Popen([str(window), str(target)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
