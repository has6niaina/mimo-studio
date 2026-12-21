"""Characters: who plays in a video, described in a ``character.json`` file.

A character changes how an actor looks, never how it moves: every character shares the same
skeleton (:mod:`mimo.rig`), so every pose, action, emote and effect works with every character,
including the ones you draw yourself as images.

Where characters are found, by name:

1. ``"characters"`` in the scene file (a character written inline);
2. ``<project>/characters/<name>/character.json``;
3. ``characters/<name>/character.json`` in Mimo Studio (the built-in cast).

See ``docs/characters.md`` for the file format.
"""

from __future__ import annotations

import copy
import difflib
import json
from pathlib import Path

from PIL import Image

from mimo import casting, doodle, figure, rig
from mimo.paths import ROOT, config

CHARACTERS_DIR = ROOT / "characters"
THEME_BASE = "mimo"  # "base": "mimo" starts from the theme's own Mimo

TOP_KEYS = {
    "name", "description", "base", "size", "body", "skin", "line", "hair", "hat", "top", "bottom", "shoes",
    "hands", "face", "accessories", "style", "shadow", "images", "image_face", "notes", "voice",
}  # fmt: skip
BODY_KEYS = dict(head="head_k", torso="torso_k", neck="neck_k", arms="arm_k", legs="leg_k", shoulders="shoulder_w",
                 hips="hip_w", line="line_k", hands="hand_k", feet="foot_k")  # fmt: skip
FACE_KEYS = {"shine", "brows", "blush", "lashes", "glasses", "beard", "mustache", "earrings", "mouth", "oval_eyes"}
ACCESSORY_KEYS = {"tie", "bow", "backpack"}
COLOR_KEYS = {"skin", "line", "shoes", "blush", "beard", "mustache", "earrings", "mouth", "tie", "bow", "backpack"}
PROPORTIONS = ("head_k", "torso_k", "neck_k", "shoulder_w", "hip_w", "gloves", "shine", "brows")
NONE = ("none", "no", None, False)


class CharacterError(ValueError):
    """A character file that cannot be used."""


def parse_color(value, where: str = "colour"):
    """``"#e8506a"``, ``"e8506a"`` or ``[232, 80, 106]`` -> an RGB tuple."""
    if isinstance(value, (list, tuple)) and len(value) in (3, 4) and all(isinstance(v, int) for v in value):
        return tuple(max(0, min(255, v)) for v in value[:3])
    if isinstance(value, str):
        text = value.strip().lstrip("#")
        if len(text) == 3:
            text = "".join(c * 2 for c in text)
        if len(text) == 6:
            try:
                return tuple(int(text[i : i + 2], 16) for i in (0, 2, 4))
            except ValueError:
                pass
    raise CharacterError(f'{where}: {value!r} is not a colour (use "#rrggbb" or [r, g, b])')


def _styled(value, styles, where: str, default_style: str):
    """A ``{"style": ..., "color": ...}`` entry (or a bare colour or style) -> (style, colour)."""
    if value in NONE or value == "none":
        return "none", None
    if isinstance(value, str) and value in styles:
        return value, None
    if isinstance(value, dict):
        style = value.get("style", default_style)
        if style not in styles and style != "none":
            raise CharacterError(
                f"{where}.style: unknown {style!r}.{_suggest(style, styles)} Styles: {', '.join(styles)}"
            )
        color = parse_color(value["color"], f"{where}.color") if value.get("color") is not None else None
        return style, color
    return default_style, parse_color(value, where)


def _suggest(word, choices) -> str:
    close = difflib.get_close_matches(str(word), list(choices), n=1)
    return f" Did you mean {close[0]!r}?" if close else ""


def _check_voice(voice) -> None:
    if voice is None:
        return
    if not isinstance(voice, dict):
        raise CharacterError('voice: expected {"gender": "female", "age": "old"}')
    for key, value in voice.items():
        if key not in casting.VOICE_KEYS:
            raise CharacterError(f"voice.{key}: unknown.{_suggest(key, casting.VOICE_KEYS)}")
        choices = {"gender": casting.GENDERS, "age": casting.AGES, "effect": casting.EFFECTS}.get(key)
        if choices and value not in choices:
            raise CharacterError(f"voice.{key}: use {', '.join(choices)}, got {value!r}")


def flatten(spec: dict) -> dict:
    """The look keys of :mod:`mimo.figure` described by a character file (``None`` removes a key)."""
    look: dict = {}
    for key, value in (spec.get("body") or {}).items():
        if key not in BODY_KEYS:
            raise CharacterError(f"body.{key}: unknown.{_suggest(key, BODY_KEYS)} Keys: {', '.join(BODY_KEYS)}")
        if not isinstance(value, (int, float)) or not 0 <= value <= 4:
            raise CharacterError(f"body.{key}: expected a number between 0 and 4, got {value!r}")
        look[BODY_KEYS[key]] = float(value)
    if "skin" in spec:
        look["skin"] = parse_color(spec["skin"], "skin")
    if "line" in spec:
        look["line"] = parse_color(spec["line"], "line")
    if "hair" in spec:
        style, color = _styled(spec["hair"], figure.HAIR_STYLES, "hair", "short")
        if style in ("none", "curl"):
            look.update(hair=None, hair_style=None, curl=style == "curl")
        else:
            look.update(hair=color or True, hair_style=style, curl=False)
    if "hat" in spec:
        style, color = _styled(spec["hat"], figure.HAT_STYLES, "hat", "beanie")
        look.update(hat=None, hat_style=None) if style == "none" else look.update(
            hat=color or (figure.GOLD if style == "crown" else (60, 60, 70)), hat_style=style
        )
    if "top" in spec:
        style, color = _styled(spec["top"], (*figure.TOP_STYLES, "tunic"), "top", "tshirt")
        look.update(shirt=None, top_style=None, tunic=None, doodle_top=None)
        if style == "tunic":
            look["tunic"] = color or (224, 152, 62)
        elif style == "barrel":  # hollow: the skin colour unless it has its own
            look.update(top_style=style, barrel=color)
        elif style in doodle.TOPS:  # white unless it has a colour
            look.update(top_style=style, doodle_top=color)
        elif style != "none":
            look.update(shirt=color or (240, 240, 236), top_style=style)
    if "bottom" in spec:
        style, color = _styled(spec["bottom"], figure.BOTTOM_STYLES, "bottom", "pants")
        look.update(pants=None, bottom_style=None) if style == "none" else look.update(
            pants=color or (64, 98, 168), bottom_style=style
        )
    if "shoes" in spec:
        shoes = spec["shoes"]
        look["shoes"] = None if shoes in NONE else True if shoes == "line" else parse_color(shoes, "shoes")
    if "hands" in spec:
        if spec["hands"] not in ("fingers", "gloves", "dots", "loops"):
            raise CharacterError(f'hands: use "fingers", "gloves", "dots" or "loops", got {spec["hands"]!r}')
        look["fingers"] = spec["hands"] == "fingers"
        look["gloves"] = spec["hands"] == "gloves"
    if "style" in spec:
        if spec["style"] not in ("classic", "cartoon", "doodle"):
            raise CharacterError(f'style: use "classic", "cartoon" or "doodle", got {spec["style"]!r}')
        look["doodle"] = spec["style"] == "doodle"
        look["cartoon"] = spec["style"] != "classic"  # doodles are cartoons too: front view, curved limbs
        look["arm_out"] = {"classic": 0.0, "cartoon": 0.19, "doodle": 0.3}[spec["style"]]
    if "shadow" in spec:
        look["shadow"] = bool(spec["shadow"])
    for group, keys in (("face", FACE_KEYS), ("accessories", ACCESSORY_KEYS)):
        for key, value in (spec.get(group) or {}).items():
            if key not in keys:
                raise CharacterError(f"{group}.{key}: unknown.{_suggest(key, keys)} Keys: {', '.join(sorted(keys))}")
            target = "mouth_fill" if key == "mouth" else key
            if value in NONE:
                look[target] = None
            elif key in COLOR_KEYS or (key == "glasses" and value is not True):
                look[target] = parse_color(value, f"{group}.{key}")
            else:
                look[target] = bool(value)
    if "image_face" in spec:
        if spec["image_face"] not in ("image", "draw"):
            raise CharacterError(f'image_face: use "image" or "draw", got {spec["image_face"]!r}')
        look["face"] = spec["image_face"]
    return look


class Character:
    """A loaded character: its look (merged with the theme at render time) and its images."""

    def __init__(self, name: str, spec: dict, folder: Path, resolve=None):
        unknown = set(spec) - TOP_KEYS
        if unknown:
            key = sorted(unknown)[0]
            raise CharacterError(f"{key!r}: unknown key.{_suggest(key, TOP_KEYS)} Keys: {', '.join(sorted(TOP_KEYS))}")
        self.name = name
        self.title = spec.get("name", name)
        self.description = spec.get("description", "")
        self.spec, self.folder = spec, Path(folder)
        self.look = flatten(spec)
        _check_voice(spec.get("voice"))
        self.base = None
        base = spec.get("base")
        if base and base != THEME_BASE:
            if base == name:
                raise CharacterError(f"base: a character cannot be based on itself ({name!r})")
            self.base = (resolve or find)(base)
        self.from_theme = base == THEME_BASE or (self.base is not None and self.base.from_theme)
        size = spec.get("size", self.base.size if self.base else 1.0)
        if not isinstance(size, (int, float)) or not 0.2 <= size <= 3:
            raise CharacterError(f"size: expected a number between 0.2 and 3, got {size!r}")
        self.size = float(size)
        self.images, self.image_opts = self._load_images(spec.get("images") or {})

    def _load_images(self, entries: dict):
        images, opts = {}, {}
        if self.base:
            images.update(self.base.images)
            opts.update(self.base.image_opts)
        for part, entry in entries.items():
            if part not in figure.IMAGE_PARTS:
                parts = ", ".join(figure.IMAGE_PARTS)
                raise CharacterError(f"images.{part}: unknown part.{_suggest(part, figure.IMAGE_PARTS)} Parts: {parts}")
            if isinstance(entry, str):
                entry = {"file": entry}
            path = self.folder / entry.get("file", "")
            if not path.is_file():
                raise CharacterError(f"images.{part}: file not found: {path}")
            try:
                images[part] = Image.open(path).convert("RGBA")
            except OSError as exc:
                raise CharacterError(f"images.{part}: cannot read {path}: {exc}") from None
            opts[part] = {k: float(v) for k, v in entry.items() if k in ("scale", "overlap")}
        if any(p in images for p in ("upper_arm", "forearm")) and not all(
            p in images for p in ("upper_arm", "forearm")
        ):
            raise CharacterError("images: give both upper_arm and forearm, or neither")
        if any(p in images for p in ("thigh", "shin")) and not all(p in images for p in ("thigh", "shin")):
            raise CharacterError("images: give both thigh and shin, or neither")
        if any(p.startswith("head_") for p in images) and "head" not in images:
            raise CharacterError('images: head variants (head_blink, head_talk ...) need a plain "head" image too')
        return images, opts

    def look_for(self, theme) -> dict:
        """The full look of this character in ``theme``: theme defaults, base character, then its own keys."""
        if self.base:
            look = self.base.look_for(theme)
        elif self.from_theme:
            look = dict(theme.look)
        else:
            look = {k: theme.look[k] for k in PROPORTIONS if k in theme.look}
            look["curl"] = False
        for key, value in self.look.items():
            if value is None:
                look.pop(key, None)
            else:
                look[key] = value
        if self.images:
            look["images"], look["image_opts"] = self.images, self.image_opts
        return look


# ----------------------------------------------------------------------------- finding characters


_LOADED: dict = {}


def load_file(path: Path, resolve=None) -> Character:
    """Load ``character.json`` (cached until the file changes)."""
    path = Path(path)
    key = (str(path.resolve()), path.stat().st_mtime)
    if key not in _LOADED:
        try:
            spec = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise CharacterError(f"{path}: invalid JSON, line {exc.lineno}: {exc.msg}") from None
        _LOADED[key] = Character(path.parent.name, spec, path.parent, resolve)
    return _LOADED[key]


def builtin_names() -> list[str]:
    return sorted(p.parent.name for p in CHARACTERS_DIR.glob("*/character.json"))


def find(name: str, inline: dict | None = None, project_dir=None) -> Character:
    """The character called ``name``: inline in the scene, in the project, or built in."""

    def resolve(other):
        return find(other, inline, project_dir)

    if inline and name in inline:
        spec = inline[name]
        if not isinstance(spec, dict):
            raise CharacterError(f"characters.{name}: expected an object")
        return Character(name, spec, Path(project_dir or "."), resolve)
    folders = []
    if project_dir is not None:
        folders.append(Path(project_dir) / "characters" / name)
    folders.append(CHARACTERS_DIR / name)
    path = Path(name)
    if path.suffix == ".json":
        folders.insert(0, path.parent)
    elif "/" in name or "\\" in name:
        folders.insert(0, Path(project_dir or ".") / path)
    for folder in folders:
        file = folder if folder.suffix == ".json" else folder / "character.json"
        if folder.suffix != ".json" and file.is_file():
            return load_file(file, resolve)
        if path.suffix == ".json" and (folder / path.name).is_file():
            return load_file(folder / path.name, resolve)
    known = sorted(set(builtin_names()) | set(inline or {}))
    raise CharacterError(f"unknown character {name!r}.{_suggest(name, known)} Characters: {', '.join(known)}")


def default_name(spec: dict | None = None) -> str:
    """Who plays an actor without a ``character``: the scene file's choice, then ``config.json``, then Mimo."""
    return (spec or {}).get("character") or config().get("character") or THEME_BASE


def with_default(spec: dict) -> dict:
    """A copy of a scene file where every actor has a ``character``."""
    name = default_name(spec)

    def complete(scene: dict) -> dict:
        actors = {who: {**actor, "character": actor.get("character") or name}
                  for who, actor in (scene.get("actors") or {}).items()}  # fmt: skip
        return {**scene, "actors": actors}

    return {**spec, "scenes": [complete(scene) for scene in spec["scenes"]]}


def cast_of(spec: dict, project_dir) -> dict:
    """Every character used by a scene file, by name."""
    inline = spec.get("characters") or {}
    names = {
        actor["character"]
        for scene in spec.get("scenes", [])
        if isinstance(scene, dict)
        for actor in (scene.get("actors") or {}).values()
        if isinstance(actor, dict) and actor.get("character")
    }
    return {name: find(name, inline, project_dir) for name in sorted(names)}


# ----------------------------------------------------------------------------- model sheet

SHEET_POSES = (
    "neutral", "happy", "sad", "angry", "surprised", "scared", "think", "laugh", "cry", "point", "point_up",
    "present", "shrug", "victory", "hands_on_hips", "arms_crossed", "facepalm", "tired", "push", "carry", "crouch",
    "sit", "kneel", "leap", "hello", "panic", "rage", "despair", "shock", "love",
)  # fmt: skip
SHEET_MOVES = (
    ("walk", (0.15, 0.35, 0.55), {"to": 700}), ("run", (0.12, 0.3), {"to": 800}), ("jump", (0.1, 0.35, 0.6), {}),
    ("celebrate", (0.35, 0.8), {}), ("dance", (0.3, 0.6, 0.95), {}), ("fall", (0.2, 0.45, 1.0), {}),
    ("bow", (0.5,), {}), ("nod", (0.15,), {}), ("headshake", (0.2,), {}), ("wave", (0.4,), {}),
    ("talk", (0.05, 0.12), {}),
)  # fmt: skip


def sheet(character: Character, theme, out, emotes=("idea", "!", "?", "heart", "music")):
    """A model sheet: the character in every pose and in the main moves, to check it before a video."""
    from PIL import ImageDraw

    from mimo import encode, languages
    from mimo.scene import Scene
    from mimo.text import paste_text
    from mimo.timing import Clock

    theme = theme.variant("studio")
    cells = [(name, None, None) for name in SHEET_POSES]
    cells += [(f"{move} {i + 1}", move, (t, extra)) for move, times, extra in SHEET_MOVES for i, t in enumerate(times)]
    cells += [(f"emote {e}", "emote", (0.6, {"emote": e})) for e in emotes]
    cells.append(("blink", "blink", None))
    cols, cell_w, cell_h = 9, 240, 330
    rows = (len(cells) + cols - 1) // cols
    head = 110
    board = Image.new("RGB", (cols * cell_w, head + rows * cell_h), (250, 250, 246))
    size = 150 * character.size
    for i, (label, move, extra) in enumerate(cells):
        actor = {"character": character.name, "x": 540}
        actions, t = [], 0.0
        if move is None:
            actor["pose"] = label
        elif move == "blink":
            actor["blink"] = False
            actor["pose"] = {"base": "neutral", "eyes": "blink"}
        else:
            t, params = extra
            actions = [{"at": 0.0, "who": "mimo", "do": move, **params}]
        camera = {"center": [540, 1250 - size * 1.75], "zoom": 1.45 / character.size}
        spec = {"start": 0, "decor": "studio", "camera": camera, "actors": {"mimo": dict(actor, idle=False)},
                "actions": actions}  # fmt: skip
        scene = Scene(spec, Clock([], 3.0), 0, 0.0, theme, languages.get("en"), cast={character.name: character})
        img = encode.new_canvas(scene.theme.bg_color)
        background = scene.theme.background()
        if background is not None:
            img.paste(background)
        if move in ("walk", "run"):  # keep the walker in the middle of the cell
            st = scene.actor_state("mimo", t)
            scene.cam0 = (st["x"], scene.cam0[1], scene.cam0[2])
        scene.draw(img, t)
        small = img.resize((1080, 1920), Image.LANCZOS).crop((540 - 300, 960 - 420, 540 + 300, 960 + 420))
        small = small.resize((cell_w - 6, cell_h - 6), Image.LANCZOS)
        ImageDraw.Draw(small).text((8, 6), label, fill=(200, 40, 40))
        board.paste(small, (3 + (i % cols) * cell_w, head + 3 + (i // cols) * cell_h))
    title = f"{character.title}  ({character.name})"
    k = 1 / encode.SS  # paste_text expects supersampled canvases
    paste_text(board, title, 24 * k, 38 * k, 44, (30, 30, 34), anchor="lm", weight=2, scale=k)
    if character.description:
        paste_text(board, character.description, 24 * k, 82 * k, 26, (110, 110, 110), anchor="lm", scale=k)
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    board.save(out, quality=90)
    return out


def portrait(character: Character, size: int = 320):
    """A square picture of a character, cheerful, on a plain background."""
    from PIL import Image

    from mimo import encode, languages, themes
    from mimo.scene import Scene
    from mimo.timing import Clock

    k = character.size
    camera = {"center": [540, 1250 - 150 * k * 1.78], "zoom": (1.5 if k <= 1 else 1.2) / k}
    look = character.look_for(themes.get("pop"))
    if look.get("doodle"):  # the whole character, from the hat to the feet
        joints = rig.place(rig.NEUTRAL, 150 * k, 540, 1250, 1, look)
        room = 1.95 if look.get("hat") else 1.45
        top = joints["head"][1] - room * rig.HEAD_R * 150 * k * look.get("head_k", 1.0)
        camera = {"center": [540, (1262 + top) / 2], "zoom": 590 / (1262 - top)}
    spec = {"start": 0, "decor": "studio", "camera": camera,
            "actors": {"a": {"character": character.name, "x": 540, "pose": "hello", "idle": False}}}  # fmt: skip
    scene = Scene(
        spec, Clock([], 2.0), 0, 0.0, themes.get("pop"), languages.get("en"), cast={character.name: character}
    )
    img = encode.new_canvas((232, 236, 244))
    scene.theme = copy.copy(scene.theme)  # themes are shared: change a copy
    scene.theme.ground = lambda *args: None
    scene.draw(img, 0.5)
    side = 640 * encode.SS
    left, top = (img.width - side) // 2, (img.height - side) // 2
    return img.crop((left, top, left + side, top + side)).resize((size, size), Image.LANCZOS)
