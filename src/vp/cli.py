"""The `vp` command."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from pydantic import ValidationError

from . import approvals, checks, diagram, export, footage, openshot, ops, paid, skeleton, stages, text, voice
from .doctor import check
from .ff import MediaError
from .render import FINAL, ROUGH, Renderer
from .routing import routes
from .schema import Music, Project
from .store import Store, StoreError, home, write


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
    for field in ("title", "brief", "format", "language", "target_seconds", "credits_cap", "assets", "shape", "fps", "captions", "camera_plan", "music"):
        if getattr(before, field) != getattr(after, field):
            print(f"  changed  {field}")
    print(f"  length   {_length(before.seconds)} -> {_length(after.seconds)}")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="vp", description="EditPipeline")
    commands = parser.add_subparsers(dest="command", required=True)

    def add(name: str, help: str, project: bool = True, to=commands) -> argparse.ArgumentParser:
        made = to.add_parser(name, help=help)
        if project:
            made.add_argument("name", help="project name")
        return made

    add("doctor", "check this computer", False)
    add("list", "list projects", False)
    add("schema", "print the plan format as JSON Schema", False)
    add("voice-setup", "download the free voice, about 354 MB", False)

    new = add("new", "start a project")
    new.add_argument("--title", required=True)
    new.add_argument("--brief-file", type=Path, required=True)
    new.add_argument("--format", choices=["short", "youtube", "documentary"], default="short")
    new.add_argument("--shape", choices=["vertical", "wide", "square"])
    new.add_argument("--language", choices=["en", "es-419"], default="en")
    new.add_argument("--seconds", type=float)

    add("skeleton", "make a plan from a filled-in skeleton.txt").add_argument("file", type=Path)
    add("next", "say what to do next").add_argument("--no-higgsfield", action="store_true")
    show = add("show", "show the plan")
    show.add_argument("--json", action="store_true", help="print the whole plan")
    show.add_argument("--section", type=int, help="print one section as JSON")
    for name, help in {"approve": "apply the suggested change", "reject": "drop the suggested change",
                       "undo": "go back one version", "analyse": "look at the footage",
                       "sheet": "write the edit sheet", "routes": "show which tool makes each shot"}.items():
        add(name, help)
    add("propose", "suggest a whole new plan from a JSON file").add_argument("file", type=Path)
    add("suggest", "suggest small changes from a JSON list, see ops.py").add_argument("file", type=Path)

    for name, help in {"footage": "add a folder or file, leaving it where it is", "import": "copy one file into the project"}.items():
        media = add(name, help)
        media.add_argument("path", type=Path)
        media.add_argument("--licence", choices=["own", "licensed", "generated", "unclear"], default="own" if name == "footage" else "unclear")
        media.add_argument("--note", default="", help="where it came from and its terms")

    words = add("transcribe", "turn speech into timed words (first run downloads a model)")
    words.add_argument("asset")
    words.add_argument("--model", default="small")
    speak = add("voice", "record narration on this computer")
    speak.add_argument("--engine", choices=["kokoro", "windows"], default="kokoro")
    speak.add_argument("--voice")
    speak.add_argument("--section", type=int, action="append", default=[], help="redo this section")

    page = add("diagram", "build the clickable diagram")
    page.add_argument("--previews", action="store_true", help="include rough-cut videos; publishing uploads them")
    page.add_argument("--waiting", action="store_true", help="show the suggested change instead of the approved plan")
    add("published", "remember where the diagram was published").add_argument("slug")

    tune = add("score", "make original music on this computer, timed to the sections")
    tune.add_argument("--bpm", type=int, default=120)
    tune.add_argument("--build", action="store_true", help="tension that keeps rising, then a drop on the section before last")

    add("rough", "make the rough cut, one file per section")
    good = add("approve-section", "approve rough-cut sections")
    good.add_argument("numbers", type=int, nargs="+")
    final = add("final", "render the finished video and check it")
    final.add_argument("--shape", choices=["vertical", "wide", "square"], action="append")
    hand = add("openshot", "make an OpenShot project you can open and change")
    hand.add_argument("--export", action="store_true", help="also make the video with OpenShot")
    hand.add_argument("--open", action="store_true", help="open the project in OpenShot afterwards")
    add("capcut", "write a CapCut project").add_argument("--send", action="store_true", help="add it to CapCut, which must be closed")

    money = commands.add_parser("paid", help="paid requests and uploads").add_subparsers(dest="paid", required=True)
    ask = add("prepare", "record a quoted request; sends nothing", to=money)
    ask.add_argument("--tool", required=True, help="the exact Higgsfield tool name, such as generate_video")
    ask.add_argument("--arguments", type=Path, required=True, help="JSON file with the exact arguments")
    ask.add_argument("--credits", type=float, required=True, help="the quoted price")
    ask.add_argument("--what", required=True, help="one plain sentence for the user")
    ask.add_argument("--shot", help="the shot this is for")
    add("approve", "approve requests, only after the user says yes", to=money).add_argument("requests", nargs="+")
    add("list", "show requests and spending", to=money)
    add("cancel", "drop a request that wasn't sent", to=money).add_argument("request")
    done = add("done", "record a finished request", to=money)
    done.add_argument("request")
    done.add_argument("--credits", type=float, required=True, help="what it really cost")
    done.add_argument("--file", type=Path, help="the downloaded result")
    failed = add("failed", "record a request the provider confirms failed", to=money)
    failed.add_argument("request")
    failed.add_argument("--credits", type=float, required=True, help="what it cost anyway, often 0")
    return parser


def _paid(args: argparse.Namespace, store: Store, project: Project) -> int:
    if args.paid == "prepare":
        arguments = json.loads(args.arguments.read_text(encoding="utf-8"))
        if not isinstance(arguments, dict):
            raise StoreError("The arguments file must hold one JSON object.")
        request = paid.prepare(store, project, args.tool, arguments, args.credits, args.what, args.shot)
        print(f"Prepared {request}. Nothing has been sent.")
    elif args.paid == "approve":
        paid.approve(store, project, args.requests)
        print("Approved. Each can be sent once, exactly as prepared.")
    elif args.paid == "cancel":
        paid.cancel(store, args.request)
    elif args.paid == "failed":
        paid.fail(store, args.request, args.credits)
    elif args.paid == "done":
        if args.file and not footage.kind(args.file):
            raise StoreError(f"{args.file.name} isn't a video, image or audio file this can use")
        if args.file and not args.file.exists():
            raise StoreError(f"There is no file at {args.file}")
        item = paid.finish(store, args.request, args.credits)
        if args.file:
            asset = footage.take(store, project, args.file, "unclear" if footage.kind(args.file) == "audio" else "generated",
                                 f"Higgsfield {item['tool']}, request {args.request}", ai_made=True)
            for section in project.sections:
                for shot in section.shots:
                    if shot.id == item["shot"] and (shot.generate or shot.ai_edit):
                        (shot.generate or shot.ai_edit).asset_id = asset.id
            store.save(project, "made")
            print(f"Added {asset.id}" + (f" to shot {item['shot']}" if item["shot"] else ""))
    for request, item in paid.requests(store).items():
        cost = f"{item['actual']:g} of {item['credits']:g} quoted" if item["actual"] is not None else f"{item['credits']:g}"
        print(f"  {request}  {item['status']:<9} {cost} credits  {item['what']}")
    settled, reserved = paid.spent(store)
    print(f"  spent {settled:g}, reserved {reserved:g}, cap {project.credits_cap:g}")
    return 0


def _final(args: argparse.Namespace, store: Store, project: Project) -> int:
    waiting = {s.id for s in project.sections} - approvals.approved(store, project)
    if waiting:
        names = ", ".join(f"{n:02}" for n, s in enumerate(project.sections, 1) if s.id in waiting)
        raise StoreError(f"These sections aren't approved yet: {names}")
    stop, note = checks.plan_problems(project)
    if stop:
        raise StoreError("Not ready for the final:\n  " + "\n  ".join(stop))
    files = []
    for shape in args.shape or [project.shape]:
        file = Renderer(store, project, FINAL, shape).whole(store.path / "out" / f"{store.name}-{shape}.mp4")
        more_stop, more_note = checks.file_problems(project, file, shape)
        stop += [f"{shape}: {x}" for x in more_stop]
        note += [f"{shape}: {x}" for x in more_note]
        files.append(str(file))
    export.sheet(store, project)
    if project.captions.on:
        write(store.path / "out" / "captions.srt", text.srt(store, project))
    for line in files:
        print(line)
    for line in stop:
        print(f"PROBLEM  {line}")
    for line in note:
        print(f"note     {line}")
    if stop:
        return 1
    write(store.path / "out" / "final.json", json.dumps({"version": store.version(), "files": files, "notes": note}, indent=1) + "\n")
    print("Ready for the user to watch and approve.")
    return 0


def _run(args: argparse.Namespace) -> int:
    if args.command == "doctor":
        results = check()
        for good, message in results:
            print(("ok       " if good else "PROBLEM  ") + message)
        print(f"projects {home()}")
        return 0 if all(good for good, _ in results) else 1
    if args.command == "list":
        for folder in sorted(home().glob("*/project.json")):
            print(folder.parent.name)
        return 0
    if args.command == "schema":
        print(json.dumps(Project.model_json_schema(), indent=1))
        return 0
    if args.command == "voice-setup":
        voice.download()
        return 0

    store = Store(args.name)
    if args.command == "new":
        brief = args.brief_file.read_text(encoding="utf-8").strip()
        store.create(args.title, brief, args.format, args.language, args.seconds, args.shape)
        print(f"Created {store.path}")
        return 0

    if args.command == "skeleton":
        words = args.file.read_text(encoding="utf-8-sig")
        old, folder = store.current.exists(), skeleton.footage_folder(words)
        if not old and folder:      # clips named in the skeleton have to be known before it can be read
            if not Path(folder).is_dir():
                raise StoreError(f"The FOOTAGE folder doesn't exist: {folder}")
            store.create("New", "", "short", "en", None)
            footage.add_folder(store, Path(folder))
        existing = store.load() if store.current.exists() else None
        plan, _ = skeleton.build(words, existing)
        if old:
            print("Suggested change, not applied yet. It replaces every section, including any footage placed in them:")
            _changes(*store.suggest(plan))
        else:
            if not existing:
                store.create(plan.title, plan.brief, plan.format, plan.language, plan.target_seconds, plan.shape)
            store.save(plan, "from skeleton")
            _outline(plan)
        return 0

    project = store.load()
    if args.command == "next":
        step = stages.next_step(stages.Context(store, project, not args.no_higgsfield))
        print(f"{step.who}: {step.what}")
    elif args.command == "show":
        if args.json:
            print(project.model_dump_json(indent=1))
        elif args.section:
            if not 1 <= args.section <= len(project.sections):
                raise StoreError(f"There is no section {args.section:02}.")
            print(project.sections[args.section - 1].model_dump_json(indent=1))
        else:
            _outline(project)
            print(f"  version {store.version()}")
            if store.pending.exists():
                print("Waiting for approval:")
                _changes(project, store.waiting())
    elif args.command in ("propose", "suggest"):
        if args.command == "propose":
            before, after = store.propose(args.file)
        else:
            before, after = store.suggest(ops.apply(project, json.loads(args.file.read_text(encoding="utf-8"))))
        print("Suggested change, not applied yet:")
        _changes(before, after)
        for line in checks.plan_problems(after)[1]:
            print(f"  note     {line}")
    elif args.command == "approve":
        store.approve()
        print(f"Saved as version {store.version()}")
    elif args.command == "reject":
        store.reject()
        print("Suggestion dropped")
    elif args.command == "undo":
        store.undo()
        print(f"Restored as version {store.version()}")
    elif args.command == "footage":
        added, skipped = footage.add_folder(store, args.path, args.licence, args.note)
        for asset in added:
            print(f"  {asset.id}  {asset.kind}  {asset.seconds:7.1f}s  {asset.width}x{asset.height}  {asset.name}")
        for line in skipped:
            print(f"  skipped: {line}")
        print(f"{len(added)} added")
    elif args.command == "import":
        asset = footage.take(store, project, args.path, args.licence, args.note)
        store.save(project, "media added")
        print(f"Added {asset.id}: {asset.name}")
    elif args.command == "analyse":
        for clip in footage.analyse(store):
            print(json.dumps(clip, ensure_ascii=False))
    elif args.command == "transcribe":
        if args.asset not in {a.id for a in project.assets}:
            raise StoreError(f"There is no asset '{args.asset}'.")
        words = voice.transcribe(store, project, args.asset, args.model)
        for group in text.lines([(w["start"], w["end"], w["text"]) for w in words], 90):
            print(f"  {group[0][0]:7.2f}  {' '.join(w[2] for w in group)}")
    elif args.command == "voice":
        only = [project.sections[n - 1].id for n in args.section if 1 <= n <= len(project.sections)]
        made = voice.narrate(store, project, args.engine, args.voice, only)
        if made:
            store.save(project, "narration recorded")
        print("\n".join(made) or "No section needs narration.")
    elif args.command == "routes":
        for shot, chosen in routes(project).items():
            print(f"  {shot:<10} {chosen.tool:<11} {'ready' if chosen.ready else 'TO MAKE':<8} {chosen.reason}"
                  + (f" (or: {chosen.fallback})" if chosen.fallback else ""))
    elif args.command == "diagram":
        folder, changed, removed = diagram.build(store, project := store.waiting() if args.waiting else project, args.previews, args.waiting)
        link = store.path / "artifact.json"
        print(f"Built {folder}")
        print(f"Published as {json.loads(link.read_text(encoding='utf-8'))['slug']}" if link.exists() else "Not published yet")
        print("Changed: " + (" ".join(changed) or "nothing"))
        if removed:
            print("No longer used: " + " ".join(removed))
        if any(k.asset_id for s in project.sections for k in s.key_frames):
            print(f"Look at this before publishing: {diagram.contact_sheet(store, project)}")
    elif args.command == "published":
        diagram.published(store, args.slug)
    elif args.command == "score":
        from .score import compose
        asset = footage.take(store, project, compose(store, project, args.bpm, args.build), "own", f"Made by vp score at {args.bpm} bpm")
        first, last = project.sections[0].id, project.sections[-1].id
        keep = [m for m in project.music if m.asset_id and not project.asset(m.asset_id).licence_note.startswith("Made by vp score")]
        project.music = [*keep, Music(id=f"score{store.version() + 1}", from_section=first, to_section=last, asset_id=asset.id, volume=0.8)]
        store.save(project, "music made")
        print(f"Added {asset.id} as the music")
    elif args.command == "rough":
        for file in Renderer(store, project, ROUGH).sections():
            print(file)
        write(store.path / "out" / "rough" / "version.txt", f"{store.version()}\n")
        for line in checks.plan_problems(project)[0]:
            print(f"still to do: {line}")
    elif args.command == "approve-section":
        approvals.approve(store, project, args.numbers)
        print(f"{len(approvals.approved(store, project))} of {len(project.sections)} sections approved")
    elif args.command == "final":
        return _final(args, store, project)
    elif args.command == "sheet":
        print("\n".join(map(str, export.sheet(store, project))))
    elif args.command == "openshot":
        target, video, notes = openshot.make(store, project, args.export)
        print(f"OpenShot project: {target}" + (f"\nVideo: {video}" if video else ""))
        for line in notes:
            print(f"note     {line}")
        if args.open:
            openshot.show(target)
    elif args.command == "capcut":
        print(export.capcut(store, project, args.send))
    elif args.command == "paid":
        return _paid(args, store, project)
    return 0


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    args = _parser().parse_args(argv)
    try:
        return _run(args)
    except (StoreError, MediaError, ops.OutdatedError) as error:
        print(error, file=sys.stderr)
    except ValidationError as error:
        print("The plan has problems:", file=sys.stderr)
        for problem in error.errors():
            place = ".".join(str(p) for p in problem["loc"]) or "plan"
            print(f"  {place}: {problem['msg']}", file=sys.stderr)
    except (json.JSONDecodeError, KeyError, ValueError) as error:
        print(f"Can't use that: {error}", file=sys.stderr)
    except OSError as error:
        print(f"File problem: {error}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
