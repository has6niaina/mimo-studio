"""Mend the small mistakes an AI makes in a scene file, without asking it again.

Free and small models misspell a pose, anchor an action to a word that is not spoken, or invent a key.
:func:`structure` fixes names, keys and positions; :func:`anchors` fixes the timing once the words of the
voice are known. What makes no sense is dropped: a video with one action less beats an error message.
"""

from __future__ import annotations

import copy
import difflib
import re

from mimo import characters, effects, poses, props, schema, stroll, themes
from mimo.easing import EASINGS
from mimo.music import MOODS
from mimo.paths import SOUNDS_DIR
from mimo.timing import AnchorError, Clock, plain

_EMOJI = re.compile("[\U0001f000-\U0001faff\u2600-\u27bf\ufe0f\u200d]")
_STAGE = re.compile(r"\s*(\[[^\]]*\]|\*[^*]*\*)\s*")
_ANCHOR = re.compile(r"^((?:end|fin):)?(.*?)((?:#\d+)?\s*(?:[+-]\s*\d+(?:\.\d+)?)?)$")
MIN_SCENE = 1.2  # seconds: a shorter scene is only a flash
MAX_SETS = 3  # painted places per video: each one takes time, and a short video needs no more
NUMBERS = ("x", "y", "size", "ground", "angle", "scale", "duration", "speed", "height", "hold", "volume", "zoom", "arc",
           "strength", "count")  # fmt: skip


def _near(word, options, cutoff=0.6):
    """``word`` if it is an option, else the closest one, else None."""
    options = list(options)
    if word in options:
        return word
    close = difflib.get_close_matches(str(word).lower().replace(" ", "_"), options, n=1, cutoff=cutoff)
    return close[0] if close else None


def _keys(d: dict, allowed) -> dict:
    out = {}
    for k, v in d.items():
        name = k if k in allowed else _near(k, allowed, 0.82)
        if name and name not in out and v is not None:
            out[name] = v
    return out


def _numbers(d: dict) -> None:
    for name in NUMBERS:
        v = d.get(name)
        if isinstance(v, str):
            try:
                d[name] = float(v.strip().rstrip("%"))
            except ValueError:
                del d[name]
        elif v is not None and (isinstance(v, bool) or not isinstance(v, (int, float))):
            del d[name]


def _clamp(d: dict, name: str, low: float, high: float) -> None:
    if name in d:
        d[name] = max(low, min(high, d[name]))


def _choice(d: dict, name: str, options) -> None:
    """Correct ``d[name]`` to a valid option or remove it."""
    if name in d:
        value = _near(d[name], options) if isinstance(d[name], str) else None
        if value is None:
            del d[name]
        else:
            d[name] = value


def _pose(d: dict) -> None:
    if isinstance(d.get("pose"), dict):
        base = _near(d["pose"].get("base", "neutral"), poses.POSES) or "neutral"
        d["pose"] = dict(d["pose"], base=base)
    else:
        _choice(d, "pose", poses.POSES)


def spoken(text: str) -> str:
    """The narration without emoji, stage directions and markdown."""
    text = _STAGE.sub(" ", _EMOJI.sub("", str(text)))
    return re.sub(r"\s+", " ", text.replace("_", " ").replace("#", "")).strip()


def structure(
    spec: dict,
    cast: list | None = None,
    theme: str | None = None,
    folder=".",
    pictures: list | None = None,
    nobody: bool = False,
) -> dict:
    """A copy of ``spec`` with valid names, keys and positions.

    ``cast`` are the characters the user picked and ``theme`` the look they picked: they win over the AI.
    ``pictures`` are the files the user gave, used as sets; ``nobody`` makes a video of pictures without actors.
    """
    spec = _keys(schema.normalize(copy.deepcopy(spec)), schema.TOP_KEYS)
    spec["text"] = spoken(spec.get("text", ""))
    if theme:
        spec["theme"] = theme
    _choice(spec, "theme", themes.THEMES)
    _choice(spec, "transition", schema.TRANSITIONS)
    for name in ("captions", "transition_sound", "characters", "output", "$schema"):
        spec.pop(name, None)
    if not re.fullmatch(r"[+-]\d{1,2}%", str(spec.get("rate", "+0%"))):
        del spec["rate"]
    cinema = spec.get("theme") == "cinema"
    music = spec.get("music") if isinstance(spec.get("music"), dict) else {}
    mood = _near(music.get("mood", ""), MOODS) or {"cinema": "suspense", "stroll": "calm"}.get(
        spec.get("theme"), "happy"
    )
    spec["music"] = {"mood": mood}
    known = set(characters.builtin_names())
    allowed = [c for c in cast or [] if c in known] or sorted(known)
    spec["character"] = _near(spec.get("character", ""), allowed) or allowed[0]
    roles: dict = {}

    def character_of(name: str, wish) -> str:
        """The same person keeps the same character in every scene."""
        if name not in roles:
            free = [c for c in allowed if c not in roles.values()] or allowed
            roles[name] = _near(wish or "", allowed, 0.85) or _near(name, allowed, 0.85) or free[0]
        return roles[name]

    scenes = [s for s in spec.get("scenes") or [] if isinstance(s, dict)]
    spec["scenes"] = [_scene(s, i, character_of, spec.get("theme"), folder) for i, s in enumerate(scenes)]
    if spec.get("theme") == "stroll":
        _stroll(spec["scenes"])
    if nobody:
        for scene in spec["scenes"]:
            scene["actors"] = {}
            scene["actions"] = [a for a in scene["actions"] if a["who"] in scene["objects"] or a["who"] == "camera"]
    elif cast and not any(s["actors"] for s in spec["scenes"]):  # the AI forgot the characters the user chose
        for scene in spec["scenes"]:
            for name, x, facing in zip(allowed, (300, 780), (1, -1)):
                scene["actors"][character_of(name, name)] = {"character": name, "x": x, "facing": facing}
    _dialogue(spec, roles)
    if pictures:
        _own_pictures(spec["scenes"], pictures)
    places: list[str] = []
    for scene in spec["scenes"]:
        place = scene.get("backdrop") or (places[-1] if places and cinema else None)
        if place and nobody and place not in (pictures or []) and not place.lower().startswith("illustration"):
            place = f"Illustration of {place}"
        limit = max(MAX_SETS + 3 * nobody, len(pictures or []))
        if place and place not in places and len(places) >= limit:
            place = places[-1]
        if place:
            scene["backdrop"] = place
            places = [p for p in places if p != place] + [place]  # the latest place is last
    names = [n for s in spec["scenes"] for n in s["actors"]]
    if spec.get("speaker") not in names:
        spec.pop("speaker", None)
        if names:
            spec["speaker"] = max(dict.fromkeys(names), key=names.count)
    return spec


def _own_pictures(scenes: list, pictures: list) -> None:
    """Every picture of the user is shown, in a scene of its own when there are enough scenes."""
    for scene in scenes:
        if scene.get("backdrop") not in pictures:
            scene["backdrop"] = _near(scene.get("backdrop") or "", pictures, 0.9)
    unused = [p for p in pictures if all(s.get("backdrop") != p for s in scenes)]
    seen: set = set()
    for i, scene in enumerate(scenes):
        if scene["backdrop"] is None or (scene["backdrop"] in seen and unused):
            scene["backdrop"] = unused.pop(0) if unused else pictures[i % len(pictures)]
        seen.add(scene["backdrop"])


def _dialogue(spec: dict, roles: dict) -> None:
    """Every line is said by an actor of the video or by the narrator."""
    if not isinstance(spec.get("dialogue"), list):
        spec.pop("dialogue", None)
        return
    present = [n for s in spec["scenes"] for n in s["actors"]]
    by_character = {character: name for name, character in roles.items() if name in present}
    lines = []
    for line in spec["dialogue"]:
        if not isinstance(line, dict) or not spoken(line.get("text", "")):
            continue
        who = str(line.get("who", "narrator"))
        who = by_character.get(who) or _near(who, [*present, "narrator"], 0.75) or "narrator"
        text = re.sub(rf"^\s*{re.escape(who)}\s*:\s*", "", spoken(line["text"]), flags=re.I)
        if lines and lines[-1]["who"] == who:
            lines[-1]["text"] += " " + text
        else:
            lines.append({"who": who, "text": text})
    if not lines:
        spec.pop("dialogue")
        return
    spec["dialogue"], spec["text"] = lines, " ".join(line["text"] for line in lines)
    for scene in spec["scenes"]:
        for actor in scene["actors"].values():
            actor.pop("speaks", None)


def _scene(scene: dict, index: int, character_of, theme: str | None, folder) -> dict:
    cinema, tall = theme == "cinema", theme in ("cinema", "stroll")
    scene = _keys(scene, schema.SCENE_KEYS)
    for name, options in schema.SCENE_CHOICES.items():
        _choice(scene, name, options)
    scene.pop("ground", None)
    _choice(scene, "decor", themes.decor_names())
    _choice(scene, "transition", schema.TRANSITIONS)
    if not cinema or not isinstance(scene.get("backdrop"), str) or not scene["backdrop"].strip():
        scene.pop("backdrop", None)
    if isinstance(scene.get("camera"), dict):
        scene["camera"] = _keys(scene["camera"], schema.CAMERA_KEYS)
        _numbers(scene["camera"])
        together = len(scene.get("actors") or {})
        _clamp(scene["camera"], "zoom", 0.8, 1.8 if together < 2 else 1.25)  # raised arms stay in the picture
        zoom = scene["camera"].get("zoom", 1.0)
        if not _point(scene["camera"].get("center")):
            scene["camera"].pop("center", None)
        if zoom > 1.2 or "center" in scene["camera"]:  # the feet stay above the captions, the heads in the picture
            x, y = scene["camera"].get("center", [540, 960])
            low, high = 1250 - 370 / zoom, 1250 + 100 / zoom
            scene["camera"]["center"] = [x, round(min(max(y, low), high))]
    else:
        scene.pop("camera", None)
    actors = {}
    for name, actor in list((scene.get("actors") or {}).items())[:5]:
        actor = _keys(actor if isinstance(actor, dict) else {}, schema.ACTOR_KEYS)
        actor["character"] = character_of(name, actor.get("character"))
        actor.pop("ground", None)
        _numbers(actor)
        _pose(actor)
        if actor.get("facing") not in (1, -1, None):
            actor["facing"] = -1 if str(actor["facing"]).lower() in ("left", "gauche", "-1", "-1.0") else 1
        low, high = (170, 235) if tall else (110, 210)
        actor.setdefault("size", 205 if tall else 160)
        _clamp(actor, "size", low, high)
        _clamp(actor, "x", -160, 1240)
        actors[name] = actor
    _spread(actors)
    scene["actors"] = actors
    objects = {}
    for name, obj in list((scene.get("objects") or {}).items())[:8]:
        if not isinstance(obj, dict) or name in actors:
            continue
        kind = _near(obj.get("type", "text"), props.BUILDERS)
        if not kind:
            continue
        obj = _keys(dict(obj, type=kind), schema.OBJECT_KEYS | schema.object_params(kind))
        _numbers(obj)
        _choice(obj, "color", schema.COLORS)
        _clamp(obj, "x", 90, 990)
        _clamp(obj, "y", 260, 1400)
        _clamp(obj, "scale", 0.3, 2.5)
        if kind == "text":  # keep it inside the frame: about 0.58 em per letter
            obj["text"] = str(obj.get("text", ""))
            longest = max((len(line) for line in obj["text"].split("\n")), default=1) or 1
            obj["size"] = max(30, min(obj.get("size", 70), 940 / (0.58 * longest)))
            half = obj["size"] * 0.29 * longest
            _clamp(obj, "x", min(540, 50 + half), max(540, 1030 - half))
        objects[name] = obj
    scene["objects"] = objects
    actions = [_action(a, actors, objects, folder) for a in scene.get("actions") or [] if isinstance(a, dict)]
    scene["actions"] = [a for a in actions if a]
    if index == 0:
        scene["start"] = 0
    return scene


def _stroll(scenes: list) -> None:
    """Scenes of the stroll theme: a place, a way of moving that suits the actions, and few close shots."""
    decor, legs = "street", {"fall", "get_up", "dance", "bow", "hop", "jump", "celebrate"}
    for i, scene in enumerate(scenes):
        decor = scene["decor"] = scene.get("decor") or decor
        actors, moves = scene["actors"], [a for a in scene["actions"] if a["who"] in scene["actors"]]
        if scene.get("shot") == "close" and (not actors or i in (0, len(scenes) - 1)
                                             or scenes[i - 1].get("shot") == "close"):  # fmt: skip
            del scene["shot"]
        seated = {"sit", "crouch", "sleep"} & {str(x.get("pose")) for x in (*actors.values(), *moves)}
        if seated or any(a["do"] in legs for a in moves) or not actors:
            scene["travel"] = "still"
        elif not scene.get("travel") or (len(actors) == 1 and scene.get("shot") != "close"):
            goes = any(a["do"] in ("walk", "run") for a in moves)  # alone, it walks rather than wait
            scene["travel"] = "still" if goes else "run" if scene.get("travel") == "run" else "walk"
        elif i and scenes[i - 1]["travel"] == "still" and scene.get("shot") != "close":
            scene["travel"] = "walk"  # they do not stand still for two scenes
        if len(actors) == 2:
            a, b = sorted(actors.values(), key=lambda actor: actor.get("x", 540))
            if b.get("x", 540) - a.get("x", 540) < 380:  # room for the arms
                a["x"], b["x"] = 330, 750
        if scene["travel"] == "still":
            continue
        scene["actions"] = [a for a in scene["actions"] if a not in moves or a["do"] not in ("walk", "run", "face")]
        for actor in actors.values():
            actor["x"] = max(200, min(880, actor.get("x", 480 if len(actors) == 1 else 540)))
            actor.pop("facing", None)
        _spread(actors)
    turns = any(a["do"] == "light" for scene in scenes for a in scene["actions"])
    if len(scenes) > 1 and not turns and {scene.get("light") or "cool" for scene in scenes} == {"cool"}:
        last = scenes[-1]
        last["actions"].insert(0, {"at": last.get("start", 0), "who": "fx", "do": "light", "light": "warm"})


def _point(value) -> bool:
    return isinstance(value, (list, tuple)) and len(value) == 2 and all(isinstance(v, (int, float)) for v in value)


def _spread(actors: dict) -> None:
    """Actors who stand on the same spot are moved apart."""
    placed = [a for a in actors.values() if -60 < a.get("x", 540) < 1140]
    for a in placed:
        a.setdefault("x", 540)
    placed.sort(key=lambda a: a["x"])
    if len(placed) < 2 or min(b["x"] - a["x"] for a, b in zip(placed, placed[1:])) >= 230:
        return
    gap = min(420, 760 / (len(placed) - 1))
    first = 540 - gap * (len(placed) - 1) / 2
    for i, a in enumerate(placed):
        a["x"] = round(first + i * gap)


def _action(action: dict, actors: dict, objects: dict, folder) -> dict | None:
    action = _keys(action, schema.ACTION_KEYS)
    who = _near(action.get("who", ""), [*actors, *objects, "camera", "fx"], 0.75)
    if not who:
        return None
    vocabulary = (
        schema.CAMERA_ACTIONS if who == "camera"
        else schema.FX_ACTIONS if who == "fx"
        else schema.ACTOR_ACTIONS if who in actors
        else schema.OBJECT_ACTIONS
    )  # fmt: skip
    do = str(action.get("do", ""))
    if who in actors and do in poses.POSES and do not in vocabulary:  # {"do": "happy"} means the pose
        action["pose"], do = do, "pose"
    do = _near(do, vocabulary)
    if not do:
        return None
    action.update(who=who, do=do)
    _numbers(action)
    _pose(action)
    if do == "pose" and "pose" not in action:
        return None
    _choice(action, "ease", EASINGS)
    _choice(action, "color", schema.COLORS)
    if do == "light":
        _choice(action, "light", stroll.LIGHTS)
        if "light" not in action:
            return None
    if do == "emote":
        action["emote"] = _near(action.get("emote", "!"), effects.EMOTES) or "!"
    _clamp(action, "duration", 0.1, 12)
    _clamp(action, "strength", 0, 40)
    _clamp(action, "zoom", 0.8, 1.9)
    _clamp(action, "count", 1, 60)
    _clamp(action, "speed", 0.3, 900)
    if "center" in action and not _point(action["center"]):
        del action["center"]
    to = action.get("to")
    if who in objects and do == "move":
        if not _point(to):
            return None
        action["to"] = [max(60, min(1020, to[0])), max(240, min(1420, to[1]))]
    elif who in actors and to is not None and do in ("walk", "run", "hop", "jump"):
        to = to[0] if _point(to) else to
        if not isinstance(to, (int, float)):
            del action["to"]
        else:
            action["to"] = max(-200, min(1280, to))
    if do in ("walk", "run") and "to" not in action and action.get("path") not in objects:
        return None
    if "path" in action and (objects.get(action["path"]) or {}).get("type") not in schema.PATH_OBJECTS:
        if who in objects:
            return None
        del action["path"]
    if who == "camera" and do == "follow" and action.get("target") not in actors:
        return None
    if isinstance(action.get("target"), str) and who != "camera" and action["target"] not in objects:
        return None
    if do == "attach" and (action.get("actor") not in actors or action.get("limb", "hand1") not in schema.LIMBS):
        return None
    if who == "fx" and "actor" in action and action["actor"] not in actors:
        del action["actor"]
    sound = action.get("sound")
    if sound and sound != "none" and not (isinstance(sound, str) and (SOUNDS_DIR / sound).exists()):
        del action["sound"]
    return action


def anchors(spec: dict, words: list[dict], duration: float) -> dict:
    """Attach every scene and action to a word that is really spoken, in place."""
    clock = Clock(words, duration)
    vocabulary = {plain(w["word"]): w["word"] for w in words}

    def resolve(anchor, after: float, until: float):
        """(anchor, seconds) for the closest spoken word in [after, until], or None."""
        tries = [anchor]
        if isinstance(anchor, str):
            head, word, tail = _ANCHOR.match(anchor.strip()).groups()
            # A quoted phrase: its rarest word is the best anchor.
            tries += [f"{head or ''}{w}{tail}" for w in sorted(word.split(), key=len, reverse=True)]
            near = difflib.get_close_matches(plain(word), vocabulary, n=2, cutoff=0.72)
            tries += [f"{head or ''}{vocabulary[n]}{tail}" for n in near] + [word]
        for candidate in tries:
            try:
                t = clock(candidate, after=after)
            except (AnchorError, ValueError):
                continue
            if after - 0.6 <= t <= until:
                return candidate, t
        return None

    def exact(anchor, t: float, after: float):
        """``anchor`` written so that the film, which looks for it from ``after`` on, finds the same moment."""
        if isinstance(anchor, str):
            for name in (anchor, *(f"{anchor}#{n}" for n in range(2, 7))):
                try:
                    if abs(clock(name, after=after) - t) < 0.01:
                        return name
                except (AnchorError, ValueError):
                    break
        return round(t, 2)

    scenes, starts, at = spec["scenes"], [], 0.0
    for i, scene in enumerate(scenes):
        found = resolve(scene.get("start"), at + MIN_SCENE, duration - 0.8) if i else (0, 0.0)
        if not found:  # share what is left between the remaining scenes
            t = at + (duration - at) / (len(scenes) - i + 1)
            found = (round(t, 2), t)
        scene["start"], at = exact(*found, at + 0.01 if i else 0.0), found[1]
        starts.append(at)
    for scene, start, end in zip(scenes, starts, [*starts[1:], duration]):
        if scene.get("shot") == "close":  # the face of the one who speaks: the first actor is the one shown
            lines = [w.get("who") for w in words if start - 0.05 <= w["start"] < end]
            order = sorted(scene["actors"], key=lambda name: -lines.count(name))
            scene["actors"] = {name: scene["actors"][name] for name in order}
        kept = []
        for action in scene["actions"]:
            found = resolve(action.get("at", start), start, end)
            if not found and isinstance(action.get("at"), (int, float)) and start + action["at"] < end:
                found = (round(start + action["at"], 2), 0)  # seconds counted from the scene
            if found:
                kept.append(dict(action, at=found[0]))
            elif action["do"] in ("appear", "pop", "drop", "walk", "run", "show"):  # needed to see something
                kept.append(dict(action, at=round(start + 0.3, 2)))
        scene["actions"] = kept
    return spec
