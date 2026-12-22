"""The named pose library.

Each pose only lists what differs from :data:`mimo.rig.NEUTRAL`: ``a``/``e`` arm swing and elbow,
``h``/``k`` hip swing and knee, ``lean``, ``look`` (gaze up/down), ``mouth`` (-1 sad .. 1 smile),
``open`` (mouth opening), ``brow`` (-1 angry .. 1 worried), ``turn`` (head turn), ``tilt`` (whole
body), ``tears``, ``eyes`` ("dot", "wide", "closed"), ``squash`` and ``hand1``/``hand2`` ("relaxed",
"open", "point", "fist", for characters with fingers).
"""

from __future__ import annotations

import difflib

from mimo import rig

POSES = {
    "neutral": {},
    "happy": dict(mouth=0.8, look=0.15),
    "sad": dict(lean=0.18, look=-0.6, a1=0.05, e1=0.05, a2=-0.05, e2=0.05, mouth=-0.8),
    "tired": dict(
        lean=0.3,
        look=-0.8,
        a1=0.2,
        e1=0.0,
        a2=0.1,
        e2=0.0,
        mouth=-0.4,
        eyes="closed",
        h1=0.12,
        k1=0.25,
        h2=-0.05,
        k2=0.2,
    ),
    "shrug": dict(a1=1.15, e1=1.2, a2=-1.15, e2=-1.2, mouth=0.15, look=0.1, hand1="open", hand2="open"),
    "think": dict(a1=1.3, e1=1.9, a2=-0.15, look=0.35, mouth=0.0, hand1="fist", marks="swirls"),
    "point": dict(a1=1.55, e1=0.05, a2=-0.2, mouth=0.5, look=0.1, hand1="point"),
    "point_up": dict(a1=2.3, e1=0.1, a2=-0.2, mouth=0.5, look=0.6, hand1="point"),
    "victory": dict(
        a1=2.45, e1=0.2, a2=-2.45, e2=-0.2, mouth=1.0, look=0.5, eyes="closed", hand1="open", hand2="open", marks="rays"
    ),
    "push": dict(
        a1=1.5,
        e1=0.3,
        a2=1.3,
        e2=0.4,
        lean=0.25,
        h1=0.5,
        k1=0.6,
        h2=-0.4,
        k2=0.1,
        mouth=-0.3,
        hand1="open",
        hand2="open",
    ),
    "carry": dict(a1=2.3, e1=0.9, a2=-2.3, e2=-0.9, mouth=-0.2, look=0.4, hand1="open", hand2="open"),
    "hands_on_hips": dict(a1=0.85, e1=-1.6, a2=-0.85, e2=1.6, mouth=0.7, lean=-0.05, hand1="fist", hand2="fist"),
    "facepalm": dict(a1=1.6, e1=1.7, a2=-0.1, look=-0.2, mouth=-0.6, eyes="closed", hand1="open"),
    "surprised": dict(
        a1=0.7, e1=1.6, a2=-0.7, e2=-1.6, lean=-0.1, eyes="wide", mouth=-0.2, look=0.2, hand1="open", hand2="open"
    ),
    "scared": dict(
        lean=-0.25,
        look=0.7,
        a1=1.95,
        e1=1.0,
        a2=1.7,
        e2=1.15,
        h1=0.75,
        k1=1.35,
        h2=0.2,
        k2=1.0,
        mouth=-0.9,
        eyes="wide",
        squash=0.2,
        hand1="open",
        hand2="open",
    ),
    "crouch": dict(h1=1.1, k1=2.0, h2=0.6, k2=1.6, lean=0.35, a1=0.9, e1=0.8, a2=0.6, e2=0.9),
    "sit": dict(h1=1.5, k1=1.5, h2=1.4, k2=1.4, a1=0.5, e1=0.8, a2=0.3, e2=0.8),
    "leap": dict(
        h1=0.6, k1=1.2, h2=-0.3, k2=0.9, a1=2.4, e1=0.2, a2=-2.4, e2=-0.2, mouth=0.8, hand1="open", hand2="open"
    ),
    "hello": dict(a1=2.1, e1=0.75, a2=-0.15, mouth=0.9, look=0.2, hand1="open"),
    "panic": dict(
        a1=1.9,
        e1=0.95,
        a2=-1.9,
        e2=-0.95,
        mouth=-1.0,
        open=0.9,
        brow=0.8,
        eyes="wide",
        hand1="open",
        hand2="open",
        marks="shake",
    ),
    "angry": dict(
        a1=0.5, e1=1.9, a2=-0.45, e2=-1.8, lean=0.12, mouth=-0.5, brow=-1.5, hand1="fist", hand2="fist", marks="bolts"
    ),
    "laugh": dict(a1=0.45, e1=1.6, a2=-0.35, e2=1.5, lean=-0.15, look=0.45, mouth=1.0, open=0.7, eyes="closed"),
    "cry": dict(
        a1=1.45, e1=2.2, a2=-0.2, e2=0.3, look=-0.3, mouth=-0.9, open=0.35, eyes="closed", tears=1.0, hand1="fist"
    ),
    "phone": dict(a1=0.72, e1=1.3, a2=-0.12, look=-0.7, mouth=0.05, turn=0.4),
    "phone_worried": dict(a1=0.72, e1=1.3, a2=-0.12, look=-0.6, mouth=-0.7, brow=0.9, turn=0.4),
    "present": dict(a1=1.25, e1=-0.3, a2=-0.2, lean=-0.05, mouth=0.7, look=0.1, hand1="open"),
    "arms_crossed": dict(
        a1=0.2, e1=-1.8, a2=-0.15, e2=1.85, lean=-0.05, mouth=0.1, brow=-0.3, hand1="fist", hand2="fist"
    ),
    "rage": dict(
        a1=1.75,
        e1=1.0,
        a2=-1.75,
        e2=-1.0,
        look=0.5,
        mouth=-0.9,
        open=0.8,
        brow=-0.5,
        hand1="open",
        hand2="open",
        marks="steam",
    ),
    "despair": dict(
        a1=2.55,
        e1=0.75,
        a2=-2.55,
        e2=-0.75,
        lean=0.03,
        look=-0.3,
        mouth=-0.8,
        brow=0.7,
        hand1="open",
        hand2="open",
        marks="questions",
    ),
    "shock": dict(
        a1=0.75,
        e1=2.05,
        a2=-0.75,
        e2=-2.05,
        look=0.1,
        mouth=-0.9,
        open=0.6,
        brow=0.9,
        hand1="open",
        hand2="open",
        marks="shake",
        h1=0.12,
        k1=0.25,
        h2=-0.02,
        k2=0.2,
    ),
    "love": dict(a1=0.8, e1=-1.75, a2=-0.8, e2=1.75, look=0.1, mouth=0.9, marks="heart"),
    "kneel": dict(h1=1.5, k1=1.55, h2=0.0, k2=1.55, a1=0.6, e1=0.8, a2=-0.2, e2=0.3, lean=0.1, mouth=0.4),
}

# Names used by earlier, French-only versions of Mimo Studio.
FRENCH_NAMES = {
    "neutre": "neutral",
    "content": "happy",
    "triste": "sad",
    "fatigue": "tired",
    "haussement": "shrug",
    "reflechit": "think",
    "montre": "point",
    "montre_haut": "point_up",
    "victoire": "victory",
    "pousse": "push",
    "porte": "carry",
    "mains_hanches": "hands_on_hips",
    "surpris": "surprised",
    "peur": "scared",
    "accroupi": "crouch",
    "assis": "sit",
    "saut": "leap",
    "salut": "hello",
    "fache": "angry",
    "rire": "laugh",
    "pleure": "cry",
    "presente": "present",
    "bras_croises": "arms_crossed",
    "genou": "kneel",
}

NAMES = sorted(POSES)


def canonical(name: str) -> str:
    """English pose name for ``name`` (which may be an old French name)."""
    return FRENCH_NAMES.get(name, name)


def unknown(name: str) -> str:
    """Error message for an unknown pose, with a suggestion."""
    close = difflib.get_close_matches(name, NAMES, n=1)
    hint = f" Did you mean {close[0]!r}?" if close else ""
    return f"unknown pose {name!r}.{hint} Poses: {', '.join(NAMES)}"


def get(spec) -> dict:
    """A full pose from a name, or from a dict ``{"base": name, ...overrides}``."""
    if isinstance(spec, dict):
        overrides = dict(spec)
        base = canonical(overrides.pop("base", "neutral"))
        if base not in POSES:
            raise KeyError(unknown(base))
        values = dict(POSES[base])
        values.update(overrides)
        return rig.pose(**values)
    name = canonical(spec)
    if name not in POSES:
        raise KeyError(unknown(name))
    return rig.pose(**POSES[name])
