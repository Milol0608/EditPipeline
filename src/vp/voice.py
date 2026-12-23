"""Speech in both directions, on this computer: narration from text, and words from speech."""

from __future__ import annotations

import json
import subprocess
import sys
import wave
from pathlib import Path

from . import ff
from .footage import locate, take
from .schema import Project
from .store import Store, StoreError, home, write

MODELS = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1/"
FILES = {"kokoro-v1.0.onnx": 326, "voices-v1.0.bin": 28}
VOICES = {"en": "af_heart", "es-419": "ef_dora"}


def models() -> Path:
    return home() / ".models"


def download() -> None:
    """Fetch the free voice. Call only after the user has agreed to the download."""
    from urllib.request import urlopen
    models().mkdir(parents=True, exist_ok=True)
    for name, size in FILES.items():
        target = models() / name
        if target.exists():
            continue
        print(f"Downloading {name}, about {size} MB")
        partial = target.with_suffix(".part")
        with urlopen(MODELS + name, timeout=60) as reply, partial.open("wb") as file:
            while block := reply.read(1 << 20):
                file.write(block)
        partial.replace(target)


def _kokoro(text: str, language: str, voice: str | None, out: Path) -> None:
    try:
        from kokoro_onnx import Kokoro
    except ImportError as error:
        raise StoreError("The local voice isn't installed. Run `uv sync --extra voice`.") from error
    if any(not (models() / name).exists() for name in FILES):
        raise StoreError(f"The voice files aren't downloaded ({sum(FILES.values())} MB from github.com/thewh1teagle). "
                         "Ask the user, then run `vp voice-setup`.")
    engine = Kokoro(str(models() / "kokoro-v1.0.onnx"), str(models() / "voices-v1.0.bin"))
    samples, rate = engine.create(text, voice=voice or VOICES[language], lang="en-us" if language == "en" else "es-419")
    with wave.open(str(out), "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(rate)
        file.writeframes((samples.clip(-1, 1) * 32767).astype("<i2").tobytes())


def _windows(text: str, language: str, voice: str | None, out: Path) -> None:
    """The voice built into Windows. Rough, but free, instant and good enough to time a cut."""
    if sys.platform != "win32":
        raise StoreError("The built-in draft voice is only available on Windows.")
    source = out.with_suffix(".txt")
    source.write_text(text, encoding="utf-8")
    script = """param($Text, $Out, $Culture, $Voice)
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$found = $s.GetInstalledVoices() | Where-Object { $_.Enabled -and ($_.VoiceInfo.Name -eq $Voice -or (-not $Voice -and $_.VoiceInfo.Culture.TwoLetterISOLanguageName -eq $Culture)) } | Select-Object -First 1
if (-not $found) { Write-Output 'no voice'; exit 3 }
$s.SelectVoice($found.VoiceInfo.Name)
$s.SetOutputToWaveFile($Out)
$s.Speak([IO.File]::ReadAllText($Text, [Text.Encoding]::UTF8))
$s.Dispose()
"""
    runner = out.with_suffix(".ps1")
    runner.write_text(script, encoding="utf-8")
    try:
        done = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(runner), str(source),
                               str(out), language[:2], voice or ""], capture_output=True, text=True, timeout=600)
    finally:
        source.unlink(missing_ok=True)
        runner.unlink(missing_ok=True)
    if done.returncode == 3:
        raise StoreError(f"Windows has no '{voice or language}' voice installed.")
    if done.returncode or not out.exists():
        raise StoreError("The Windows voice failed: " + done.stderr.strip()[-300:])


def narrate(store: Store, project: Project, engine: str, voice: str | None, only: list[str]) -> list[str]:
    """Make narration for sections that have words but no recording. Returns messages; the caller saves the plan."""
    said = []
    for number, section in enumerate(project.sections, 1):
        audio = section.audio
        if not audio.narration.strip() or (audio.narration_asset_id and section.id not in only) or (only and section.id not in only):
            continue
        out = store.path / "cache" / f"voice-{section.id}.wav"
        out.unlink(missing_ok=True)
        {"kokoro": _kokoro, "windows": _windows}[engine](audio.narration, project.language, voice, out)
        asset = take(store, project, out, "generated", f"{engine} voice", ai_made=True)
        audio.narration_asset_id = asset.id
        said.append(f"{number:02} {section.title}: {asset.seconds:.1f}s of narration in a {section.seconds:.1f}s section"
                    + (" - TOO LONG, it will be cut off" if asset.seconds > section.seconds + 0.05 else ""))
    return said


def transcribe(store: Store, project: Project, asset_id: str, model: str) -> list[dict]:
    """Words with times, for captions and for choosing moments. The first run downloads the model."""
    try:
        from faster_whisper import WhisperModel
    except ImportError as error:
        raise StoreError("Speech to text isn't installed. Run `uv sync --extra speech`.") from error
    if not project.asset(asset_id).has_audio:
        raise StoreError(f"'{asset_id}' has no sound.")
    engine = WhisperModel(model, device="cpu", compute_type="int8", download_root=str(models()))
    segments, _ = engine.transcribe(str(locate(store, asset_id)), language=project.language[:2], word_timestamps=True)
    words = [{"start": round(float(w.start), 2), "end": round(float(w.end), 2), "text": w.word.strip()}
             for segment in segments for w in segment.words or []]
    (store.path / "analysis").mkdir(exist_ok=True)
    write(store.path / "analysis" / f"{asset_id}.words.json", json.dumps(words, ensure_ascii=False) + "\n")
    return words


def peaks(path: Path, start: float, seconds: float, count: int = 60) -> list[float]:
    """Loudness over time, for drawing a waveform."""
    from array import array
    data = array("h", ff.raw("-ss", f"{start:.3f}", "-t", f"{seconds:.3f}", "-i", path, "-vn", "-ac", 1, "-ar", 4000, "-f", "s16le"))
    if not data:
        return []
    step = max(1, len(data) // count)
    return [round(max(map(abs, data[i:i + step])) / 32768, 2) for i in range(0, len(data) - step + 1, step)][:count]
