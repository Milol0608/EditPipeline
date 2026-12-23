"""The `vp` command."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from pydantic import ValidationError

from .doctor import check
from .schema import Project
from .store import Store, StoreError, home


def _length(seconds: float) -> str:
    return f"{int(seconds // 60)}:{seconds % 60:04.1f}"


def _outline(project: Project) -> None:
    print(f"{project.title} | {project.format} | {project.language} | "
          f"{_length(project.seconds)} planned, {_length(project.target_seconds)} target")
    start = 0.0
    for number, section in enumerate(project.sections, 1):
        print(f"  {number:02} {_length(start)}-{_length(start + section.seconds)} {section.title}")
        start += section.seconds


def _changes(before: Project, after: Project) -> None:
    old = {s.id: s for s in before.sections}
    new = {s.id: s for s in after.sections}
    for section in after.sections:
        if section.id not in old:
            print(f"  added    {section.title}")
        elif section != old[section.id]:
            print(f"  changed  {section.title} ({_length(old[section.id].seconds)} -> {_length(section.seconds)})")
    for section in before.sections:
        if section.id not in new:
            print(f"  removed  {section.title}")
    if [i for i in old if i in new] != [i for i in new if i in old]:
        print("  reordered sections")
    for field in ("title", "brief", "format", "language", "target_seconds", "credits_cap", "assets"):
        if getattr(before, field) != getattr(after, field):
            print(f"  changed  {field}")
    print(f"  length   {_length(before.seconds)} -> {_length(after.seconds)}")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="vp", description="EditPipeline")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("doctor", help="check this computer")
    commands.add_parser("list", help="list projects")
    commands.add_parser("schema", help="print the plan format as JSON Schema")
    new = commands.add_parser("new", help="start a project")
    new.add_argument("name")
    new.add_argument("--title", required=True)
    new.add_argument("--brief-file", type=Path, required=True)
    new.add_argument("--format", choices=["short", "youtube", "documentary"], default="short")
    new.add_argument("--language", choices=["en", "es-419"], default="en")
    new.add_argument("--seconds", type=float)
    for name, text in {"show": "show the plan", "approve": "apply the suggested change",
                       "reject": "drop the suggested change", "undo": "go back one version"}.items():
        commands.add_parser(name, help=text).add_argument("name")
    propose = commands.add_parser("propose", help="suggest a new plan from a JSON file")
    propose.add_argument("name")
    propose.add_argument("file", type=Path)
    return parser


def _run(args: argparse.Namespace) -> int:
    if args.command == "doctor":
        results = check()
        for good, text in results:
            print(("ok       " if good else "PROBLEM  ") + text)
        print(f"projects {home()}")
        return 0 if all(good for good, _ in results) else 1
    if args.command == "list":
        for folder in sorted(home().glob("*/project.json")):
            print(folder.parent.name)
        return 0
    if args.command == "schema":
        import json
        print(json.dumps(Project.model_json_schema(), indent=1))
        return 0

    store = Store(args.name)
    if args.command == "new":
        brief = args.brief_file.read_text(encoding="utf-8").strip()
        store.create(args.title, brief, args.format, args.language, args.seconds)
        print(f"Created {store.path}")
    elif args.command == "show":
        _outline(store.load())
        print(f"  version {store.version()}" + (", a change is waiting for approval" if store.pending.exists() else ""))
    elif args.command == "propose":
        before, after = store.propose(args.file)
        print("Suggested change, not applied yet:")
        _changes(before, after)
    elif args.command == "approve":
        store.approve()
        print(f"Saved as version {store.version()}")
    elif args.command == "reject":
        store.reject()
        print("Suggestion dropped")
    elif args.command == "undo":
        store.undo()
        print(f"Restored as version {store.version()}")
    return 0


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    args = _parser().parse_args(argv)
    try:
        return _run(args)
    except StoreError as error:
        print(error, file=sys.stderr)
    except ValidationError as error:
        print("The plan has problems:", file=sys.stderr)
        for problem in error.errors():
            place = ".".join(str(p) for p in problem["loc"]) or "plan"
            print(f"  {place}: {problem['msg']}", file=sys.stderr)
    except OSError as error:
        print(f"File problem: {error}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
