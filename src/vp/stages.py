"""The steps of a project. The list and order live in pipeline.toml."""

from __future__ import annotations

import json
import re
import tomllib
from collections.abc import Callable
from dataclasses import dataclass, field
from importlib import import_module
from pathlib import Path

from . import paid
from .approvals import approved
from .routing import routes
from .schema import Project
from .store import Store, StoreError

CONFIG = Path(__file__).parents[2] / "pipeline.toml"


@dataclass(frozen=True)
class Context:
    store: Store
    project: Project
    higgsfield: bool = True
    notes: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Step:
    who: str     # run | claude | user
    what: str


Stage = Callable[[Context], Step | None]


def load() -> list[Stage]:
    found = []
    for name in tomllib.loads(CONFIG.read_text(encoding="utf-8"))["stages"]:
        module, _, function = name.partition(":")
        try:
            found.append(getattr(import_module(module), function))
        except (ImportError, AttributeError) as error:
            raise StoreError(f"pipeline.toml lists '{name}', which can't be loaded: {error}") from error
    return found


def next_step(context: Context) -> Step:
    for stage in load():
        step = stage(context)
        if step:
            return step
    return Step("user", "Everything is done.")


def pending(c: Context) -> Step | None:
    return Step("user", f"A change is waiting. Show it (`vp show {c.store.name}`), then approve or reject it.") if c.store.pending.exists() else None


def footage(c: Context) -> Step | None:
    if c.project.assets or c.project.sections:
        return None
    return Step("claude", f"Add the footage folder: `vp footage {c.store.name} <folder>`. With no footage, go straight to the plan.")


def analyse(c: Context) -> Step | None:
    todo = [a.id for a in c.project.assets if a.kind == "video" and not a.ai_made and a.seconds
            and not (c.store.path / "analysis" / f"{a.id}.json").exists()]
    return Step("run", f"vp analyse {c.store.name}") if todo and not c.project.sections else None


def plan(c: Context) -> Step | None:
    if c.project.sections:
        return None
    return Step("claude", f"Look at the contact sheets in {c.store.path / 'analysis'}, write the plan, and run `vp propose {c.store.name} <file>`.")


def diagram(c: Context) -> Step | None:
    file = c.store.path / "cache" / "view.json"
    if file.exists() and json.loads(file.read_text(encoding="utf-8"))["version"] == c.store.version():
        return None
    return Step("run", f"vp diagram {c.store.name}")


def make(c: Context) -> Step | None:
    unknown = [r for r, i in paid.requests(c.store).items() if i["status"] == "sent" and i["tool"] not in paid.UPLOADS]
    if unknown:
        return Step("claude", f"Find out what happened to {', '.join(unknown)} with read-only tools, then `vp paid done` or `vp paid failed`. Never resend.")
    todo = [i for i, r in routes(c.project, c.higgsfield).items() if not r.ready and r.tool == "higgsfield"]
    if not todo:
        return None
    return Step("claude", f"Shots {', '.join(todo)} need Higgsfield. Offer the free alternative first. Otherwise quote, "
                          f"`vp paid prepare {c.store.name}`, and show the user the price.")


def voice(c: Context) -> Step | None:
    todo = [s.title for s in c.project.sections if s.audio.narration and not s.audio.narration_asset_id]
    return Step("claude", f"{len(todo)} sections need narration. Ask which voice, then `vp voice {c.store.name}`.") if todo else None


def music(c: Context) -> Step | None:
    built_in = next((m for m in c.project.music if not m.asset_id and m.prompt.lower().startswith("built-in")), None)
    if built_in:
        bpm = re.search(r"\d+", built_in.prompt)
        return Step("run", f"vp score {c.store.name} --bpm {bpm[0] if bpm else 120}" + (" --build" if "build" in built_in.prompt.lower().split() else ""))
    todo = [m.id for m in c.project.music if not m.asset_id]
    return Step("claude", f"Music {', '.join(todo)} has no file. Ask for one, or quote generated music.") if todo else None


def _is_current(c: Context) -> bool:
    file = c.store.path / "out" / "rough" / "version.txt"
    return file.exists() and file.read_text().strip() == str(c.store.version())


def rough(c: Context) -> Step | None:
    waiting = {s.id for s in c.project.sections} - approved(c.store, c.project)
    return Step("run", f"vp rough {c.store.name}") if waiting and not _is_current(c) else None


def sections(c: Context) -> Step | None:
    done = approved(c.store, c.project)
    todo = [f"{n:02}" for n, s in enumerate(c.project.sections, 1) if s.id not in done]
    return Step("user", f"Watch sections {', '.join(todo)} in {c.store.path / 'out' / 'rough'}, then approve them or ask for changes.") if todo else None


def final(c: Context) -> Step | None:
    file = c.store.path / "out" / "final.json"
    if file.exists() and json.loads(file.read_text(encoding="utf-8"))["version"] == c.store.version():
        return None
    return Step("run", f"vp final {c.store.name}")
