"""What any AI assistant needs to direct a Mimo Studio video, built from the code itself.

The same text is used everywhere, so Claude, ChatGPT, Gemini or any other model gets the same rules
and the same, always up-to-date vocabulary:

* ``mimo guide`` prints :func:`reference` (for coding agents, see ``AGENTS.md``);
* ``mimo prompt`` prints :func:`prompt`, to paste into any chat assistant;
* the MCP server (``mimo mcp``) and the web studio (``mimo studio``) serve them too.

The video itself never depends on the model: Mimo renders a ``scene.json`` the same way every time.
The assistant only writes the script and the scene file.
"""

from __future__ import annotations

import inspect
import json

from mimo import characters, easing, effects, languages, poses, props, schema, stroll, themes
from mimo.music import MOODS

WORKFLOW = """\
How to make a video
1. Frame it: topic, length (30 to 45 seconds unless asked), theme, video language. Talk to the user in their own
   language; make the video in the language they ask for, else the language they write in.
2. Script: short spoken sentences, a strong hook in the first 3 seconds, one idea per sentence, an ending that calls to
   action. About 2.5 words per second (fewer for Chinese or Japanese characters).
3. Storyboard: for each scene, the word that starts it, its decor, who acts, which objects appear and on which word.
   Every spoken idea should be visible on screen.
4. Write the scene file: English keys only. Every action is anchored to a word of the text ("at": "word"): that is what
   keeps picture and voice in sync, in any language.
5. Check it (mimo check), look at a contact sheet (mimo sheet), fix, then render (mimo render)."""

RULES = """\
Directing rules
- The canvas is 1080 x 1920 (vertical). The ground is at y = 1250, captions sit around y = 1470: keep everything
  important between y = 250 and y = 1400, and x between 80 and 1000.
- Anchors are words copied from "text" (case, accents and punctuation are ignored). "word#2" is the second time the
  word is spoken after the scene start, "end:word" when it ends, "word+0.4" 0.4 s later. A scene "start" is an anchor
  too; the first scene starts at 0.
- No more than 2 or 3 new objects at once; remove what is no longer needed (vanish, erase).
- A character who arrives walks in from outside the screen (x = -120 or 1200) instead of popping up.
- Text on an object must fit: short words, reduce "size" rather than overflow. Write "x" rather than a multiplication
  sign, and draw an "arrow" object rather than typing an arrow character.
- In the pop theme, change decor when the idea changes; "studio" (plain background) suits charts and numbers.
- The cinema theme suits stories, suspense and emotion: few objects, expressive poses
  that fit the mood, actors of size 190 to 230, slow camera zooms.
- The stroll theme suits everyday stories, thoughts and advice: flat drawn places that scroll past while the
  characters walk. "travel": "walk" for most scenes (they walk on the spot: no walk action, no object on the floor),
  "still" when they stop to talk, sit or jump. "light" goes with the mood ("cool", "warm", "night"); change it once, on
  the word where the story turns, with {"who": "fx", "do": "light", "light": "warm"}. "shot": "close" shows the face
  of one actor for a strong feeling: use it for one short scene in the middle, never the first or the last.
- Make the actors act what is said: an emote on the key word, celebrate for a win, fall then get_up for a setback,
  dance for joy, nod or headshake for yes and no, point at what matters.
- When characters talk, write "dialogue" instead of "text": a list of {"who", "text"} in the order of the video, where
  who is the name of an actor or "narrator". Each character then speaks with a voice of its own age and gender, and
  only its mouth moves. Do not write who speaks inside the text.
- With "text", set "speaker" to the narrating actor so its mouth follows the voice, or "speaks": true on an actor
  quoted in a scene. Keep the same character for the same person in every scene.
- Effects are for the moments that matter: at most one fx burst, one camera punch and one transition per scene.
- Use only the names listed in the reference below: anything else is an error."""

OUTPUT = """\
Your answer
- First a short storyboard (one line per scene), then ONE complete scene file in a single ```json block.
- Valid JSON only: double quotes, no comments, no trailing commas. Keys in English, the text in the video language.
- The user saves it with `mimo import` (or pastes it into the Mimo web studio). If they send back errors, answer
  with the whole corrected JSON again."""

# What each action takes; the vocabulary itself comes from the code.
ACTOR_ACTIONS = {
    "walk": "to (x) or path (a chart, mountain or line object), duration, speed, backwards",
    "run": "like walk, faster",
    "pose": "pose (a pose name), duration, hold (seconds before going back)",
    "look": "value (-1 down .. 1 up)",
    "face": "facing (1 right, -1 left)",
    "hop": "to (x or [x, ground]), height",
    "jump": "to (x or [x, ground]), height",
    "wave": "duration",
    "talk": "duration (moves the mouth)",
    "reach": "target ([x, y] or an object name), arm (1 or 2), hold",
    "shake": "strength",
    "emote": "emote (see emotes), duration: a symbol above the head",
    "nod": "count",
    "headshake": "count",
    "dance": "duration, speed",
    "celebrate": "a victory jump with confetti",
    "fall": "direction (back or forward)",
    "get_up": "after a fall",
    "bow": "duration",
    "show": "",
    "hide": "",
}
OBJECT_ACTIONS = {
    "appear": "drawn stroke by stroke, duration",
    "pop": "appears with a bounce",
    "drop": "falls from above, height",
    "move": "to [x, y], arc (pixels), angle",
    "follow": "path (a chart, mountain or line object), duration",
    "rotate": "angle (degrees)",
    "scale": "scale",
    "spin": "turns",
    "pulse": "count, strength",
    "wiggle": "strength",
    "float": "strength, speed: drifts until the scene ends",
    "bounce": "count, height",
    "shake": "strength",
    "vanish": "shrinks away",
    "erase": "un-draws",
    "count": 'from, to, format ("{:.0f}", "x{:.1f}"): a number that counts (text objects)',
    "text": "text: changes the text",
    "color": "color",
    "attach": "actor, limb (hand1, hand2, head ...), offset [x, y]: follows a hand",
    "detach": "",
    "show": "",
    "hide": "",
}
CAMERA_ACTIONS = {
    "zoom": "zoom (1 = normal), center [x, y], duration",
    "shake": "strength",
    "punch": "strength (a quick zoom bump)",
    "follow": "target (an actor), zoom, offset [x, y]",
}

EXAMPLE = {
    "title": "Save one coin a day",
    "language": "en",
    "theme": "pop",
    "speaker": "lina",
    "transition": "fade",
    "text": "Lina saves one coin a day. After a year, she has a full jar! Small steps make big results.",
    "scenes": [
        {
            "start": 0,
            "decor": "bedroom",
            "actors": {"lina": {"character": "lina", "x": -120}},
            "objects": {"coin": {"type": "coin", "x": 700, "y": 900}},
            "actions": [
                {"at": "Lina", "who": "lina", "do": "walk", "to": 400, "duration": 1.0},
                {"at": "coin", "who": "coin", "do": "drop"},
                {"at": "day", "who": "lina", "do": "emote", "emote": "idea"},
            ],
        },
        {
            "start": "After",
            "decor": "studio",
            "transition": "circle",
            "actors": {"lina": {"character": "lina", "x": 360}},
            "objects": {"count": {"type": "text", "text": "0", "size": 140, "color": "accent", "x": 720, "y": 760}},
            "actions": [
                {"at": "After", "who": "count", "do": "pop"},
                {"at": "After", "who": "count", "do": "count", "from": 0, "to": 365, "duration": 1.2},
                {"at": "full", "who": "lina", "do": "celebrate"},
                {"at": "Small", "who": "lina", "do": "pose", "pose": "point_up"},
                {"at": "big", "who": "camera", "do": "punch"},
            ],
        },
    ],
}


def _object_types() -> list[str]:
    lines = []
    for kind, builder in sorted(props.BUILDERS.items()):
        params = [
            f"{p.name}={json.dumps(p.default, ensure_ascii=False)}"
            for p in inspect.signature(builder).parameters.values()
            if p.kind == p.POSITIONAL_OR_KEYWORD and p.name != "t"
        ]
        lines.append(f"  {kind}: {', '.join(params)}")
    return lines


def _table(actions: dict, allowed) -> list[str]:
    return [f"  {name}: {actions.get(name, '')}".rstrip(" :") for name in sorted(allowed)]


def reference() -> str:
    """The full vocabulary of the scene file, generated from the code."""
    cast = []
    for name in characters.builtin_names():
        try:
            cast.append(f"  {name}: {characters.find(name).description}")
        except characters.CharacterError:
            continue
    pop_decors, places = ", ".join(themes.BACKDROPS), ", ".join(stroll.SETS)
    lang_codes = ", ".join(f"{c} ({lang.name})" for c, lang in languages.LANGUAGES.items())
    parts = [
        "Scene file reference",
        "",
        'Top level: text (the narration, required), language, voice ("male", "female" or an Edge TTS voice), rate'
        ' ("+10%"), theme, title, speaker,'
        " character (who plays actors without one), transition, end_silence, music {mood, volume}"
        " or {file, volume}, captions {y, size, highlight, max_width}, characters (inline), scenes (a list).",
        "Scene: start (anchor), decor (pop, cinema, stroll), backdrop (cinema), travel, light and shot (stroll),"
        " ground (y, default 1250), camera {zoom, center}, actors {name: actor}, objects {name: object},"
        " actions [action], transition.",
        "Actor: character, x, facing (1 or -1), pose, size (default 150), ground, hidden, speaks, idle, blink.",
        "Object: type, x, y, angle, scale, front (true: in front of actors), plus the parameters of its type.",
        'Action: at (anchor), who (an actor, an object, "camera" or "fx"), do, then its parameters; any action takes'
        ' duration, ease, sound (a file in sounds/ or "none"), volume.',
        "",
        f"Themes: {', '.join(themes.THEMES)}. Decors (pop and cinema): {pop_decors}.",
        'Cinema theme: give each scene a "backdrop", one English sentence describing the place, its light and its mood'
        " (no people, no text in it), and the closest decor as a fallback; reuse the same sentence for the same place.",
        f"Stroll theme: decors {places}; "
        + "; ".join(f"{key} {', '.join(options)}" for key, options in schema.SCENE_CHOICES.items())
        + ". Something held in the hand: an object with an attach action, for example a phone with the pose phone or"
        ' phone_worried, and the effect "alerts" for the notifications.',
        f"Music moods: {', '.join(MOODS)}.",
        'Characters (actor "character"; without one, the actor is played by the top-level "character", by default'
        f" {characters.default_name()}):",
        *cast,
        f"Poses: {', '.join(poses.NAMES)}.",
        "Actor actions:",
        *_table(ACTOR_ACTIONS, schema.ACTOR_ACTIONS),
        "Object types and parameters:",
        *_object_types(),
        "Object actions:",
        *_table(OBJECT_ACTIONS, schema.OBJECT_ACTIONS),
        'Camera actions (who: "camera"):',
        *_table(CAMERA_ACTIONS, schema.CAMERA_ACTIONS),
        f'Effects (who: "fx", do: the kind; x and y, or actor; count, duration): {", ".join(effects.PARTICLES)};'
        " light (stroll theme): light, the new one.",
        f"Emotes: {', '.join(effects.EMOTES)}.",
        f'Easings ("ease"): {", ".join(easing.EASINGS)}.',
        f"Scene transitions: {', '.join(sorted(schema.TRANSITIONS))}.",
        f"Colours: {', '.join(sorted(schema.COLORS - {'bg'}))}.",
        f'Languages with default voices: {lang_codes}. Any other Edge TTS voice works through "voice".',
    ]
    return "\n".join(parts)


def prompt(topic: str | None = None, language: str | None = None, theme: str | None = None,
           seconds: int | None = None, cast: str | None = None) -> str:  # fmt: skip
    """A self-contained prompt for any chat assistant (ChatGPT, Gemini, Claude, Mistral, a local model ...)."""
    brief = []
    if topic:
        brief.append(f"Topic: {topic}")
    if language:
        lang = languages.get(language)
        brief.append(f'Video language: {lang.name if lang.male else language} ("language": "{lang.code}")')
    if theme:
        brief.append(f"Theme: {theme}")
    if seconds:
        brief.append(f"Length: about {seconds} seconds (about {round(seconds * 2.5)} words)")
    if cast:
        brief.append(f"Characters: {cast}")
    parts = [
        "You are the director of a short vertical stick-figure explainer video for TikTok, Reels and Shorts. The video"
        " is rendered by Mimo Studio, a free tool, from a scene file (JSON) that you write: you choose the words, the"
        " characters, the decors, and what happens on each spoken word.",
        "",
        WORKFLOW,
        "",
        RULES,
        "",
        OUTPUT,
        "",
        reference(),
        "",
        "A small, valid example:",
        "```json",
        schema.dump(EXAMPLE).strip(),
        "```",
    ]
    if brief:
        parts += ["", "The video to make now:", *brief]
    else:
        parts += ["", "Ask me for the topic first (and the language and length if I have not said them)."]
    return "\n".join(parts)


def errors_message(issues) -> str:
    """Validation errors as a message to send back to the assistant that wrote the scene file."""
    lines = [f"- {issue.where}: {issue.message}" for issue in issues if issue.level == "error"]
    return "Mimo Studio found these errors in the scene file. Fix them and send the whole JSON again:\n" + "\n".join(
        lines
    )


def json_schema() -> dict:
    """A JSON Schema (draft 2020-12) of the scene file, for editors and for models with structured output."""
    anchor = {
        "type": ["string", "number"],
        "description": 'Seconds, or a word of the text: "word", "word#2", "end:word", "word+0.4".',
    }
    point = {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2}
    names = sorted(poses.NAMES)
    pose = {"anyOf": [{"enum": names}, {"type": "object", "properties": {"base": {"enum": names}}}]}
    transition = {
        "anyOf": [
            {"enum": sorted(schema.TRANSITIONS)},
            {
                "type": "object",
                "properties": {"type": {"enum": sorted(schema.TRANSITIONS)}, "duration": {"type": "number"}},
                "additionalProperties": False,
            },
        ]
    }
    every_action = sorted(schema.ACTOR_ACTIONS | schema.OBJECT_ACTIONS | schema.CAMERA_ACTIONS | schema.FX_ACTIONS)
    typed = {
        "at": anchor,
        "who": {"type": "string", "description": 'An actor or object name, "camera" or "fx".'},
        "do": {"enum": every_action},
        "duration": {"type": "number", "minimum": 0},
        "pose": pose,
        "emote": {"enum": list(effects.EMOTES)},
        "ease": {"enum": list(easing.EASINGS)},
        "to": {"anyOf": [{"type": "number"}, point]},
        "target": {"anyOf": [{"type": "string"}, point]},
        "center": point,
        "offset": point,
        "color": {"enum": sorted(schema.COLORS)},
        "direction": {"enum": ["back", "forward"]},
        "light": {"enum": list(schema.SCENE_CHOICES["light"])},
    }
    action = {
        "type": "object",
        "required": ["at", "who", "do"],
        "properties": {key: typed.get(key, {}) for key in sorted(schema.ACTION_KEYS)},
        "additionalProperties": False,
    }
    actor = {
        "type": "object",
        "properties": {
            "character": {"type": "string", "description": "A built-in character, or one in characters/."},
            "x": {"type": "number"},
            "facing": {"enum": [1, -1]},
            "pose": pose,
            "size": {"type": "number"},
            "ground": {"type": "number"},
            "hidden": {"type": "boolean"},
            "speaks": {"type": "boolean"},
            "idle": {"type": "boolean"},
            "blink": {"type": "boolean"},
        },
        "additionalProperties": False,
    }
    obj = {
        "type": "object",
        "required": ["type"],
        "properties": {
            "type": {"enum": sorted(props.BUILDERS)},
            "x": {"type": "number"},
            "y": {"type": "number"},
            "angle": {"type": "number"},
            "scale": {"type": "number"},
            "front": {"type": "boolean"},
        },
        "description": "Plus the parameters of its type (see `mimo objects`).",
    }
    scene = {
        "type": "object",
        "properties": {
            "start": anchor,
            "decor": {"enum": [*themes.decor_names(), None]},
            "backdrop": {"type": "string", "description": "cinema theme: the place in words, or an image file."},
            **{key: {"enum": list(options)} for key, options in schema.SCENE_CHOICES.items()},
            "ground": {"type": ["number", "boolean"]},
            "camera": {
                "type": "object",
                "properties": {"zoom": {"type": "number"}, "center": point},
                "additionalProperties": False,
            },
            "actors": {"type": "object", "additionalProperties": actor},
            "objects": {"type": "object", "additionalProperties": obj},
            "actions": {"type": "array", "items": action},
            "transition": transition,
        },
        "additionalProperties": False,
    }
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "https://github.com/has6niaina/mimo-studio/blob/main/docs/scene.schema.json",
        "title": "Mimo Studio scene file",
        "type": "object",
        "required": ["scenes"],
        "anyOf": [{"required": ["text"]}, {"required": ["dialogue"]}],
        "properties": {
            "$schema": {"type": "string"},
            "title": {"type": "string"},
            "notes": {"type": "string"},
            "text": {"type": "string", "description": "The narration, read by the voice and shown as captions."},
            "dialogue": {
                "type": "array",
                "description": "Who says what; it replaces text, and every character speaks with its own voice.",
                "items": {
                    "type": "object",
                    "required": ["who", "text"],
                    "properties": {"who": {"type": "string"}, "text": {"type": "string"}},
                    "additionalProperties": False,
                },
            },
            "language": {"type": "string"},
            "voice": {"type": "string"},
            "rate": {"type": "string", "pattern": "^[+-]\\d+%$"},
            "output": {"type": "string"},
            "theme": {"enum": sorted(themes.THEMES)},
            "speaker": {"type": "string"},
            "character": {"type": "string", "description": "Plays every actor that has no character of its own."},
            "transition": transition,
            "transition_sound": {"type": "string"},
            "end_silence": {"type": "number"},
            "music": {
                "type": "object",
                "properties": {
                    "mood": {"enum": list(MOODS)},
                    "file": {"type": "string"},
                    "volume": {"type": "number"},
                },
                "additionalProperties": False,
            },
            "captions": {
                "type": "object",
                "properties": {
                    "y": {"type": "number"},
                    "size": {"type": "number"},
                    "highlight": {"type": "boolean"},
                    "enabled": {"type": "boolean"},
                    "max_width": {"type": "number"},
                },
                "additionalProperties": False,
            },
            "characters": {
                "type": "object",
                "description": "Characters written inside the scene file (see docs/characters.md).",
                "additionalProperties": {"type": "object"},
            },
            "scenes": {"type": "array", "minItems": 1, "items": scene},
        },
        "additionalProperties": False,
    }
