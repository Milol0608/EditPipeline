"""Original music made from scratch in code, so there is no licence to worry about.

A slow pulse with drums that grow section by section, a whoosh into every section and a hit on it.
"""

from __future__ import annotations

import wave
from pathlib import Path

from .schema import Project
from .store import Store, StoreError
from .timeline import place, spans

RATE = 48000


def compose(store: Store, project: Project, bpm: int) -> Path:
    try:
        import numpy as np
    except ImportError as error:
        raise StoreError("Making music needs the voice package. Run setup again.") from error
    if not 60 <= bpm <= 180:
        raise StoreError("Choose a speed from 60 to 180 bpm.")
    fps, bounds = project.fps, spans(project)
    total = sum(p.frames for p in place(project)) / fps
    size, beat, rng = round(total * RATE), 60 / bpm, np.random.default_rng(7)
    left, right = np.zeros(size + RATE * 4), np.zeros(size + RATE * 4)

    def put(at: float, sound, pan: float = 0) -> None:
        i = round(at * RATE)
        cut = -i if i < 0 else 0
        sound, i = sound[cut:], max(i, 0)
        sound = sound[: max(0, len(left) - i)]
        left[i:i + len(sound)] += sound * min(1, 1 - pan)
        right[i:i + len(sound)] += sound * min(1, 1 + pan)

    def clock(seconds: float):
        return np.arange(round(seconds * RATE)) / RATE

    def smooth(noise, width: int):
        total_so_far = np.cumsum(np.concatenate([np.zeros(width), noise]))
        return (total_so_far[width:] - total_so_far[:-width]) / width

    def tone(note: float, seconds: float, bright: int):
        t, f = clock(seconds), 440 * 2 ** ((note - 69) / 12)
        wavey = sum(np.sin(2 * np.pi * f * k * t + k) / k ** 1.5 for k in range(1, bright + 1))
        return wavey * np.minimum(t / 0.01, 1) * np.minimum((seconds - t) / 0.05, 1)

    t = clock(0.35)
    kick = np.sin(2 * np.pi * (48 * t + 9 * (1 - np.exp(-t * 32)))) * np.exp(-t * 11) * 0.9
    t = clock(0.05)
    hat = np.diff(rng.standard_normal(len(t) + 1)) * np.exp(-t * 90) * 0.1
    t = clock(0.22)
    clap = (rng.standard_normal(len(t)) - smooth(rng.standard_normal(len(t)), 8)) * np.exp(-t * 24) * 0.16
    t = clock(2.6)
    boom = (np.sin(2 * np.pi * (34 * t + 7 * (1 - np.exp(-t * 14)))) * np.exp(-t * 2.2)
            + smooth(rng.standard_normal(len(t)), 40) * np.exp(-t * 7) * 2) * 0.85
    t = clock(0.7)
    whoosh = smooth(rng.standard_normal(len(t)), 14) * (t / 0.7) ** 3 * 1.7

    chords = [(45, 60, 64, 71), (41, 60, 64, 69), (48, 59, 64, 67), (43, 59, 62, 69)]
    starts = [bounds[s.id][0] / fps for s in project.sections]
    for index, bar in enumerate(np.arange(0, total, beat * 4)):
        root, *upper = chords[index % 4]
        for n, note in enumerate(upper):
            t = clock(beat * 4 + 0.4)
            put(bar, tone(note, beat * 4 + 0.4, 3) * np.sin(np.pi * np.minimum(t / (beat * 4 + 0.4), 1)) ** 0.7 * 0.05, (n - 1) * 0.5)
        for step in range(8):
            put(bar + step * beat / 2, tone(root - 12, beat / 2, 5) * np.exp(-clock(beat / 2) * 5) * 0.3)
    for index, at in enumerate(np.arange(0, total - 0.01, beat / 2)):
        level = sum(at >= s - 0.01 for s in starts) - 1       # which section this is
        quiet = level == len(starts) - 1 and len(starts) > 2     # the ending breathes
        if index % 2 == 0 and level >= 1 and not quiet:
            put(at, kick)
        if index % 4 == 2 and level >= 2 and not quiet:
            put(at, clap)
        if level >= 1 and not quiet:
            put(at, hat * (1.3 if index % 2 else 0.8), 0.3 if index % 4 == 1 else -0.3)
        if level >= 2:
            root, *upper = chords[int(at / (beat * 4)) % 4]
            put(at, tone(upper[index % 3] + 12, beat / 2, 2) * np.exp(-clock(beat / 2) * 9) * 0.09, 0.6 if index % 2 else -0.6)
    for start in starts:
        put(start, boom)
        if start:
            put(start - 0.7, whoosh)
    mixed = np.tanh(np.stack([left, right], 1)[:size] * 1.1)
    fade = np.minimum((size - np.arange(size)) / (RATE * 0.8), 1)
    out = store.path / "cache" / "score.wav"
    with wave.open(str(out), "wb") as file:
        file.setnchannels(2)
        file.setsampwidth(2)
        file.setframerate(RATE)
        file.writeframes((mixed * fade[:, None] * 0.85 * 32767).astype("<i2").tobytes())
    return out
