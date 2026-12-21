"""Free narration with Edge TTS, with the time of every spoken word.

:func:`synth` writes ``voice.wav`` and ``words.json`` into a folder and returns
``{"wav", "words", "duration"}``, where ``words`` is ``[{"word", "start", "end"}]`` in seconds from
the start of the wav.

Edge TTS is free but uses an unofficial Microsoft endpoint: it can change or stop without notice.
"""

from __future__ import annotations

import asyncio
import json
import subprocess
from pathlib import Path

import edge_tts

LEAD = 0.30  # silence before the first word
TAIL = 0.80  # silence after the last word


async def _stream(text: str, voice: str, rate: str, mp3_path: Path) -> list[dict]:
    communicate = edge_tts.Communicate(text, voice, rate=rate, boundary="WordBoundary")
    words = []
    with open(mp3_path, "wb") as f:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                start = chunk["offset"] / 1e7
                words.append({"word": chunk["text"], "start": start, "end": start + chunk["duration"] / 1e7})
    return words


def duration_of(path) -> float:
    """Length of a media file in seconds (via ffprobe)."""
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(path)],
        capture_output=True,
        text=True,
        check=True,
    )
    return float(out.stdout.strip())


def synth(text: str, out_dir, voice: str, rate: str = "+0%") -> dict:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    mp3 = out / "voice_raw.mp3"
    words = asyncio.run(_stream(text, voice, rate, mp3))
    if not words:
        raise RuntimeError(f"Edge TTS returned no word timings for voice {voice!r}")
    # Trim the service's own leading silence, then add a fixed lead and tail.
    trim = max(0.0, words[0]["start"] - 0.03)
    wav = out / "voice.wav"
    pad = f"adelay={int(LEAD * 1000)}:all=1,apad=pad_dur={TAIL}"
    cmd = ["ffmpeg", "-v", "error", "-y", "-ss", f"{trim:.3f}", "-i", str(mp3), "-af", pad]
    subprocess.run([*cmd, "-ar", "48000", "-ac", "1", str(wav)], check=True)
    shift = LEAD - trim
    for w in words:
        w["start"] = round(w["start"] + shift, 3)
        w["end"] = round(w["end"] + shift, 3)
    (out / "words.json").write_text(json.dumps(words, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"wav": str(wav), "words": words, "duration": duration_of(wav)}


def list_voices(prefix: str = "") -> list[dict]:
    """Edge TTS voices whose locale starts with ``prefix`` (``"es"``, ``"pt-BR"`` ...).

    The service does not list every voice it accepts (``fr-FR-HenriNeural`` works but is not listed).
    """
    voices = asyncio.run(edge_tts.list_voices())
    prefix = prefix.lower()
    return sorted(
        (v for v in voices if v["Locale"].lower().startswith(prefix)), key=lambda v: (v["Locale"], v["ShortName"])
    )
