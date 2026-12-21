"""Frames -> H.264 video through ffmpeg, and the final audio mix (voice, sound effects, music)."""

from __future__ import annotations

import subprocess
from pathlib import Path

from PIL import Image

from mimo.paths import SOUNDS_DIR
from mimo.pen import SS, H, W

FPS = 30


def new_canvas(bg) -> Image.Image:
    return Image.new("RGB", (W * SS, H * SS), bg)


def render(path, duration: float, frame_fn, bg, on_progress=None):
    """Draw every frame with ``frame_fn(img, t)`` and encode them into ``path``."""
    n = int(round(duration * FPS))
    cmd = [
        "ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
        "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", str(path),
    ]  # fmt: skip
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    try:
        for i in range(n):
            img = new_canvas(bg)
            frame_fn(img, i / FPS)
            proc.stdin.write(img.resize((W, H), Image.LANCZOS).tobytes())
            if on_progress:
                on_progress(i + 1, n)
    finally:
        proc.stdin.close()
    if proc.wait():
        raise RuntimeError("ffmpeg failed while encoding the picture")


def still(path, t: float, frame_fn, bg):
    """Save the single frame at time ``t``."""
    img = new_canvas(bg)
    frame_fn(img, t)
    img.resize((W, H), Image.LANCZOS).save(path)


def sound_path(name: str, project_dir=None) -> Path:
    """A sound effect: from the project folder if it is there, else from ``sounds/``."""
    if project_dir and (Path(project_dir) / name).exists():
        return Path(project_dir) / name
    return SOUNDS_DIR / name


def mix_and_mux(picture, voice_wav, sfx, out, duration: float, music=None, project_dir=None):
    """Mix the narration, the sound effects and optional music, then add them to the picture.

    ``sfx`` is ``[(file_name, time_s, volume)]``; ``music`` is ``(path, volume)`` or None and is
    looped and faded out. The result is normalised to about -16 LUFS, a good level for phones.
    """
    inputs = ["-i", str(picture), "-i", str(voice_wav)]
    chains = [f"[1:a]aresample=48000,aformat=channel_layouts=stereo,apad=whole_dur={duration}[v]"]
    labels = ["[v]"]
    n = 2
    if music:
        inputs += ["-stream_loop", "-1", "-i", str(music[0])]
        chains.append(
            f"[{n}:a]aresample=48000,aformat=channel_layouts=stereo,atrim=0:{duration},volume={music[1]},"
            f"afade=t=in:d=0.5,afade=t=out:st={max(0, duration - 1.5)}:d=1.5[m]"
        )
        labels.append("[m]")
        n += 1
    for i, (name, t, volume) in enumerate(sfx):
        inputs += ["-i", str(sound_path(name, project_dir))]
        ms = max(0, int(t * 1000))
        chains.append(f"[{n}:a]aresample=48000,aformat=channel_layouts=stereo,volume={volume},adelay={ms}|{ms}[s{i}]")
        labels.append(f"[s{i}]")
        n += 1
    chains.append(
        "".join(labels) + f"amix=inputs={len(labels)}:duration=first:normalize=0,"
        f"atrim=0:{duration},loudnorm=I=-15:TP=-1.5:LRA=11[a]"
    )
    cmd = [
        "ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", ";".join(chains), "-map", "0:v", "-map", "[a]",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", str(out),
    ]  # fmt: skip
    subprocess.run(cmd, check=True)
