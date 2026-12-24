"""Reads a video written as plain text (see skeleton.txt) and turns it into a plan. No AI involved."""

from __future__ import annotations

import re

from .schema import Project
from .store import StoreError

HEAD = re.compile(r"^(\d{1,3})[.):]?\s+(.+?)\s*\|\s*(.+)$")
FIELD = re.compile(r"^([A-Za-z][A-Za-z0-9 ]{0,14}?)\s*:\s*(.*)$")
TOP = {"title", "about", "format", "shape", "length", "language", "look", "captions", "music", "footage"}
INSIDE = {"goal", "shot", "change", "why", "callout", "graphic", "narration", "title", "sound", "leave out", "notes", "chapter", "kf1", "kf2", "kf3", "kf4"}
MOVES = {"still": "none", "none": "none", "push in": "push_in", "zoom in": "push_in", "pull out": "pull_out",
         "zoom out": "pull_out", "punch": "punch", "pan left": "pan_left", "pan right": "pan_right", "pan up": "pan_up",
         "pan down": "pan_down", "shake": "shake", "handheld": "handheld"}
FX = {k: k for k in ("glitch", "flash", "glow", "grain", "vignette")}
RAMPS = {"ramp in": "in", "ramp out": "out"}
JOINS = {"dissolve": "dissolve", "fade black": "black", "fade white": "white", "whip": "whip", "slide": "slide", "zoom": "zoom"}
CLIP = re.compile(r"^\[\s*(.+?)\s+([\d:.]+)\s*-\s*([\d:.]+)(?:\s+x([\d.]+))?(?:\s+at\s+(\d+),\s*(\d+))?\s*\]\s*(.*)$")
HIGGSFIELD = re.compile(r"^\[\s*higgsfield\s+([\d.]+)s?\s*\]\s*(.+)$", re.I)
SPAN = re.compile(r"^([\d:.]+)\s*-\s*([\d:.]+)(?:\s+at\s+(\d+),\s*(\d+))?\s*\|\s*(.+)$")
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


def _clock(text: str, where: str) -> float:
    parts = text.split(":")
    try:
        return round(sum(float(p) * 60 ** n for n, p in enumerate(reversed(parts))), 3)
    except ValueError as error:
        raise StoreError(f"{where}: '{text}' isn't a time. Write 12.5 or 1:05.") from error


def _style(text: str, where: str) -> dict:
    """The comma-separated words after a shot's | mark."""
    found: dict = {"camera_effect": {"move": "none"}, "fx": []}
    for word in filter(None, (w.strip().lower() for w in text.split(","))):
        strength = re.fullmatch(r"(.+?)\s+(\d+)%", word)
        name = strength[1] if strength else word
        if name in MOVES:
            found["camera_effect"] = {"move": MOVES[name]} | ({"amount": int(strength[2]) / 100} if strength else {})
        elif word in FX:
            found["fx"].append(word)
        elif word in RAMPS:
            found["ramp"] = RAMPS[word]
        elif word in JOINS:
            found["transition_in"] = {"kind": JOINS[word], "seconds": 0.3 if word in ("whip", "zoom") else 0.5}
        elif word == "stabilise":
            found["stabilise"] = True
        elif word == "ungraded":        # already finished elsewhere, so LOOK leaves it alone
            found["look"] = {}
        else:
            raise StoreError(f"{where}: '{word}' isn't one of {', '.join([*MOVES, *FX, *RAMPS, *JOINS, 'stabilise', 'ungraded'])}.")
    return found


def _planned(value: str, where: str, assets: dict[str, dict]) -> dict:
    words, _, style = value.rpartition("|") if "|" in value else (value, "", "")
    words, look = words.strip(), _style(style, where)
    if match := HIGGSFIELD.match(words):
        return look | {"generate": {"prompt": match[2], "seconds": float(match[1])}}
    if match := CLIP.match(words):
        name, start, end, speed, x, y, says = match.groups()
        asset = assets.get(name.lower()) or assets.get(name.lower().rsplit(".", 1)[0])
        if not asset:
            raise StoreError(f"{where}: there is no clip called '{name}'. Add its folder with FOOTAGE. Known: {', '.join(sorted(assets)) or 'none'}.")
        spot = {"focus_x": int(x) / 100, "focus_y": int(y) / 100} if x else {}
        return look | spot | {"source": {"asset_id": asset["id"], "start": _clock(start, where), "end": _clock(end, where)},
                              "speed": float(speed or 1), "effects": [says] if says else []}
    return look | {"generate": {"prompt": words}}


def _length(shot: dict) -> float | None:
    if "source" in shot:
        return (shot["source"]["end"] - shot["source"]["start"]) / shot["speed"]
    return shot["generate"].get("seconds")


def _grade(text: str) -> dict:
    """LOOK can hold numbers, such as 'warmth 20, tint 40'. Anything else is only a note."""
    return {name: max(-100, min(100, int(value))) / 100 for name, value in
            re.findall(r"\b(warmth|tint|brightness|contrast|saturation)\s+([+-]?\d+)", text.lower())}


def _section(number: int, item: dict, assets: dict[str, dict], grade: dict) -> dict:
    key, values = f"s{number:02}", {name: [v for n, v, _ in item["fields"] if n == name and v] for name in INSIDE}
    shots = [_planned(value, where, assets) for name, value, where in item["fields"] if name == "shot" and value]
    count = 0
    for name, value, where in item["fields"]:
        if name == "shot" and value:
            count += 1
        elif name in ("change", "why") and value:
            if not count:
                raise StoreError(f"{where}: put this under the shot it belongs to.")
            if name == "why":
                shots[count - 1]["tool_reason"] = value
            elif "source" not in shots[count - 1]:
                raise StoreError(f"{where}: only a shot with a clip can be changed. Describe a new shot in its Shot line.")
            else:
                shots[count - 1]["ai_edit"] = {"prompt": value}
    shots = shots or [{"generate": {"prompt": item["title"]}}]
    known = sum(_length(s) or 0 for s in shots)
    open_ended = [s for s in shots if _length(s) is None]
    left = item["seconds"] - known
    if (left <= 0.05 and open_ended) or left < -0.05 or (left > 0.05 and not open_ended):
        raise StoreError(f"Section '{item['title']}' is {item['seconds']:g}s long, but its shots add up to {known:g}s.")
    made = []
    for shot in shots:
        length = _length(shot) or left / len(open_ended)
        parts = int(-(-length // 30)) if "generate" in shot else 1      # a planned shot can be at most 30 seconds
        for _ in range(parts):
            piece = {**shot, "id": f"{key}h{len(made) + 1}"}
            if "generate" in shot:
                piece["generate"] = {**shot["generate"], "seconds": round(length / parts, 3)}
            else:
                piece.setdefault("look", grade)
            made.append(piece)
    frames = []
    for slot in range(1, 5):
        near = shots[min((slot - 1) * len(shots) // 4, len(shots) - 1)]
        says = near["generate"]["prompt"] if "generate" in near else (near["effects"] or ["Footage"])[0]
        source = near.get("source")
        frames.append({"id": f"{key}k{slot}", "slot": slot, "origin": "footage" if source else "drawn", "caption": (values[f"kf{slot}"] or [says])[0]}
                      | ({"asset_id": source["asset_id"], "at": round(source["start"] + (source["end"] - source["start"]) * (slot - 0.5) / 4, 2)} if source else {}))
    overlays = []
    for name, value, where in item["fields"]:
        if name not in ("callout", "graphic") or not value:
            continue
        graphic, rest = ("callout", value) if name == "callout" else (value.split(None, 1) + [""])[:2]
        match = SPAN.match(rest)
        if not match:
            raise StoreError(f"{where}: write '{'Callout:' if name == 'callout' else 'Graphic: name'} 0.5-3 at 40,30 | the words'.")
        start, end = _clock(match[1], where), _clock(match[2], where)
        if end <= start:
            raise StoreError(f"{where}: this must end after it starts.")
        overlays.append({"id": f"{key}o{len(overlays) + 1}", "start": start, "seconds": round(end - start, 3), "text": match[5].strip(),
                         "graphic": f"{graphic.removesuffix('.html')}.html", "x": int(match[3] or 50) / 100, "y": int(match[4] or 50) / 100})
    sound = " ".join(values["sound"])
    level = re.search(r"\bclip\s+(\d+)%", sound.lower())
    return {
        "id": key, "title": item["title"], "goal": " ".join(values["goal"]), "chapter": " ".join(values["chapter"]),
        "shots": made, "key_frames": frames, "leave_out": values["leave out"], "overlays": overlays,
        "notes": " ".join(values["notes"] + ([f"Sound: {sound}"] if sound else [])),
        "audio": {"narration": " ".join(values["narration"]), "clip_audio": "mute" not in sound.lower()}
        | ({"clip_volume": min(4, int(level[1]) / 100)} if level else {}),
        "titles": [{"id": f"{key}t{n}", "text": words, "start": 0, "seconds": round(min(3, item["seconds"]), 3)}
                   for n, words in enumerate(values["title"], 1)]}


def footage_folder(text: str) -> str:
    folder = parse(text)[0].get("footage", "")
    return "" if folder.lower() == "none" else folder


def build(text: str, existing: Project | None = None) -> tuple[Project, str]:
    """The plan, and the footage folder if one was named. The folder stays out of the plan, which goes online."""
    top, sections = parse(text)
    get = lambda name, default: top.get(name) or default  # noqa: E731
    format = _choice(get("format", "short"), {k: k for k in ("short", "youtube", "documentary")}, "FORMAT")
    shape = _choice(get("shape", "vertical" if format == "short" else "wide"), {k: k for k in ("vertical", "wide", "square")}, "SHAPE")
    captions = _choice(get("captions", "none"), {k: k for k in ("none", "plain", "pop")}, "CAPTIONS")
    assets = {name: a.model_dump(mode="json") for a in (existing.assets if existing else [])
              for name in (a.name.lower(), a.name.lower().rsplit(".", 1)[0])}
    built = [_section(n, item, assets, _grade(top.get("look", ""))) for n, item in enumerate(sections, 1)]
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
