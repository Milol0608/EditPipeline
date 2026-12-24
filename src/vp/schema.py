"""The shape of project.json. See docs/plan.md, section 2."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

SCHEMA_VERSION = 1
Id = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{1,40}$")]
Unit = Annotated[float, Field(ge=0, le=1)]
Graphic = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]+\.html$")]
Colour = Annotated[str, StringConstraints(pattern=r"^#[0-9A-Fa-f]{6}$")]
SIZES = {"vertical": (1080, 1920), "wide": (1920, 1080), "square": (1080, 1080)}


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class CameraEffect(Model):
    """`move` is what gets rendered; the text explains it to people."""
    move: Literal["none", "push_in", "pull_out", "punch", "pan_left", "pan_right", "pan_up", "pan_down",
                  "shake", "handheld"] = "none"
    amount: float = Field(default=0.15, gt=0, le=0.6)
    name: str = ""
    what: str = ""
    how: str = ""
    why: str = ""


class Look(Model):
    warmth: float = Field(default=0, ge=-1, le=1)
    tint: float = Field(default=0, ge=-1, le=1)       # minus is greener, plus takes green out
    brightness: float = Field(default=0, ge=-1, le=1)
    contrast: float = Field(default=0, ge=-1, le=1)
    saturation: float = Field(default=0, ge=-1, le=1)
    blur: Unit = 0


class Transition(Model):
    kind: Literal["cut", "dissolve", "black", "white", "whip", "slide", "zoom"] = "cut"
    seconds: float = Field(default=0.4, gt=0, le=3)


class Source(Model):
    asset_id: Id
    start: float = Field(default=0, ge=0)
    end: float

    @model_validator(mode="after")
    def _ordered(self) -> Source:
        if self.end <= self.start:
            raise ValueError("a clip must end after it starts")
        return self


class Generate(Model):
    """A shot that doesn't exist yet. `asset_id` is filled in once it is made.

    `graphic` is only for plans older than ADR-018, which could draw scenes in code.
    """
    prompt: str
    graphic: Graphic | None = None
    seconds: float = Field(gt=0, le=30)
    asset_id: Id | None = None


class AiEdit(Model):
    """A change to what is in real footage. `asset_id` is filled in once it is made."""
    prompt: str
    asset_id: Id | None = None


class Shot(Model):
    id: Id
    source: Source | None = None
    generate: Generate | None = None
    ai_edit: AiEdit | None = None
    speed: float = Field(default=1, ge=0.1, le=20)
    ramp: Literal["none", "in", "out"] = "none"       # in: starts fast and settles, out: the opposite
    reverse: bool = False
    hold_end: float = Field(default=0, ge=0, le=30)
    stabilise: bool = False
    fit: Literal["fill", "blur"] = "fill"
    focus_x: Unit = 0.5
    focus_y: Unit = 0.5
    camera_id: Id | None = None
    camera_effect: CameraEffect = CameraEffect()
    look: Look = Look()
    transition_in: Transition = Transition()
    fx: list[Literal["glitch", "flash", "glow", "grain", "vignette"]] = []
    effects: list[str] = []
    manual: str = ""
    tool_reason: str = ""                             # why this shot goes to Higgsfield or to normal editing
    credits_quote: float = Field(default=0, ge=0)     # from an estimate tool, shown in the shot list

    @model_validator(mode="after")
    def _one_origin(self) -> Shot:
        if (self.source is None) == (self.generate is None):
            raise ValueError("a shot needs either footage or a generate prompt, not both")
        if self.ai_edit and not self.source:
            raise ValueError("only a shot made from footage can have an AI edit")
        return self

    @property
    def seconds(self) -> float:
        length = self.source.end - self.source.start if self.source else self.generate.seconds
        return length / self.speed + self.hold_end


class KeyFrame(Model):
    """Footage frames use a video asset and a time; drawn and generated ones use an image asset."""
    id: Id
    slot: Literal[1, 2, 3, 4]
    caption: str
    origin: Literal["footage", "drawn", "generated"]
    asset_id: Id | None = None
    at: float = Field(default=0, ge=0)


class Audio(Model):
    clip_audio: bool = True
    clip_volume: float = Field(default=1, ge=0, le=4)
    narration: str = ""
    narration_asset_id: Id | None = None


class Title(Model):
    id: Id
    text: str
    start: float = Field(default=0, ge=0)
    seconds: float = Field(default=2.5, gt=0)
    position: Literal["top", "middle", "bottom", "lower_left"] = "middle"
    colour: Colour = "#FFFFFF"


class Overlay(Model):
    """A picture or transparent clip over the shot. A graphic is rendered from an HTML file in `media`."""
    id: Id
    start: float = Field(default=0, ge=0)
    seconds: float = Field(gt=0, le=60)
    asset_id: Id | None = None
    graphic: Graphic | None = None
    text: str = ""                                    # handed to the graphic, with the point it refers to
    x: Unit = 0.5
    y: Unit = 0.5

    @model_validator(mode="after")
    def _one_kind(self) -> Overlay:
        if (self.asset_id is None) == (self.graphic is None):
            raise ValueError("an overlay needs either an asset or a graphic, not both")
        return self


class Camera(Model):
    id: Id
    label: str
    x: Unit
    y: Unit


class Landmark(Model):
    label: str
    x: Unit
    y: Unit


class CameraPlan(Model):
    cameras: list[Camera] = []
    landmarks: list[Landmark] = []


class Section(Model):
    id: Id
    title: str
    goal: str
    chapter: str = ""
    shots: list[Shot] = Field(min_length=1)
    key_frames: list[KeyFrame] = Field(min_length=4, max_length=4)
    leave_out: list[str] = []
    notes: str = ""
    audio: Audio = Audio()
    titles: list[Title] = []
    overlays: list[Overlay] = []

    @model_validator(mode="after")
    def _fits(self) -> Section:
        if sorted(k.slot for k in self.key_frames) != [1, 2, 3, 4]:
            raise ValueError("key frames must fill slots 1, 2, 3 and 4 once each")
        for item in [*self.titles, *self.overlays]:
            if item.start >= self.seconds:
                raise ValueError(f"'{item.id}' starts after section '{self.title}' ends")
        return self

    @property
    def seconds(self) -> float:
        return sum(s.seconds for s in self.shots)


class Music(Model):
    """Plays from the start of one section to the end of another."""
    id: Id
    from_section: Id
    to_section: Id
    asset_id: Id | None = None
    prompt: str = ""
    volume: float = Field(default=0.35, ge=0, le=2)
    start: float = Field(default=0, ge=0)


class Captions(Model):
    on: bool = False
    style: Literal["plain", "pop"] = "plain"
    colour: Colour = "#FFD84A"


class Asset(Model):
    id: Id
    kind: Literal["video", "image", "audio"]
    name: str
    seconds: float = Field(default=0, ge=0)
    width: int = 0
    height: int = 0
    fps: float = 0
    has_audio: bool = False
    ai_made: bool = False
    code_made: bool = False           # effects written in code before ADR-018; new plans never use this
    licence: Literal["own", "licensed", "generated", "unclear"] = "unclear"
    licence_note: str = ""


class Project(Model):
    schema_version: Literal[1] = SCHEMA_VERSION
    title: str
    brief: str
    format: Literal["short", "youtube", "documentary"] = "short"
    shape: Literal["vertical", "wide", "square"] = "vertical"
    fps: Literal[24, 25, 30, 50, 60] = 30
    language: Literal["en", "es-419"] = "en"
    target_seconds: float = Field(gt=0)
    credits_cap: float = Field(default=200, ge=0)
    captions: Captions = Captions()
    camera_plan: CameraPlan = CameraPlan()
    assets: list[Asset] = []
    sections: list[Section] = []
    music: list[Music] = []

    @model_validator(mode="after")
    def _references(self) -> Project:
        ids = [a.id for a in self.assets] + [c.id for c in self.camera_plan.cameras] + [m.id for m in self.music]
        for section in self.sections:
            ids.append(section.id)
            ids += [x.id for x in [*section.shots, *section.key_frames, *section.titles, *section.overlays]]
        seen: set[str] = set()
        repeated = {i for i in ids if i in seen or seen.add(i)}
        if repeated:
            raise ValueError(f"these ids are used more than once: {', '.join(sorted(repeated))}")

        assets = {a.id: a for a in self.assets}

        def need(asset_id: str | None, where: str, *kinds: str) -> None:
            if asset_id is None:
                return
            if asset_id not in assets:
                raise ValueError(f"{where} uses unknown asset '{asset_id}'")
            if assets[asset_id].kind not in kinds:
                raise ValueError(f"{where} can't use '{asset_id}', which is {assets[asset_id].kind}")

        cameras = {c.id for c in self.camera_plan.cameras}
        for section in self.sections:
            where = f"section '{section.title}'"
            for shot in section.shots:
                for part in (shot.source, shot.generate, shot.ai_edit):
                    need(part.asset_id if part else None, where, "video", "image")
                if shot.source and assets[shot.source.asset_id].kind == "video":
                    length = assets[shot.source.asset_id].seconds
                    if length and shot.source.end > length + 0.1:
                        raise ValueError(f"{where}: shot '{shot.id}' ends at {shot.source.end:g}s "
                                         f"but the clip is {length:.2f}s long")
                if shot.camera_id and shot.camera_id not in cameras:
                    raise ValueError(f"{where} uses unknown camera '{shot.camera_id}'")
            for frame in section.key_frames:
                need(frame.asset_id, where, *(["video", "image"] if frame.origin == "footage" else ["image"]))
            for overlay in section.overlays:
                need(overlay.asset_id, where, "video", "image")
            need(section.audio.narration_asset_id, where, "audio")
        order = [s.id for s in self.sections]
        for cue in self.music:
            need(cue.asset_id, "music", "audio", "video")
            if cue.from_section not in order or cue.to_section not in order:
                raise ValueError(f"music '{cue.id}' points to a section that doesn't exist")
            if order.index(cue.from_section) > order.index(cue.to_section):
                raise ValueError(f"music '{cue.id}' ends before it starts")
        return self

    @property
    def seconds(self) -> float:
        return sum(s.seconds for s in self.sections)

    def asset(self, asset_id: str) -> Asset:
        return next(a for a in self.assets if a.id == asset_id)
