"""The scene file format: normalisation of older French keys, and validation with clear messages.

:func:`normalize` returns a copy of a scene file that uses only the English keys documented in
``docs/scene-format.md``. Files written for earlier, French-only versions (``texte``, ``acteurs``,
``fait``...) keep working.

:func:`validate` returns a list of :class:`Issue`, each with a location such as
``scenes[2].actions[4]`` and, when possible, a "did you mean" suggestion.
"""

from __future__ import annotations

import copy
import difflib
import inspect
import json
from dataclasses import dataclass
from pathlib import Path

from mimo import characters, effects, fonts, languages, poses, props, stroll, themes
from mimo.easing import EASINGS
from mimo.music import MOODS
from mimo.paths import SOUNDS_DIR

# ----------------------------------------------------------------------------- vocabulary

TOP_KEYS = {
    "title", "notes", "text", "voice", "language", "rate", "output", "theme", "music", "captions",
    "end_silence", "transition_sound", "transition", "speaker", "character", "characters", "scenes",
    "$schema", "dialogue",
}  # fmt: skip
LINE_KEYS = {"who", "text"}
MUSIC_KEYS = {"file", "mood", "volume"}
CAPTION_KEYS = {"y", "size", "highlight", "enabled", "max_width"}
SCENE_KEYS = {
    "start", "decor", "backdrop", "ground", "camera", "actors", "objects", "actions", "transition", "travel", "light",
    "shot",
}  # fmt: skip
CAMERA_KEYS = {"zoom", "center"}
ACTOR_KEYS = {"x", "facing", "pose", "size", "ground", "hidden", "speaks", "idle", "blink", "character"}
OBJECT_KEYS = {"type", "x", "y", "angle", "scale", "front"}
ACTION_KEYS = {
    "at", "who", "do", "duration", "to", "path", "reverse", "speed", "backwards", "smooth", "pose", "hold",
    "value", "facing", "height", "target", "arm", "from", "format", "decimal_comma", "text", "color", "actor",
    "limb", "offset", "sound", "sound_at", "volume", "zoom", "center", "arc", "angle", "scale", "strength",
    "ground", "ease", "emote", "count", "turns", "direction", "blend", "x", "y", "light",
}  # fmt: skip

ACTOR_ACTIONS = {
    "walk", "run", "pose", "look", "face", "hop", "jump", "shake", "wave", "talk", "reach", "show", "hide", "emote",
    "nod", "headshake", "dance", "celebrate", "fall", "get_up", "bow",
}  # fmt: skip
OBJECT_ACTIONS = {
    "appear", "pop", "drop", "move", "rotate", "scale", "shake", "vanish", "erase", "count", "text", "color",
    "attach", "detach", "show", "hide", "pulse", "spin", "wiggle", "float", "bounce", "follow",
}  # fmt: skip
CAMERA_ACTIONS = {"zoom", "shake", "follow", "punch"}
FX_ACTIONS = {*effects.PARTICLES, "light"}
# Only the stroll theme uses them: what the characters do while the place moves, the light and the framing.
SCENE_CHOICES = {"travel": tuple(stroll.SPEEDS), "light": tuple(stroll.LIGHTS), "shot": ("wide", "close")}
TRANSITIONS = {"cut", "fade", "wipe", "slide", "zoom", "circle"}
LIMBS = {
    "head", "neck", "shoulder", "hip", "elbow1", "elbow2", "hand1", "hand2", "knee1", "knee2", "foot1", "foot2",
}  # fmt: skip
COLORS = {"ink", "dim", "accent", "red", "green", "blue", "bg"}

# Keys used by earlier, French-only versions.
FR_TOP = {
    "titre": "title", "texte": "text", "voix": "voice", "langue": "language", "debit": "rate", "sortie": "output",
    "style": "theme", "musique": "music", "sous_titres": "captions", "fin_silence": "end_silence",
    "son_transition": "transition_sound",
}  # fmt: skip
FR_MUSIC = {"fichier": "file"}
FR_CAPTIONS = {"taille": "size", "surligne": "highlight", "actifs": "enabled"}
FR_SCENE = {"debut": "start", "sol": "ground", "acteurs": "actors", "objets": "objects"}
FR_CAMERA = {"centre": "center"}
FR_ACTOR = {"sens": "facing", "taille": "size", "sol": "ground", "cache": "hidden"}
FR_OBJECT = {
    "echelle": "scale", "devant": "front", "texte": "text", "taille": "size", "couleur": "color",
    "longueur": "length", "courbe": "curve", "symbole": "symbol", "allumee": "lit", "vitesse": "speed",
    "marches": "steps", "largeur": "width", "hauteur": "height", "forme": "shape", "niveau": "level",
    "ferme": "closed", "epaisseur": "thickness",
}  # fmt: skip
FR_ACTION = {
    "a": "at", "à": "at", "qui": "who", "fait": "do", "duree": "duration", "vers": "to", "chemin": "path",
    "inverse": "reverse", "vitesse": "speed", "recule": "backwards", "doux": "smooth", "tenir": "hold",
    "valeur": "value", "sens": "facing", "hauteur": "height", "cible": "target", "bras": "arm", "de": "from",
    "jusqua": "to", "virgule": "decimal_comma", "texte": "text", "couleur": "color", "acteur": "actor",
    "membre": "limb", "decalage": "offset", "son": "sound", "son_a": "sound_at", "centre": "center",
    "echelle": "scale", "force": "strength", "sol": "ground",
}  # fmt: skip
FR_OBJECT_TYPES = {
    "boite": "box", "texte": "text", "bulle": "bubble", "fleche": "arrow", "cercle": "circle", "piece": "coin",
    "coeur": "heart", "ampoule": "bulb", "nuage": "cloud", "horloge": "clock", "telephone": "phone",
    "porte": "door", "drapeau": "flag", "montagne": "mountain", "escalier": "stairs", "graphique": "chart",
    "coche": "check", "croix": "cross", "etoile": "star", "soleil": "sun", "arbre": "tree", "maison": "house",
    "billet": "banknote", "batterie": "battery", "cible": "target", "sol": "ground", "trait": "line",
}  # fmt: skip
FR_CHART_SHAPES = {"decroit": "decay", "ligne": "line"}

# Objects whose geometry can be walked along (``"path": "<object name>"``).
PATH_OBJECTS = {"chart", "mountain", "line"}


def _rename(d: dict, mapping: dict) -> dict:
    return {mapping.get(k, k): v for k, v in d.items()}


def _pose_value(p):
    if isinstance(p, dict):
        p = dict(p)
        if "base" in p:
            p["base"] = poses.canonical(p["base"])
        return p
    return poses.canonical(p) if isinstance(p, str) else p


def normalize(spec: dict) -> dict:
    """A copy of ``spec`` with English keys and value names only."""
    spec = _rename(copy.deepcopy(spec), FR_TOP)
    if isinstance(spec.get("music"), dict):
        spec["music"] = _rename(spec["music"], FR_MUSIC)
    if isinstance(spec.get("captions"), dict):
        caps = _rename(spec["captions"], FR_CAPTIONS)
        if "max_car" in caps:  # old limit in characters; about 28 px per character at size 52
            caps.setdefault("max_width", caps.pop("max_car") * 28)
        spec["captions"] = caps
    if spec.get("transition_sound") == "aucun":
        spec["transition_sound"] = None
    if isinstance(spec.get("dialogue"), list):  # the narration is what everybody says
        said = [str(line.get("text", "")).strip() for line in spec["dialogue"] if isinstance(line, dict)]
        spec["text"] = " ".join(filter(None, said)) or spec.get("text", "")
    scenes = []
    for scene in spec.get("scenes", []):
        if not isinstance(scene, dict):
            scenes.append(scene)
            continue
        scene = _rename(scene, FR_SCENE)
        if scene.get("decor"):
            scene["decor"] = themes.DECOR_ALIASES.get(scene["decor"], scene["decor"])
        if isinstance(scene.get("camera"), dict):
            scene["camera"] = _rename(scene["camera"], FR_CAMERA)
        actors = {}
        for name, actor in (scene.get("actors") or {}).items():
            actor = _rename(actor, FR_ACTOR)
            if "pose" in actor:
                actor["pose"] = _pose_value(actor["pose"])
            actors[name] = actor
        scene["actors"] = actors
        objects = {}
        for name, obj in (scene.get("objects") or {}).items():
            obj = _rename(obj, FR_OBJECT)
            obj["type"] = FR_OBJECT_TYPES.get(obj.get("type", "text"), obj.get("type", "text"))
            if obj["type"] == "chart" and "shape" in obj:
                obj["shape"] = FR_CHART_SHAPES.get(obj["shape"], obj["shape"])
            objects[name] = obj
        scene["objects"] = objects
        actions = []
        for action in scene.get("actions") or []:
            action = _rename(action, FR_ACTION)
            if "pose" in action:
                action["pose"] = _pose_value(action["pose"])
            if action.get("sound") == "aucun":
                action["sound"] = "none"
            actions.append(action)
        scene["actions"] = actions
        scenes.append(scene)
    spec["scenes"] = scenes
    return spec


# ----------------------------------------------------------------------------- validation


@dataclass
class Issue:
    level: str  # "error" or "warning"
    where: str
    message: str

    def __str__(self) -> str:
        return f"{self.level:7} {self.where}: {self.message}"


def _suggest(word, options) -> str:
    close = difflib.get_close_matches(str(word), sorted(options), n=1)
    return f" Did you mean {close[0]!r}?" if close else ""


def object_params(kind: str) -> set:
    """Parameters accepted by an object type, besides the common position keys."""
    sig = inspect.signature(props.BUILDERS[kind])
    return {p.name for p in sig.parameters.values() if p.kind == p.POSITIONAL_OR_KEYWORD and p.name != "t"}


class _Checker:
    def __init__(self, spec: dict, base_dir: Path, theme_name: str | None):
        self.spec = spec
        self.base_dir = base_dir
        self.theme_name = theme_name
        self.issues: list[Issue] = []

    def error(self, where, message):
        self.issues.append(Issue("error", where, message))

    def warn(self, where, message):
        self.issues.append(Issue("warning", where, message))

    def keys(self, where, d, allowed):
        if not isinstance(d, dict):
            self.error(where, f"expected an object {{...}}, got {type(d).__name__}")
            return False
        for key in d:
            if key not in allowed:
                self.error(where, f"unknown key {key!r}.{_suggest(key, allowed)}")
        return True

    def number(self, where, value, name):
        if value is not None and not isinstance(value, (int, float)):
            self.error(where, f"{name!r} must be a number, got {value!r}")

    def run(self) -> list[Issue]:
        spec = self.spec
        if not self.keys("file", spec, TOP_KEYS):
            return self.issues
        if not isinstance(spec.get("text"), str) or not spec["text"].strip():
            self.error("file", '"text" (the narration) is missing or empty')
        theme_name = self.theme_name or spec.get("theme")
        if theme_name:
            try:
                themes.get(theme_name)
            except SystemExit as exc:
                self.error("theme", str(exc))
        try:
            lang, _voice = languages.resolve(spec.get("language"), spec.get("voice"))
        except SystemExit as exc:
            self.error("voice", str(exc))
            lang = languages.get("en")
        self.check_music(spec.get("music"))
        self.check_captions(spec.get("captions"))
        self.check_text("text", spec.get("text") or "", lang.code)
        scenes = spec.get("scenes")
        if not isinstance(scenes, list) or not scenes:
            self.error("file", '"scenes" must be a non-empty list')
            return self.issues
        self.check_transition("transition", spec.get("transition"))
        for i, scene in enumerate(scenes):
            self.check_scene(f"scenes[{i}]", scene, lang.code)
        if spec.get("character"):
            self.check_character("character", spec["character"])
        self.check_dialogue(spec.get("dialogue"), scenes)
        speaker = spec.get("speaker")
        if speaker and not any(speaker in (sc.get("actors") or {}) for sc in scenes if isinstance(sc, dict)):
            self.error("speaker", f"no scene has an actor named {speaker!r}")
        return self.issues

    def check_dialogue(self, dialogue, scenes):
        if dialogue is None:
            return
        if not isinstance(dialogue, list) or not dialogue:
            self.error("dialogue", 'must be a non-empty list of {"who", "text"}')
            return
        names = [n for sc in scenes if isinstance(sc, dict) for n in sc.get("actors") or {}]
        for i, line in enumerate(dialogue):
            where = f"dialogue[{i}]"
            if not self.keys(where, line, LINE_KEYS):
                continue
            if not isinstance(line.get("text"), str) or not line["text"].strip():
                self.error(where, '"text" is missing or empty')
            if line.get("who") != "narrator" and line.get("who") not in names:
                close = _suggest(line.get("who"), [*names, "narrator"])
                self.error(where, f'"who" must be narrator or an actor of a scene, got {line.get("who")!r}.{close}')

    def check_transition(self, where, value):
        if value is None:
            return
        kind = value.get("type", "fade") if isinstance(value, dict) else value
        if kind not in TRANSITIONS:
            names = ", ".join(sorted(TRANSITIONS))
            self.error(where, f"unknown transition {kind!r}.{_suggest(kind, TRANSITIONS)} Transitions: {names}")

    def check_choice(self, where, key, value, options):
        if value is not None and value not in options:
            self.error(where, f"unknown {key} {value!r}.{_suggest(value, options)} Possible: {', '.join(options)}")

    def check_music(self, music):
        if music is None:
            return
        if self.keys("music", music, MUSIC_KEYS):
            mood = music.get("mood")
            if mood is not None and mood not in MOODS:
                self.error("music", f"unknown mood {mood!r}.{_suggest(mood, MOODS)} Moods: {', '.join(MOODS)}")
            if not music.get("file"):
                if mood is None:
                    self.error("music", 'give a "mood" or a "file"')
            elif not (self.base_dir / music["file"]).exists():
                self.error("music", f"file not found: {music['file']} (relative to the scene file)")

    def check_captions(self, caps):
        if caps is None:
            return
        if self.keys("captions", caps, CAPTION_KEYS):
            for name in ("y", "size", "max_width"):
                self.number("captions", caps.get(name), name)
            y = caps.get("y")
            if isinstance(y, (int, float)) and y > 1550:
                self.warn("captions", f"y={y} is low: TikTok and Shorts buttons cover the bottom of the screen")

    def check_text(self, where, text, language):
        if not isinstance(text, str) or not text:
            return
        script = fonts.script_of(text, language)
        try:
            fonts.font(40, 1, script)
        except SystemExit as exc:
            self.error(where, str(exc).replace("\n", " "))
        if fonts.needs_shaping(script) and not fonts.shaping_available():
            self.warn(
                where,
                f"{script} text needs the FriBiDi and Raqm libraries to be drawn correctly; see docs/languages.md",
            )

    def check_scene(self, where, scene, language):
        if not self.keys(where, scene, SCENE_KEYS):
            return
        self.check_transition(where + ".transition", scene.get("transition"))
        decor = scene.get("decor")
        if decor and decor not in themes.decor_names():
            self.error(where, themes.unknown_decor(decor))
        for key, options in SCENE_CHOICES.items():
            self.check_choice(where, key, scene.get(key), options)
        backdrop = scene.get("backdrop")
        if backdrop is not None and (not isinstance(backdrop, str) or not backdrop.strip()):
            self.error(where, '"backdrop" must be a short description of the place, or an image file name')
        if isinstance(scene.get("camera"), dict):
            self.keys(where + ".camera", scene["camera"], CAMERA_KEYS)
        actors = scene.get("actors") or {}
        objects = scene.get("objects") or {}
        for name, actor in actors.items():
            w = f"{where}.actors.{name}"
            if self.keys(w, actor, ACTOR_KEYS):
                for key in ("x", "size", "ground"):
                    self.number(w, actor.get(key), key)
                self.check_pose(w, actor.get("pose"))
                if actor.get("character"):
                    self.check_character(w + ".character", actor["character"])
        for name, obj in objects.items():
            self.check_object(f"{where}.objects.{name}", name, obj, language)
        clash = set(actors) & set(objects)
        if clash:
            self.error(where, f"names used for both an actor and an object: {sorted(clash)}")
        for i, action in enumerate(scene.get("actions") or []):
            self.check_action(f"{where}.actions[{i}]", action, actors, objects)

    def check_character(self, where, name):
        if not isinstance(name, str):
            self.error(where, f"expected a character name, got {name!r}")
            return
        try:
            characters.find(name, self.spec.get("characters") or {}, self.base_dir)
        except characters.CharacterError as exc:
            self.error(where, str(exc))

    def check_pose(self, where, pose):
        if pose is None:
            return
        name = pose.get("base", "neutral") if isinstance(pose, dict) else pose
        if name not in poses.POSES:
            self.error(where, poses.unknown(name))

    def check_object(self, where, name, obj, language):
        if not isinstance(obj, dict):
            self.error(where, "expected an object {...}")
            return
        kind = obj.get("type", "text")
        if kind not in props.BUILDERS:
            self.error(where, f"unknown object type {kind!r}.{_suggest(kind, props.BUILDERS)}")
            return
        allowed = OBJECT_KEYS | object_params(kind)
        self.keys(where, obj, allowed)
        for key in ("x", "y", "angle", "scale"):
            self.number(where, obj.get(key), key)
        x, y = obj.get("x", 540), obj.get("y", 960)
        if isinstance(x, (int, float)) and isinstance(y, (int, float)) and not (-150 <= x <= 1230 and -50 <= y <= 1970):
            self.warn(where, f"position ({x}, {y}) is outside the 1080 x 1920 frame")
        if obj.get("color") and obj["color"] not in COLORS:
            self.error(where, f"unknown color {obj['color']!r}. Colors: {', '.join(sorted(COLORS))}")
        for key in ("text", "symbol"):
            if isinstance(obj.get(key), str):
                self.check_text(where, obj[key], language)

    def check_action(self, where, action, actors, objects):
        if not self.keys(where, action, ACTION_KEYS):
            return
        who, do = action.get("who"), action.get("do")
        if who is None or do is None:
            self.error(where, 'every action needs "who" and "do"')
            return
        if who == "camera":
            allowed = CAMERA_ACTIONS
        elif who == "fx":
            allowed = FX_ACTIONS
        elif who in actors:
            allowed = ACTOR_ACTIONS
        elif who in objects:
            allowed = OBJECT_ACTIONS
        else:
            known = sorted(set(actors) | set(objects) | {"camera", "fx"})
            self.error(where, f"unknown 'who' {who!r}.{_suggest(who, known)} Known: {', '.join(known)}")
            return
        if do not in allowed:
            self.error(
                where, f"{who!r} cannot do {do!r}.{_suggest(do, allowed)} Possible: {', '.join(sorted(allowed))}"
            )
        for key in ("duration", "speed", "height", "hold", "volume", "zoom", "arc", "angle", "scale", "strength"):
            self.number(where, action.get(key), key)
        if "pose" in action:
            self.check_pose(where, action["pose"])
        if action.get("ease") and action["ease"] not in EASINGS:
            self.error(
                where,
                f"unknown ease {action['ease']!r}.{_suggest(action['ease'], EASINGS)} Eases: {', '.join(EASINGS)}",
            )
        if do == "light":
            self.check_choice(where, "light", action.get("light", ""), SCENE_CHOICES["light"])
        if do == "emote" and action.get("emote", "!") not in effects.EMOTES:
            emote = action.get("emote")
            self.error(
                where, f"unknown emote {emote!r}.{_suggest(emote, effects.EMOTES)} Emotes: {' '.join(effects.EMOTES)}"
            )
        if who == "camera" and do == "follow" and action.get("target") not in actors:
            self.error(where, f"camera follow needs an actor 'target', got {action.get('target')!r}")
        if action.get("actor") and who == "fx" and action["actor"] not in actors:
            self.error(where, f"'actor' {action['actor']!r} is not an actor of this scene")
        if do == "follow" and who in objects and action.get("path") is None:
            self.error(where, "follow needs a 'path' (the name of a chart, mountain or line object)")
        if "path" in action:
            path = action["path"]
            if path not in objects:
                self.error(where, f"path {path!r} is not an object of this scene")
            elif objects[path].get("type") not in PATH_OBJECTS:
                self.error(where, f"path {path!r} must be one of: {', '.join(sorted(PATH_OBJECTS))}")
        target = action.get("target")
        if isinstance(target, str) and target not in objects and who != "camera":
            self.error(where, f"target {target!r} is not an object of this scene")
        if do == "attach":
            if action.get("actor") not in actors:
                self.error(where, f"attach needs an existing 'actor', got {action.get('actor')!r}")
            if action.get("limb", "hand1") not in LIMBS:
                self.error(where, f"unknown limb {action.get('limb')!r}. Limbs: {', '.join(sorted(LIMBS))}")
        if action.get("color") and action["color"] not in COLORS:
            self.error(where, f"unknown color {action['color']!r}. Colors: {', '.join(sorted(COLORS))}")
        sound = action.get("sound")
        if sound and sound != "none" and not (SOUNDS_DIR / sound).exists() and not (self.base_dir / sound).exists():
            names = [p.name for p in SOUNDS_DIR.glob("*.ogg")]
            self.error(where, f"sound file not found: {sound!r}.{_suggest(sound, names)}")


def validate(spec: dict, base_dir=".", theme: str | None = None) -> list[Issue]:
    """Problems found in a (normalised) scene file."""
    return _Checker(spec, Path(base_dir), theme).run()


# ----------------------------------------------------------------------------- writing


def dump(spec: dict, width: int = 110) -> str:
    """Scene file as readable JSON: nested blocks indented, each small object on one line."""

    def compact(value) -> str:
        return json.dumps(value, ensure_ascii=False, separators=(", ", ": "))

    def render(value, indent: int) -> str:
        flat = compact(value)
        if not isinstance(value, (dict, list)) or len(flat) + indent <= width and _is_leaf(value):
            return flat
        pad, inner = " " * indent, " " * (indent + 2)
        if isinstance(value, list):
            items = [inner + render(v, indent + 2) for v in value]
            return "[\n" + ",\n".join(items) + "\n" + pad + "]"
        items = [f"{inner}{json.dumps(k, ensure_ascii=False)}: {render(v, indent + 2)}" for k, v in value.items()]
        return "{\n" + ",\n".join(items) + "\n" + pad + "}"

    return render(spec, 0) + "\n"


def _is_leaf(value) -> bool:
    """True when the value holds no object or list of objects (it can sit on one line)."""
    children = value.values() if isinstance(value, dict) else value
    return not any(
        isinstance(c, dict) or (isinstance(c, list) and any(isinstance(x, dict) for x in c)) for c in children
    )
