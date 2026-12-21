"""Frames -> H.264 video through ffmpeg, and the final audio mix (voice, sound effects, music)."""

from __future__ import annotations

import os
import subprocess
import sys
import threading
from pathlib import Path

from PIL import Image

from mimo.paths import ROOT, SOUNDS_DIR
from mimo.pen import SS, H, W

FPS = 30


def new_canvas(bg) -> Image.Image:
    return Image.new("RGB", (W * SS, H * SS), bg)


def shrink(img: Image.Image) -> Image.Image:
    """The supersampled canvas at its final size: each pixel is the mean of a square, sharp and quick."""
    return img if img.size == (W, H) else img.reduce(img.width // W)


def render(path, first: int, last: int, frame_fn, bg, on_progress=None):
    """Draw the frames from ``first`` up to ``last`` with ``frame_fn(img, t)`` and encode them into ``path``."""
    n = last - first
    cmd = [
        "ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
        "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", str(path),
    ]  # fmt: skip
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    try:
        for i in range(n):
            img = new_canvas(bg)
            frame_fn(img, (first + i) / FPS)
            proc.stdin.write(shrink(img).tobytes())
            if on_progress:
                on_progress(i + 1, n)
    finally:
        proc.stdin.close()
    if proc.wait():
        raise RuntimeError("ffmpeg failed while encoding the picture")


def worker_count(frames: int) -> int:
    """How many processes draw a video: enough to be quick, leaving the computer usable."""
    return max(1, min((os.cpu_count() or 2) - 2, 6, frames // 60))


def render_parts(path, scene_file, theme: str, frames: int, workers: int, on_progress=None):
    """Draw a video in ``workers`` processes at once, each one a stretch of frames, then join them."""
    path = Path(path)
    cuts = [frames * i // workers for i in range(workers + 1)]
    parts = [path.with_name(f"{path.stem}-part{i}.mp4") for i in range(workers)]
    done, lock, errors, procs = [0] * workers, threading.Lock(), [], []

    def work(i: int):
        cmd = [sys.executable, "-m", "mimo", "part", str(scene_file), str(cuts[i]), str(cuts[i + 1]), str(parts[i])]
        proc = subprocess.Popen(
            [*cmd, "--theme", theme], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=str(ROOT)
        )
        procs.append(proc)
        drained: list[str] = []
        reader = threading.Thread(target=lambda: drained.append(proc.stderr.read()), daemon=True)
        reader.start()
        for line in proc.stdout:
            if line.strip().isdigit():
                with lock:
                    done[i] = int(line)
                    try:
                        if on_progress and not errors:
                            on_progress(sum(done), frames)
                    except Exception as exc:  # noqa: BLE001 - raised again by the caller, once everything has stopped
                        errors.append(exc)
                        for other in procs:
                            other.terminate()
        code = proc.wait()
        reader.join()
        if code and not errors:
            errors.append("".join(drained).strip()[-600:] or f"part {i} failed")

    threads = [threading.Thread(target=work, args=(i,)) for i in range(workers)]
    listing = path.with_suffix(".txt")
    try:
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        if errors:
            raise errors[0] if isinstance(errors[0], Exception) else RuntimeError(errors[0])
        listing.write_text("".join(f"file '{p.name}'\n" for p in parts), encoding="utf-8")
        cmd = ["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(listing), "-c", "copy", str(path)]
        subprocess.run(cmd, check=True)
    finally:
        for file in (*parts, listing):
            file.unlink(missing_ok=True)


def still(path, t: float, frame_fn, bg):
    """Save the single frame at time ``t``."""
    img = new_canvas(bg)
    frame_fn(img, t)
    shrink(img).save(path)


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
    chains = [f"[1:a]aresample=48000,aformat=channel_layouts=stereo,apad=whole_dur={duration}[voice]"]
    chains.append("[voice]asplit[v][key]" if music else "[voice]anull[v]")
    labels = ["[v]"]
    n = 2
    if music:
        inputs += ["-stream_loop", "-1", "-i", str(music[0])]
        chains.append(
            f"[{n}:a]aresample=48000,aformat=channel_layouts=stereo,atrim=0:{duration},volume={music[1]},"
            f"afade=t=in:d=0.5,afade=t=out:st={max(0, duration - 1.5)}:d=1.5[tune]"
        )
        # The music steps back while the voice speaks.
        chains.append("[tune][key]sidechaincompress=threshold=0.02:ratio=5:attack=15:release=450[m]")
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
