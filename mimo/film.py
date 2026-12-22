"""A whole video: scene file -> narration -> scenes -> frames -> MP4."""

from __future__ import annotations

import bisect
import json
import math
import sys
from dataclasses import astuple
from pathlib import Path

from PIL import Image, ImageDraw

from mimo import (
    backdrops,
    captions,
    casting,
    characters,
    cinema,
    encode,
    fonts,
    languages,
    music,
    schema,
    themes,
    voice,
)
from mimo.easing import ease
from mimo.paths import config
from mimo.scene import Scene
from mimo.timing import Clock

DEFAULT_CAPTIONS = dict(y=1470, size=52, highlight=True, enabled=True, max_width=940)
TRANSITIONS = ("cut", "fade", "wipe", "slide", "zoom", "circle")


def load_spec(path) -> dict:
    """Read and normalise a scene file."""
    path = Path(path)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SystemExit(f"{path}: invalid JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}") from None
    return schema.normalize(raw)


def narration(
    folder, text: str, voice_name: str, rate: str = "+0%", lines: list | None = None
) -> tuple[list[dict], float]:
    """Word timings and length of the voice, synthesised once and cached in ``audio/``.

    ``lines`` (see :func:`mimo.casting.lines_of`) gives each character of a dialogue its own voice.
    """
    audio = Path(folder) / "audio"
    parts = [[x["who"], x["text"], astuple(x["voice"])] for x in lines or []]
    key = json.dumps([text, voice_name, rate, *parts], ensure_ascii=False)
    key_file, wav = audio / "key.json", audio / "voice.wav"
    if key_file.exists() and key_file.read_text(encoding="utf-8") == key and wav.exists():
        return json.loads((audio / "words.json").read_text(encoding="utf-8")), voice.duration_of(wav)
    key_file.unlink(missing_ok=True)
    result = voice.synth_lines(lines, audio) if lines else voice.synth(text, audio, voice=voice_name, rate=rate)
    key_file.write_text(key, encoding="utf-8")
    return result["words"], result["duration"]


class Film:
    def __init__(self, spec_path, theme: str | None = None, painter: str = "free"):
        self.path = Path(spec_path).resolve()
        self.dir = self.path.parent
        self.spec = load_spec(self.path)
        studio = config()
        self.file_theme = themes.get(self.spec.get("theme") or studio.get("theme", "pop"))
        self.theme = themes.get(theme) if theme else self.file_theme
        self.language, self.voice = languages.resolve(
            self.spec.get("language"), self.spec.get("voice"), studio.get("language", "en")
        )
        issues = schema.validate(self.spec, self.dir, theme)
        errors = [i for i in issues if i.level == "error"]
        if errors:
            raise SystemExit(f"{self.path.name} has {len(errors)} error(s):\n" + "\n".join(map(str, errors)))
        self.warnings = [i for i in issues if i.level == "warning"]

        self.spec = characters.with_default(self.spec)

        try:
            self.cast = characters.cast_of(self.spec, self.dir)
        except characters.CharacterError as exc:
            raise SystemExit(f"{self.path}: {exc}") from None
        lines = casting.lines_of(self.spec, self.cast, self.voice)
        rate = self.spec.get("rate", "+0%")
        self.words, spoken = narration(self.dir, self.spec["text"], self.voice, rate, lines)
        self.duration = round(spoken + self.spec.get("end_silence", 0.4), 2)
        clock = Clock(self.words, spoken)
        levels = voice.mouth_levels(self.dir / "audio" / "voice.wav", encode.FPS)

        def speech(t: float) -> float:
            i = int(t * encode.FPS)
            return levels[i] if 0 <= i < len(levels) else 0.0

        def talker(t: float) -> str | None:
            """Who says the word of time ``t`` in a dialogue."""
            i = bisect.bisect_right(starts, t + 0.05) - 1
            return self.words[i].get("who") if i >= 0 else None

        starts = [w["start"] for w in self.words]
        pictures = {}
        if self.theme.name == "cinema":
            pictures = {d: backdrops.paint(d, self.dir, painter) for d in backdrops.wanted(self.spec)}
        self.scenes, previous = [], 0.0
        for i, scene_spec in enumerate(self.spec["scenes"]):
            # Each scene start is searched after the previous one, so repeated words resolve in order.
            after = previous + 0.01 if i else 0.0
            scene = Scene(
                scene_spec, clock, i, after, self.theme, self.language, speaker=self.spec.get("speaker"),
                speech=speech, cast=self.cast, talker=talker if lines else None,
            )  # fmt: skip
            picture = pictures.get(scene_spec.get("backdrop"))
            if picture:
                moves = list(cinema.MOVES)
                scene.theme = scene.theme.with_picture(picture, "" if scene.actors else moves[i % len(moves)])
            if self.scenes:
                scene.follow(self.scenes[-1])
            self.scenes.append(scene)
            previous = scene.start

        caps = dict(DEFAULT_CAPTIONS, **(self.spec.get("captions") or {}))
        self.caption_opts = caps
        style = self.theme.caption

        def measure(text: str) -> float:
            return fonts.font_for(text, caps["size"], style["weight"], self.language.code).getlength(text)

        self.cues = (
            captions.build(self.words, self.spec["text"], measure, caps["max_width"], self.language)
            if caps["enabled"]
            else []
        )

    # ------------------------------------------------------------------ frames

    def scene_at(self, t: float) -> Scene:
        current = self.scenes[0]
        for scene in self.scenes:
            if scene.start <= t:
                current = scene
        return current

    def transition(self, index: int) -> tuple[str, float]:
        """(kind, seconds) of the transition into scene ``index``."""
        value = self.spec["scenes"][index].get("transition", self.spec.get("transition", "cut"))
        if isinstance(value, dict):
            return value.get("type", "fade"), value.get("duration", 0.45)
        return value or "cut", 0.45

    @staticmethod
    def _paint(scene, img, t: float):
        background = scene.theme.background_at(t - scene.start)
        if background is not None:
            img.paste(background)
        scene.draw(img, t)

    def frame(self, img, t: float):
        scene = self.scene_at(t)
        index = self.scenes.index(scene)
        kind, length = self.transition(index) if index else ("cut", 0.0)
        if kind != "cut" and t < scene.start + length:
            before = encode.new_canvas(self.scenes[index - 1].theme.bg_color)
            self._paint(self.scenes[index - 1], before, t)
            self._paint(scene, img, t)
            img.paste(_blend(kind, before, img, ease((t - scene.start) / length)))
        else:
            self._paint(scene, img, t)
        style, caps = self.theme.caption, self.caption_opts
        for cue in self.cues:
            if cue.start <= t < cue.end:
                captions.draw(
                    img, cue, t, caps["y"], caps["size"], style["color"],
                    style["highlight"] if caps["highlight"] else None, style["stroke"], style["weight"],
                    self.language.code,
                )  # fmt: skip

    # ------------------------------------------------------------------ outputs

    def all_sfx(self) -> list[tuple]:
        out = []
        for i, scene in enumerate(self.scenes):
            end = self.scenes[i + 1].start if i + 1 < len(self.scenes) else self.duration
            out += [s for s in scene.sfx() if scene.start - 0.01 <= s[1] < end]
        transition = self.spec.get("transition_sound")
        if transition:
            out += [(transition, scene.start, 0.3) for scene in self.scenes[1:]]
        return out

    def output_path(self) -> Path:
        name = self.spec.get("output") or self.dir.name + ".mp4"
        if self.theme.name != self.file_theme.name:
            name = name.replace(".mp4", f"-{self.theme.name}.mp4")
        return self.dir / name

    def render(self, quiet: bool = False, on_progress=None) -> Path:
        """Draw every frame, mix the sound and write the MP4; ``on_progress(done, total)`` follows the drawing."""
        out = self.output_path()
        picture = self.dir / f"picture-{self.theme.name}.mp4"

        def progress(done, total):
            if on_progress:
                on_progress(done, total)
            if not quiet and (done % 15 == 0 or done == total):
                bar = "#" * int(30 * done / total)
                print(f"\r  drawing [{bar:<30}] {done}/{total} frames", end="", file=sys.stderr, flush=True)

        frames = int(round(self.duration * encode.FPS))
        workers = encode.worker_count(frames)
        if workers > 1:
            encode.render_parts(picture, self.path, self.theme.name, frames, workers, progress)
        else:
            encode.render(picture, 0, frames, self.frame, self.theme.bg_color, progress)
        if not quiet:
            print(file=sys.stderr)
        tune = None
        if self.spec.get("music"):
            wish = self.spec["music"]
            file = self.dir / wish["file"] if wish.get("file") else self.dir / "audio" / f"music-{wish['mood']}.wav"
            if not wish.get("file"):
                music.write(wish["mood"], self.duration, file)
            tune = (file, wish.get("volume", 0.12 if wish.get("file") else 0.3))
        encode.mix_and_mux(
            picture, self.dir / "audio" / "voice.wav", self.all_sfx(), out, self.duration,
            music=tune, project_dir=self.dir,
        )  # fmt: skip
        picture.unlink(missing_ok=True)
        return out

    def still(self, t: float, out):
        encode.still(out, t, self.frame, self.theme.bg_color)

    def sheet(self, out, step: float = 1.0, cols: int = 8):
        """A contact sheet: one thumbnail every ``step`` seconds, with its time."""
        count = int(self.duration / step) + 1
        thumbs = []
        for i in range(count):
            t = min(i * step + 0.5 * step, self.duration - 0.05)
            img = encode.new_canvas(self.theme.bg_color)
            self.frame(img, t)
            thumb = img.resize((270, 480), Image.LANCZOS)
            ImageDraw.Draw(thumb).text((8, 6), f"{t:.1f}s", fill=(255, 90, 90))
            thumbs.append(thumb)
        rows = math.ceil(len(thumbs) / cols)
        board = Image.new("RGB", (cols * 274, rows * 484), (90, 90, 90))
        for i, thumb in enumerate(thumbs):
            board.paste(thumb, ((i % cols) * 274 + 2, (i // cols) * 484 + 2))
        board.save(out, quality=88)


def _blend(kind: str, before, after, u: float):
    """Mix two frames for a scene transition; ``u`` goes from 0 (before) to 1 (after)."""
    w, h = after.size
    if kind == "fade":
        return Image.blend(before, after, u)
    if kind == "wipe":
        out = after.copy()
        cut = int(w * u)
        out.paste(before.crop((cut, 0, w, h)), (cut, 0))
        return out
    if kind == "slide":
        out = Image.new("RGB", (w, h))
        shift = int(w * u)
        out.paste(before, (-shift, 0))
        out.paste(after, (w - shift, 0))
        return out
    if kind == "zoom":
        k = 1 + 0.5 * u
        zoomed = before.resize((int(w * k), int(h * k)), Image.BILINEAR)
        left, top = (zoomed.width - w) // 2, (zoomed.height - h) // 2
        return Image.blend(zoomed.crop((left, top, left + w, top + h)), after, u)
    if kind == "circle":
        mask = Image.new("L", (w, h), 0)
        r = math.hypot(w, h) / 2 * u
        ImageDraw.Draw(mask).ellipse((w / 2 - r, h / 2 - r, w / 2 + r, h / 2 + r), fill=255)
        return Image.composite(after, before, mask)
    return after
