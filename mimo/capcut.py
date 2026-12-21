"""Hand a video over to CapCut, as layers that can still be edited.

CapCut has no official way for another program to build a project, and unofficial ones break at each of its updates.
So Mimo makes what CapCut imports well: the picture without captions, one file per sound, and the subtitles (.srt).
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

from mimo import encode
from mimo.film import Film

APP = Path("/Applications/CapCut.app")
README = """Mimo Studio -> CapCut
1. Create a project in CapCut (9:16) and drag every file of this folder into it, except this one.
2. Put 1-picture.mp4 on the main track, then 2-voice, 3-music and 4-effects under it, all from the start.
3. Captions > Import file: 5-subtitles.srt, then choose a style.
"""


def installed() -> bool:
    return sys.platform == "darwin" and APP.exists()


def _stamp(t: float) -> str:
    ms = round(t * 1000)
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def subtitles(film: Film) -> str:
    return "\n".join(f"{i}\n{_stamp(c.start)} --> {_stamp(c.end)}\n{c.text}\n" for i, c in enumerate(film.cues, 1))


def export(scene_file: Path, progress=lambda done, total: None) -> Path:
    """Write the layers next to the project, in ``capcut/<name of the video>/``; returns that folder."""
    scene_file = Path(scene_file)
    film = Film(scene_file, painter="none")
    folder = scene_file.parent / "capcut" / film.output_path().stem
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "5-subtitles.srt").write_text(subtitles(film), encoding="utf-8")
    (folder / "read-me.txt").write_text(README, encoding="utf-8")
    # The same film without captions; the drawing processes read it from a file of the project.
    bare = scene_file.with_name("scene-capcut.json")
    spec = json.loads(scene_file.read_text(encoding="utf-8"))
    spec["captions"] = {**(spec.get("captions") or {}), "enabled": False}
    bare.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
    try:
        clean = Film(bare, painter="none")
        frames = round(clean.duration * encode.FPS)
        picture, workers = folder / "1-picture.mp4", encode.worker_count(frames)
        if workers > 1:
            encode.render_parts(picture, bare, clean.theme.name, frames, workers, progress)
        else:
            encode.render(picture, 0, frames, clean.frame, clean.theme.bg_color, progress)
    finally:
        bare.unlink(missing_ok=True)
    audio = scene_file.parent / "audio"
    shutil.copyfile(audio / "voice.wav", folder / "2-voice.wav")
    wish = film.spec.get("music") or {}
    tune = scene_file.parent / wish["file"] if wish.get("file") else audio / f"music-{wish.get('mood')}.wav"
    if tune.is_file():
        shutil.copyfile(tune, folder / f"3-music{tune.suffix}")
    _effects(film, folder / "4-effects.wav")
    return folder


def _effects(film: Film, out: Path) -> None:
    sounds = film.all_sfx()
    if not sounds:
        return
    inputs, chains = [], []
    for i, (name, t, volume) in enumerate(sounds):
        inputs += ["-i", str(encode.sound_path(name, film.dir))]
        ms = max(0, int(t * 1000))
        chains.append(f"[{i}:a]aresample=48000,aformat=channel_layouts=stereo,volume={volume},adelay={ms}|{ms}[s{i}]")
    labels = "".join(f"[s{i}]" for i in range(len(sounds)))
    chains.append(f"{labels}amix=inputs={len(sounds)}:duration=longest:normalize=0,apad=whole_dur={film.duration}[a]")
    cmd = ["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", ";".join(chains), "-map", "[a]", str(out)]
    subprocess.run(cmd, check=True)


def open_app(folder: Path) -> None:
    """Open CapCut and show the layers beside it."""
    if installed():
        subprocess.run(["open", "-a", str(APP)], check=False)
    if sys.platform == "darwin":
        subprocess.run(["open", "-R", str(folder / "1-picture.mp4")], check=False)
