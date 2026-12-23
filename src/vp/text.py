"""Titles and captions, written as subtitles that FFmpeg draws onto the picture."""

from __future__ import annotations

import json

from .schema import Project
from .store import Store
from .timeline import place, spans

FONT = "Arial"


def _words_from_narration(text: str, seconds: float) -> list[tuple[float, float, str]]:
    """Without a transcript, spread the words by length. Close enough to read along."""
    words = text.split()
    total = sum(len(w) + 1 for w in words) or 1
    found, at = [], 0.0
    for word in words:
        length = seconds * (len(word) + 1) / total
        found.append((at, at + length, word))
        at += length
    return found


def transcript(store: Store, asset_id: str) -> list[dict]:
    file = store.path / "analysis" / f"{asset_id}.words.json"
    return json.loads(file.read_text(encoding="utf-8")) if file.exists() else []


def words(store: Store, project: Project) -> list[tuple[float, float, str]]:
    """Every spoken word with its place on the finished timeline, in seconds."""
    found: list[tuple[float, float, str]] = []
    bounds = spans(project)
    for section in project.sections:
        if not section.audio.narration_asset_id:
            continue
        begin, end = (f / project.fps for f in bounds[section.id])
        spoken = [(w["start"], w["end"], w["text"]) for w in transcript(store, section.audio.narration_asset_id)]
        spoken = spoken or _words_from_narration(section.audio.narration,
                                                 project.asset(section.audio.narration_asset_id).seconds)
        found += [(begin + a, min(begin + b, end), w) for a, b, w in spoken if begin + a < end]
    for item in place(project):
        shot, audio = item.shot, item.section.audio
        if not shot.source or shot.reverse or audio.narration_asset_id or not audio.clip_audio:
            continue
        begin, end = item.start / project.fps, (item.start + item.frames) / project.fps
        for word in transcript(store, shot.source.asset_id):
            if shot.source.start <= word["start"] < shot.source.end:
                a = begin + (word["start"] - shot.source.start) / shot.speed
                b = begin + (word["end"] - shot.source.start) / shot.speed
                found.append((a, min(b, end), word["text"].strip()))
    return sorted(found)


def lines(spoken: list[tuple[float, float, str]], most: int) -> list[list[tuple[float, float, str]]]:
    """Group words into captions: short enough to read, broken at pauses and sentence ends."""
    groups: list[list[tuple[float, float, str]]] = []
    for word in spoken:
        last = groups[-1] if groups else None
        full = last and (sum(len(w[2]) + 1 for w in last) + len(word[2]) > most or word[0] - last[-1][1] > 0.6
                         or last[-1][2][-1:] in ".?!" or word[1] - last[0][0] > 4)
        if last is None or full:
            groups.append([word])
        else:
            last.append(word)
    return groups


def _time(seconds: float) -> str:
    hundredths = max(0, round(seconds * 100))
    return f"{hundredths // 360000}:{hundredths // 6000 % 60:02}:{hundredths // 100 % 60:02}.{hundredths % 100:02}"


def _colour(value: str) -> str:
    return f"&H{value[5:7]}{value[3:5]}{value[1:3]}&".upper()


def _safe(text: str) -> str:
    return text.replace("\\", "/").replace("{", "(").replace("}", ")").replace("\r", "").replace("\n", "\\N")


def events(store: Store, project: Project) -> list[tuple[float, float, str, str]]:
    """(start, end, style, text) for the whole timeline."""
    found, bounds = [], spans(project)
    for section in project.sections:
        begin, end = (f / project.fps for f in bounds[section.id])
        for title in section.titles:
            tag = {"top": 8, "middle": 5, "bottom": 2, "lower_left": 1}[title.position]
            style = "Lower" if title.position == "lower_left" else "Title"
            text = f"{{\\an{tag}\\c{_colour(title.colour)}}}{_safe(title.text)}"
            found.append((begin + title.start, min(begin + title.start + title.seconds, end), style, text))
    if project.captions.on:
        pop = project.captions.style == "pop"
        groups = lines(words(store, project), 18 if pop else 38 if project.shape == "wide" else 28)
        for index, group in enumerate(groups):
            limit = groups[index + 1][0][0] if index + 1 < len(groups) else project.seconds
            if not pop:
                found.append((group[0][0], min(max(group[-1][1], group[0][0] + 0.8), limit), "Caption",
                              _safe(" ".join(w[2] for w in group))))
                continue
            for n, word in enumerate(group):
                until = group[n + 1][0] if n + 1 < len(group) else min(word[1] + 0.15, max(limit, word[1]))
                shown = [f"{{\\c{_colour(project.captions.colour)}}}{_safe(w[2]).upper()}{{\\r}}" if i == n
                         else _safe(w[2]).upper() for i, w in enumerate(group)]
                found.append((word[0], until, "Pop", " ".join(shown)))
    return [e for e in found if e[1] - e[0] > 0.02]


def subtitles(all_events: list, start: float, seconds: float, width: int, height: int) -> str | None:
    """The part of the text that falls inside one shot, timed from that shot's start."""
    here = [e for e in all_events if e[0] < start + seconds and e[1] > start]
    if not here:
        return None
    base = min(width, height)
    side, low = round(width * 0.08), round(height * (0.2 if height > width else 0.07))
    style = "Style: {},{},{},&H00FFFFFF,&H00FFFFFF,&H00141414,&H96000000,{},0,0,0,100,100,0,0,1,{},{},{},{},{},{},1"
    styles = [
        style.format("Title", FONT, round(base * 0.085), -1, round(base * 0.004, 1), round(base * 0.004, 1), 5, side, side, round(height * 0.12)),
        style.format("Lower", FONT, round(base * 0.05), -1, round(base * 0.003, 1), round(base * 0.003, 1), 1, side, side, low),
        style.format("Caption", FONT, round(base * 0.052), -1, round(base * 0.005, 1), 0, 2, side, side, low),
        style.format("Pop", FONT, round(base * 0.078), -1, round(base * 0.008, 1), 0, 2, side, side, low),
    ]
    out = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {width}", f"PlayResY: {height}", "WrapStyle: 0",
           "ScaledBorderAndShadow: yes", "", "[V4+ Styles]",
           "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
           "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, "
           "MarginR, MarginV, Encoding", *styles, "", "[Events]",
           "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
    for begin, end, name, text in here:
        a, b = max(begin - start, 0), min(end - start, seconds + 0.05)
        if name in ("Title", "Lower"):
            fade_in, fade_out = 200 if begin >= start else 0, 200 if end <= start + seconds else 0
            text = f"{{\\fad({fade_in},{fade_out})}}{text}"
        out.append(f"Dialogue: 0,{_time(a)},{_time(b)},{name},,0,0,0,,{text}")
    return "\n".join(out) + "\n"


def srt(store: Store, project: Project) -> str:
    def stamp(seconds: float) -> str:
        ms = max(0, round(seconds * 1000))
        return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"
    blocks = [f"{n}\n{stamp(g[0][0])} --> {stamp(g[-1][1])}\n{' '.join(w[2] for w in g)}\n"
              for n, g in enumerate(lines(words(store, project), 38), 1)]
    return "\n".join(blocks)
