"""Named poses for Mimo (figure faces +x; a1/e1/h1/k1 = front arm/leg, a2/e2/h2/k2 = back)."""
from . import rig

_P = {
    "neutre": {},
    "content": dict(mouth=0.8, look=0.15),
    "triste": dict(lean=0.18, look=-0.6, a1=0.05, e1=0.05, a2=-0.05, e2=0.05, mouth=-0.8),
    "fatigue": dict(lean=0.3, look=-0.8, a1=0.2, e1=0.0, a2=0.1, e2=0.0, mouth=-0.4, eyes="closed",
                    h1=0.12, k1=0.25, h2=-0.05, k2=0.2),
    "haussement": dict(a1=1.15, e1=1.2, a2=-1.15, e2=-1.2, mouth=0.15, look=0.1),
    "reflechit": dict(a1=1.3, e1=1.9, a2=-0.15, look=0.35, mouth=0.0),
    "montre": dict(a1=1.55, e1=0.05, a2=-0.2, mouth=0.5, look=0.1),
    "montre_haut": dict(a1=2.3, e1=0.1, a2=-0.2, mouth=0.5, look=0.6),
    "victoire": dict(a1=2.45, e1=0.2, a2=-2.45, e2=-0.2, mouth=1.0, look=0.5, eyes="closed"),
    "pousse": dict(a1=1.5, e1=0.3, a2=1.3, e2=0.4, lean=0.25, h1=0.5, k1=0.6, h2=-0.4, k2=0.1, mouth=-0.3),
    "porte": dict(a1=2.3, e1=0.9, a2=-2.3, e2=-0.9, mouth=-0.2, look=0.4),
    "mains_hanches": dict(a1=0.6, e1=-1.6, a2=-0.6, e2=1.6, mouth=0.7, lean=-0.05),
    "facepalm": dict(a1=1.6, e1=1.7, a2=-0.1, look=-0.2, mouth=-0.6, eyes="closed"),
    "surpris": dict(a1=0.7, e1=1.6, a2=-0.7, e2=-1.6, lean=-0.1, eyes="wide", mouth=-0.2, look=0.2),
    "peur": dict(lean=-0.25, look=0.7, a1=1.95, e1=1.0, a2=1.7, e2=1.15, h1=0.75, k1=1.35, h2=0.2, k2=1.0,
                 mouth=-0.9, eyes="wide", squash=0.2),
    "accroupi": dict(h1=1.1, k1=2.0, h2=0.6, k2=1.6, lean=0.35, a1=0.9, e1=0.8, a2=0.6, e2=0.9),
    "assis": dict(h1=1.5, k1=1.5, h2=1.4, k2=1.4, a1=0.5, e1=0.8, a2=0.3, e2=0.8),
    "saut": dict(h1=0.6, k1=1.2, h2=-0.3, k2=0.9, a1=2.4, e1=0.2, a2=-2.4, e2=-0.2, mouth=0.8),
    "salut": dict(a1=2.6, e1=0.5, a2=-0.15, mouth=0.9, look=0.2),
}


def get(p):
    """Pose by name, or a dict of overrides."""
    if isinstance(p, dict):
        base = dict(p)
        name = base.pop("base", "neutre")
        q = dict(_P[name])
        q.update(base)
        return rig.pose(**q)
    if p not in _P:
        raise KeyError(f"pose inconnue {p!r}. Poses : {', '.join(sorted(_P))}")
    return rig.pose(**_P[p])


NAMES = sorted(_P)
