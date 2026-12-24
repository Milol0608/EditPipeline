"""Reads a video written as plain text (see skeleton.txt) and turns it into a plan. No AI involved."""

from __future__ import annotations

import re

from .schema import Project
from .store import StoreError

HEAD = re.compile(r"^(\d{1,3})[.):]?\s+(.+?)\s*\|\s*(.+)$")
FIELD = re.compile(r"^([A-Za-z][A-Za-z0-9 ]{0,14}?)\s*:\s*(.*)$")
TOP = {"title", "about", "format", "shape", "length", "language", "look", "captions", "music", "footage"}
INSIDE = {"goal", "shot", "narration", "title", "sound", "leave out", "notes", "chapter", "kf1", "kf2", "kf3", "kf4"}
MOVES = {"still": "none", "none": "none", "push in": "push_in", "zoom in": "push_in", "pull out": "pull_out",
         "zoom out": "pull_out", "punch": "punch", "pan left": "pan_left", "pan right": "pan_right", "pan up": "pan_up",
         "pan down": "pan_down", "shake": "shake", "handheld": "handheld"}
LANGUAGES = {"english": "en", "en": "en", "spanish": "es-419", "español": "es-419", "es": "es-419", "es-419": "es-419"}


def _seconds(text: str, where: str) -> float:
    match = re.fullmatch(r"(?:about\s+)?(?:(\d+):(\d{1,2})|(\d+(?:\.\d+)?)\s*(s|sec|secs|seconds?|m|min|mins|minutes?)?)", text.strip().lower())
    if not match:
        raise StoreError(f"{where}: '{text}' isn't a length. Write 5s, 2 min or 1:30.")
    minutes, rest, number, unit = match.groups()
    value = int(minutes) * 60 + int(rest) if minutes else float(number) * (60 if (unit or "s").startswith("m") else 1)
    if value <= 0:
        raise StoreError(f"{where}: the length must be more than zero.")
    return value


def _choice(value: str, options: dict[str, str], where: str) -> str:
    found = options.get(value.strip().lower())
    if found is None:
        raise StoreError(f"{where}: '{value}' isn't one of {', '.join(options)}.")
    return found


def parse(text: str) -> tuple[dict, list[dict]]:
    top: dict[str, str] = {}
    sections: list[dict] = []
    last: list | None = None      # [holder, key], so a line without a label continues the one before
    for number, raw in enumerate(text.lstrip("\ufeff").splitlines(), 1):
        line, where = raw.strip(), f"Line {number}"
        if not line or line.startswith(("#", "```")):
            last = None
            continue
        head = HEAD.match(line)
        if head:
            sections.append({"title": head[2], "seconds": _seconds(head[3], where), "fields": []})
            last = None
            continue
        field = FIELD.match(line)
        name = field[1].strip().lower() if field else ""
        if sections and name in INSIDE:
            sections[-1]["fields"].append([name, field[2].strip(), where])
            last = [sections[-1]["fields"][-1], 1]
        elif not sections and name in TOP:
            top[name] = field[2].strip()
            last = [top, name]
        elif last:
            last[0][last[1]] = f"{last[0][last[1]]} {line}".strip()
        else:
            raise StoreError(f"{where}: can't read '{line[:60]}'. Sections look like '01 Hook | 3s'; "
                             f"labels are {', '.join(sorted(INSIDE if sections else TOP))}.")
    if not sections:
        raise StoreError("There are no sections. Each starts with a line such as '01 Hook | 3s'.")
    return top, sections


def _section(number: int, item: dict) -> dict:
    key, values = f"s{number:02}", {name: [v for n, v, _ in item["fields"] if n == name and v] for name in INSIDE}
    shots = []
    for name, value, where in item["fields"]:
        if name == "shot" and value:
            words, _, move = value.rpartition("|")
            shots.append((words.strip(), _choice(move, MOVES, where)) if words else (value, "none"))
    shots = shots or [(item["title"], "none")]
    pieces = []
    for words, move in shots:
        length = item["seconds"] / len(shots)
        parts = -(-length // 30)      # one shot can be at most 30 seconds
        pieces += [(words, move, length / parts)] * int(parts)
    made = [{"id": f"{key}h{n}", "generate": {"prompt": words, "seconds": round(length, 3)}, "camera_effect": {"move": move}}
            for n, (words, move, length) in enumerate(pieces, 1)]
    frames = []
    for slot in range(1, 5):
        near = shots[min((slot - 1) * len(shots) // 4, len(shots) - 1)][0]
        frames.append({"id": f"{key}k{slot}", "slot": slot, "origin": "drawn", "caption": (values[f"kf{slot}"] or [near])[0]})
    return {
        "id": key, "title": item["title"], "goal": " ".join(values["goal"]), "chapter": " ".join(values["chapter"]),
        "shots": made, "key_frames": frames, "leave_out": values["leave out"],
        "notes": " ".join(values["notes"] + [f"Sound: {s}" for s in values["sound"]]),
        "audio": {"narration": " ".join(values["narration"])},
        "titles": [{"id": f"{key}t{n}", "text": words, "start": 0, "seconds": round(min(3, item["seconds"]), 3)}
                   for n, words in enumerate(values["title"], 1)]}


def build(text: str, existing: Project | None = None) -> tuple[Project, str]:
    """The plan, and the footage folder if one was named. The folder stays out of the plan, which goes online."""
    top, sections = parse(text)
    get = lambda name, default: top.get(name) or default  # noqa: E731
    format = _choice(get("format", "short"), {k: k for k in ("short", "youtube", "documentary")}, "FORMAT")
    shape = _choice(get("shape", "vertical" if format == "short" else "wide"), {k: k for k in ("vertical", "wide", "square")}, "SHAPE")
    captions = _choice(get("captions", "none"), {k: k for k in ("none", "plain", "pop")}, "CAPTIONS")
    built = [_section(n, item) for n, item in enumerate(sections, 1)]
    total = sum(item["seconds"] for item in sections)
    data = existing.model_dump(mode="json") if existing else {}
    data |= {
        "title": get("title", "My video"), "brief": " ".join(filter(None, [top.get("about") and top["about"].rstrip(".") + ".", top.get("look") and f"Look: {top['look']}."])),
        "format": format, "shape": shape, "language": _choice(get("language", "english"), LANGUAGES, "LANGUAGE"),
        "target_seconds": _seconds(top["length"], "LENGTH") if top.get("length") else total,
        "captions": {"on": captions != "none", "style": "pop" if captions == "pop" else "plain"}, "sections": built,
        "music": [{"id": "m01", "from_section": built[0]["id"], "to_section": built[-1]["id"], "prompt": top["music"]}]
        if get("music", "none").lower() != "none" else []}
    return Project.model_validate(data), get("footage", "")
