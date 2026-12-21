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
RATE = 48000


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


async def _stream_all(lines: list[dict], folder: Path) -> list[list[dict]]:
    gate = asyncio.Semaphore(4)

    async def one(i: int, line: dict):
        voice = line["voice"]
        communicate = edge_tts.Communicate(
            line["text"], voice.name, rate=f"{voice.rate:+d}%", pitch=f"{voice.pitch:+d}Hz", boundary="WordBoundary"
        )
        words = []
        async with gate:
            with open(folder / f"line-{i}.mp3", "wb") as f:
                async for chunk in communicate.stream():
                    if chunk["type"] == "audio":
                        f.write(chunk["data"])
                    elif chunk["type"] == "WordBoundary":
                        start = chunk["offset"] / 1e7
                        words.append({"word": chunk["text"], "start": start, "end": start + chunk["duration"] / 1e7})
        return words

    return await asyncio.gather(*(one(i, line) for i, line in enumerate(lines)))


def synth_lines(lines: list[dict], out_dir) -> dict:
    """Like :func:`synth` for a dialogue: ``[{"who", "text", "voice": casting.Voice}]``, one voice per line.

    Every word also says ``who`` speaks. The lines are brought to the same loudness.
    """
    import numpy as np

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    all_words, track, at = [], [np.zeros(int(LEAD * RATE), np.float32)], LEAD
    spoken = asyncio.run(_stream_all(lines, out))
    for i, (line, words) in enumerate(zip(lines, spoken)):
        mp3 = out / f"line-{i}.mp3"
        if not words:
            raise RuntimeError(f"Edge TTS returned no word timings for {line['text']!r}")
        first, length = max(0.0, words[0]["start"] - 0.03), words[-1]["end"] - words[0]["start"] + 0.17
        cmd = ["ffmpeg", "-v", "error", "-ss", f"{first:.3f}", "-t", f"{length:.3f}", "-i", str(mp3)]
        cmd += ["-af", line["voice"].filter] if line["voice"].filter else []
        raw = subprocess.run([*cmd, "-ar", str(RATE), "-ac", "1", "-f", "f32le", "-"], capture_output=True, check=True)
        mp3.unlink()
        sound = np.frombuffer(raw.stdout, np.float32).copy()
        sound[~(np.abs(sound) < 4)] = 0  # invalid samples
        loud = np.abs(sound) > 0.02
        level = float(np.sqrt((sound[loud] ** 2).mean())) if loud.any() else 0.1
        sound = np.clip(sound * min(4.0, 0.12 / level), -0.98, 0.98)
        fade = min(len(sound), RATE // 50)
        sound[-fade:] *= np.linspace(1, 0, fade, dtype=np.float32)
        for w in words:
            all_words.append({"word": w["word"], "start": round(at + w["start"] - first, 3),
                              "end": round(at + w["end"] - first, 3), "who": line["who"]})  # fmt: skip
        last = i + 1 == len(lines)
        turn = not last and lines[i + 1]["who"] != line["who"]
        pause = TAIL if last else 0.32 if turn else 0.2
        track += [sound, np.zeros(int(pause * RATE), np.float32)]
        at += len(sound) / RATE + int(pause * RATE) / RATE
    wav = out / "voice.wav"
    import wave

    with wave.open(str(wav), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(RATE)
        f.writeframes((np.concatenate(track) * 32767).astype("<i2").tobytes())
    (out / "words.json").write_text(json.dumps(all_words, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"wav": str(wav), "words": all_words, "duration": at}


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


def mouth_levels(wav_path, fps: int = 30) -> list[float]:
    """How open a speaking mouth should be on each video frame (0 closed ... 1 wide), from loudness."""
    import wave

    import numpy as np

    with wave.open(str(wav_path), "rb") as w:
        rate, width, channels = w.getframerate(), w.getsampwidth(), w.getnchannels()
        raw = w.readframes(w.getnframes())
    if width != 2:
        return []
    samples = np.frombuffer(raw, dtype="<i2").astype(np.float32)
    if channels > 1:
        samples = samples.reshape(-1, channels).mean(axis=1)
    hop = rate // fps
    frames = len(samples) // hop
    if frames == 0:
        return []
    rms = np.sqrt((samples[: frames * hop].reshape(frames, hop) ** 2).mean(axis=1))
    loud = np.percentile(rms[rms > 0], 95) if (rms > 0).any() else 1.0
    level = np.clip((rms / (loud or 1.0) - 0.12) / 0.7, 0, 1) ** 0.7
    smooth = np.convolve(level, [0.25, 0.5, 0.25], mode="same")  # no single-frame flicker
    return [round(float(v), 3) for v in smooth]
