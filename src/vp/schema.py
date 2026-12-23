"""The shape of project.json. See docs/plan.md, section 2."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

SCHEMA_VERSION = 1


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Effect(Model):
    name: str
    what: str = ""
    how: str = ""
    why: str = ""


class Source(Model):
    asset_id: str
    start: float = Field(ge=0)
    end: float

    @model_validator(mode="after")
    def _ordered(self) -> Source:
        if self.end <= self.start:
            raise ValueError("a clip must end after it starts")
        return self


class Generate(Model):
    prompt: str
    seconds: float = Field(gt=0)


class Shot(Model):
    id: str
    source: Source | None = None
    generate: Generate | None = None
    speed: float = Field(default=1.0, gt=0)
    camera: str = ""
    camera_effect: Effect | None = None
    effects: list[str] = []

    @model_validator(mode="after")
    def _one_origin(self) -> Shot:
        if (self.source is None) == (self.generate is None):
            raise ValueError("a shot needs either footage or a generate prompt, not both")
        return self

    @property
    def seconds(self) -> float:
        length = self.source.end - self.source.start if self.source else self.generate.seconds
        return length / self.speed


class KeyFrame(Model):
    id: str
    slot: Literal[1, 2, 3, 4]
    caption: str
    origin: Literal["footage", "drawn", "generated"]
    at: float | None = None
    image_asset_id: str | None = None


class Audio(Model):
    clip_audio: bool = True
    narration: str = ""
    narration_language: Literal["en", "es-419"] = "en"
    music: str = ""


class Section(Model):
    id: str
    title: str
    goal: str
    shots: list[Shot] = Field(min_length=1)
    key_frames: list[KeyFrame] = Field(min_length=4, max_length=4)
    leave_out: list[str] = []
    audio: Audio = Audio()

    @model_validator(mode="after")
    def _four_slots(self) -> Section:
        if sorted(k.slot for k in self.key_frames) != [1, 2, 3, 4]:
            raise ValueError("key frames must fill slots 1, 2, 3 and 4 once each")
        return self

    @property
    def seconds(self) -> float:
        return sum(s.seconds for s in self.shots)


class Asset(Model):
    id: str
    kind: Literal["video", "image", "audio"]
    name: str
    licence: Literal["own", "licensed", "generated", "unclear"] = "unclear"


class Project(Model):
    schema_version: Literal[1] = SCHEMA_VERSION
    title: str
    brief: str
    format: Literal["short", "youtube", "documentary"] = "short"
    language: Literal["en", "es-419"] = "en"
    target_seconds: float = Field(gt=0)
    credits_cap: float = Field(default=200, ge=0)
    assets: list[Asset] = []
    sections: list[Section] = []

    @model_validator(mode="after")
    def _references(self) -> Project:
        ids = [a.id for a in self.assets]
        for section in self.sections:
            ids.append(section.id)
            ids += [s.id for s in section.shots] + [k.id for k in section.key_frames]
        repeated = sorted({i for i in ids if ids.count(i) > 1})
        if repeated:
            raise ValueError(f"these ids are used more than once: {', '.join(repeated)}")
        known = {a.id for a in self.assets}
        for section in self.sections:
            used = [s.source.asset_id for s in section.shots if s.source]
            used += [k.image_asset_id for k in section.key_frames if k.image_asset_id]
            missing = sorted(set(used) - known)
            if missing:
                raise ValueError(f"section '{section.title}' uses unknown assets: {', '.join(missing)}")
        return self

    @property
    def seconds(self) -> float:
        return sum(s.seconds for s in self.sections)
