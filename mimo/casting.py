"""Who speaks with which voice: every character gets one that suits its age and gender.

A character file says who is speaking::

    "voice": {"gender": "female", "age": "old"}        # child, young, adult or old; optional "effect": "robot"
    "voice": {"name": "fr-FR-DeniseNeural"}            # or one exact voice

and the scene file says what each one says::

    "dialogue": [{"who": "narrator", "text": "It was late."}, {"who": "nana", "text": "Come in, my dear!"}]

Edge TTS has no elderly voices, so age is acted: slower, a little lower and slightly shaky for the old, quicker and
higher for the young. Two characters of one video never share a voice while another one is free.
"""

from __future__ import annotations

from dataclasses import dataclass

from mimo import languages

GENDERS = ("male", "female")
AGES = ("child", "young", "adult", "old")
EFFECTS = ("robot",)
NARRATOR = "narrator"
VOICE_KEYS = {"gender", "age", "effect", "name", "pitch", "rate"}

# These speak every language, after the voices of the language itself.
EVERYWHERE = {
    "male": ["en-US-AndrewMultilingualNeural", "en-US-BrianMultilingualNeural", "en-AU-WilliamMultilingualNeural"],
    "female": ["en-US-EmmaMultilingualNeural", "en-US-AvaMultilingualNeural"],
}
MORE = {
    ("fr", "male"): ["fr-FR-YvesNeural", "fr-CA-ThierryNeural", "fr-BE-GerardNeural", "fr-CH-FabriceNeural"],
    ("fr", "female"): ["fr-FR-YvetteNeural", "fr-CH-ArianeNeural", "fr-BE-CharlineNeural"],
    ("en", "male"): ["en-US-BrianNeural", "en-US-ChristopherNeural", "en-US-EricNeural", "en-US-RogerNeural"],
    ("en", "female"): ["en-US-EmmaNeural", "en-US-JennyNeural", "en-US-AriaNeural", "en-US-MichelleNeural"],
}
CHILDREN = {"fr": ["fr-FR-EloiseNeural"], "en": ["en-US-AnaNeural", "en-GB-MaisieNeural"]}

# (pitch in Hz, rate in %) by age and gender.
ACTING = {
    ("child", "male"): (45, 4), ("child", "female"): (40, 4),
    ("young", "male"): (10, 5), ("young", "female"): (12, 5),
    ("adult", "male"): (0, 0), ("adult", "female"): (0, 0),
    ("old", "male"): (-8, -14), ("old", "female"): (-22, -14),
}  # fmt: skip
FILTERS = {
    # vibrato comes last: its first samples can be invalid, and a lowpass after it would spread them to the whole line
    "old": "lowpass=f=6800,tremolo=f=4.7:d=0.14,vibrato=f=5.3:d=0.09",
    "robot": "flanger=delay=4:depth=1:regen=45:speed=0.4,acrusher=bits=9:mix=0.35:mode=log",
}


@dataclass(frozen=True)
class Voice:
    """How a line is spoken: an Edge TTS voice, its pitch and rate, and an ffmpeg filter."""

    name: str
    pitch: int = 0
    rate: int = 0
    filter: str = ""


def profile_of(character) -> dict:
    """The ``voice`` of a character, its base's one, or an adult man."""
    while character is not None:
        if character.spec.get("voice"):
            return {"gender": "male", "age": "adult", **character.spec["voice"]}
        character = character.base
    return {"gender": "male", "age": "adult"}


def pool(language, gender: str) -> list[str]:
    """The voices for this gender, the most natural first."""
    female = gender == "female"
    own = [language.storyteller(female), language.female if female else language.male]
    return list(dict.fromkeys(v for v in own + MORE.get((language.code, gender), []) + EVERYWHERE[gender] if v))


def choose(profile: dict, language, taken: set) -> Voice:
    """A free voice for ``profile``, acted for its age."""
    age, gender = profile.get("age", "adult"), profile.get("gender", "male")
    pitch, rate = ACTING[age, gender]
    voices = pool(language, gender)
    if profile.get("name"):
        voices = [profile["name"]]
    elif age == "child":
        real = [v for v in CHILDREN.get(language.code, []) if v not in taken]
        if real:
            voices, pitch, rate = real, 0, 0
        else:
            voices = pool(language, "female")
    elif age == "old":  # not the narrator's favourite voices
        voices = voices[2:] + voices[:2]
    name = next((v for v in voices if v not in taken), voices[0])
    effects = [FILTERS[k] for k in (age, profile.get("effect")) if k in FILTERS]
    return Voice(name, profile.get("pitch", pitch), profile.get("rate", rate), ",".join(effects))


def lines_of(spec: dict, cast: dict, narrator: str) -> list[dict]:
    """``[{"who", "text", "voice": Voice}]`` for the ``dialogue`` of a scene file; empty without one."""
    dialogue = spec.get("dialogue") or []
    if not dialogue:
        return []
    language = languages.get(spec.get("language") or languages.from_voice(narrator) or "en")
    plays = {}
    for scene in spec.get("scenes") or []:
        for name, actor in (scene.get("actors") or {}).items():
            plays.setdefault(name, cast.get(actor.get("character")))
    voices, taken = {NARRATOR: Voice(narrator)}, {narrator}
    for line in dialogue:
        who = line["who"]
        if who not in voices:
            voices[who] = choose(profile_of(plays.get(who)), language, taken)
            taken.add(voices[who].name)
    return [{"who": line["who"], "text": line["text"], "voice": voices[line["who"]]} for line in dialogue]
