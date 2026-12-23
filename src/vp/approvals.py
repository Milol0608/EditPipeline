"""Section approvals. Each is tied to what was seen, so a later change cancels it."""

from __future__ import annotations

import hashlib
import json

from .schema import Project
from .store import Store, StoreError, write


def _mark(project: Project, section_id: str) -> str:
    index = next(i for i, s in enumerate(project.sections) if s.id == section_id)
    section = project.sections[index].model_dump(mode="json")
    before = project.sections[index - 1].shots[-1].model_dump(mode="json") if index else None
    joined = before if project.sections[index].shots[0].transition_in.kind != "cut" else None
    # Words that only explain the plan don't change the picture
    for key in ("goal", "notes", "leave_out", "chapter", "key_frames", "title"):
        section.pop(key)
    seen = [section, joined, project.captions.model_dump(mode="json"), project.shape, project.fps]
    return hashlib.sha256(json.dumps(seen, sort_keys=True).encode()).hexdigest()


def _read(store: Store) -> dict:
    file = store.path / "approvals.json"
    return json.loads(file.read_text(encoding="utf-8")) if file.exists() else {}


def approve(store: Store, project: Project, numbers: list[int]) -> None:
    found = _read(store)
    for number in numbers:
        if not 1 <= number <= len(project.sections):
            raise StoreError(f"There is no section {number:02}.")
        if not (store.path / "out" / "rough" / f"{number:02}.mp4").exists():
            raise StoreError("Make the rough cut first, so there is something to approve.")
    rough = store.path / "out" / "rough" / "version.txt"
    if not rough.exists() or rough.read_text().strip() != str(store.version()):
        raise StoreError("The plan changed after this rough cut. Run `vp rough` again and look before approving.")
    for number in numbers:
        section = project.sections[number - 1]
        found[section.id] = _mark(project, section.id)
    write(store.path / "approvals.json", json.dumps(found, indent=1) + "\n")


def approved(store: Store, project: Project) -> set[str]:
    found = _read(store)
    return {s.id for s in project.sections if found.get(s.id) == _mark(project, s.id)}
