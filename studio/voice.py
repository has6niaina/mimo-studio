"""Free narration with Edge TTS + word timings.

voice.synth(text, out_dir, voice="fr-FR-HenriNeural") -> {"wav", "words", "duration"}
words: [{"word", "start", "end"}] in seconds, relative to the start of the wav.
"""
import asyncio
import json
import subprocess
from pathlib import Path

import edge_tts

LEAD = 0.30   # silence before the first word
TAIL = 0.80   # silence after the last word


async def _stream(text, voice, rate, mp3_path):
    comm = edge_tts.Communicate(text, voice, rate=rate, boundary="WordBoundary")
    words = []
    with open(mp3_path, "wb") as f:
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                start = chunk["offset"] / 1e7
                words.append({"word": chunk["text"], "start": start, "end": start + chunk["duration"] / 1e7})
    return words


def _duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "default=nw=1:nk=1", str(path)], capture_output=True, text=True, check=True)
    return float(out.stdout.strip())


def synth(text, out_dir, voice="fr-FR-HenriNeural", rate="+0%"):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    mp3 = out / "voice_raw.mp3"
    words = asyncio.run(_stream(text, voice, rate, mp3))
    if not words:
        raise RuntimeError("Edge TTS returned no word timings")
    # Trim the service's own leading silence, then add a fixed lead and tail.
    trim = max(0.0, words[0]["start"] - 0.03)
    wav = out / "voice.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{trim:.3f}", "-i", str(mp3),
                    "-af", f"adelay={int(LEAD * 1000)}:all=1,apad=pad_dur={TAIL}",
                    "-ar", "48000", "-ac", "1", str(wav)], check=True)
    shift = LEAD - trim
    for w in words:
        w["start"] = round(w["start"] + shift, 3)
        w["end"] = round(w["end"] + shift, 3)
    (out / "words.json").write_text(json.dumps(words, ensure_ascii=False, indent=1))
    return {"wav": str(wav), "words": words, "duration": _duration(wav)}


def word_time(words, needle, nth=1, edge="start"):
    """Time of the nth word whose text contains `needle` (case-insensitive)."""
    hits = [w for w in words if needle.lower() in w["word"].lower()]
    if len(hits) < nth:
        raise KeyError(f"word {needle!r} #{nth} not in narration")
    return hits[nth - 1][edge]
