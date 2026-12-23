"""Project folders on disk: create, suggest, approve, undo."""

from __future__ import annotations

import json
import os
import re
from datetime import UTC, datetime
from pathlib import Path

from .schema import Project

DEFAULT_SECONDS = {"short": 45, "youtube": 900, "documentary": 2700}


class StoreError(Exception):
    """Something the user can fix; the message is shown as it is."""


def home() -> Path:
    custom = os.environ.get("EDITPIPELINE_HOME")
    return Path(custom) if custom else Path.home() / "Videos" / "EditPipeline"


def write(path: Path, text: str) -> None:
    """Write beside the target, then rename, so a crash leaves no half file."""
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(text, encoding="utf-8", newline="\n")
    os.replace(temporary, path)


def _dump(project: Project) -> str:
    return project.model_dump_json(indent=2) + "\n"


class Store:
    def __init__(self, name: str):
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", name):
            raise StoreError("Project names use lowercase letters, numbers and dashes.")
        self.name = name
        self.path = home() / name
        self.current = self.path / "project.json"
        self.pending = self.path / "pending.json"

    def create(self, title: str, brief: str, format: str, language: str, seconds: float | None,
               shape: str | None = None) -> Project:
        if self.path.exists():
            raise StoreError(f"A project named '{self.name}' already exists at {self.path}")
        project = Project(title=title, brief=brief, format=format, language=language,
                          shape=shape or ("vertical" if format == "short" else "wide"),
                          target_seconds=seconds or DEFAULT_SECONDS[format])
        for folder in ("versions", "media", "cache", "out", "analysis"):
            (self.path / folder).mkdir(parents=True)
        self.save(project, "created")
        return project

    def load(self) -> Project:
        if not self.current.exists():
            raise StoreError(f"No project named '{self.name}' in {home()}")
        return Project.model_validate_json(self.current.read_text(encoding="utf-8"))

    def versions(self) -> list[Path]:
        return sorted((self.path / "versions").glob("[0-9]*.json"))

    def version(self) -> int:
        return int(self.versions()[-1].stem)

    def propose(self, file: Path) -> tuple[Project, Project]:
        return self.suggest(Project.model_validate_json(file.read_text(encoding="utf-8")))

    def suggest(self, after: Project) -> tuple[Project, Project]:
        before = self.load()
        write(self.pending, json.dumps(
            {"base_version": self.version(), "project": after.model_dump(mode="json")}, indent=2) + "\n")
        return before, after

    def waiting(self) -> Project:
        return Project.model_validate(self._pending()["project"])

    def approve(self) -> Project:
        data = self._pending()
        if data["base_version"] != self.version():
            raise StoreError("The plan changed after this suggestion was made. Suggest it again.")
        project = Project.model_validate(data["project"])
        self.save(project, "approved")
        self.pending.unlink()
        return project

    def reject(self) -> None:
        self._pending()
        self.record("rejected", self.version())
        self.pending.unlink()

    def undo(self) -> Project:
        """Bring back the version before the current one, as a new version."""
        source = self.version()
        restored_from = {e["version"]: e["restored"] for e in self.log() if e["action"] == "undone"}
        while source in restored_from:
            source = restored_from[source]
        if source <= 1:
            raise StoreError("There is nothing earlier to go back to.")
        earlier = self.path / "versions" / f"{source - 1:04}.json"
        project = Project.model_validate_json(earlier.read_text(encoding="utf-8"))
        self.save(project, "undone", restored=source - 1)
        return project

    def log(self) -> list[dict]:
        file = self.path / "changes.jsonl"
        return [json.loads(line) for line in file.read_text(encoding="utf-8").splitlines()] if file.exists() else []

    def _pending(self) -> dict:
        if not self.pending.exists():
            raise StoreError("There is no suggested change waiting.")
        return json.loads(self.pending.read_text(encoding="utf-8"))

    def save(self, project: Project, action: str, **extra) -> None:
        number = self.version() + 1 if self.versions() else 1
        write(self.path / "versions" / f"{number:04}.json", _dump(project))
        self.record(action, number, **extra)
        write(self.current, _dump(project))

    def record(self, action: str, version: int, **extra) -> None:
        entry = {"at": datetime.now(UTC).isoformat(timespec="seconds"), "action": action, "version": version, **extra}
        with (self.path / "changes.jsonl").open("a", encoding="utf-8", newline="\n") as file:
            file.write(json.dumps(entry) + "\n")
