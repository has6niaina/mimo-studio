"""One scene: its actors, objects, camera, effects and timed actions, and how a frame of it is drawn.

All state is computed from the time ``t`` alone (no simulation), so any frame can be drawn on its
own: this is what makes ``mimo frame`` and contact sheets instant.
"""

from __future__ import annotations

import json
import math
import zlib
from functools import lru_cache

from mimo import cartoon, effects, figure, poses, props, rig
from mimo.easing import by_name, ease, ease_bounce, ease_in, ease_out, lerp, lerp_pt, progress
from mimo.pen import Pen
from mimo.text import paste_text
from mimo.timing import AnchorError

FOREVER = 1e9  # duration of looping actions that last until the end of the scene

# Default duration in seconds of each action (None: computed from distance and speed).
DEFAULT_DURATION = dict(
    walk=None, run=None, pose=0.3, hop=0.7, jump=0.6, shake=0.5, wave=1.0, talk=1.0, reach=0.35, appear=0.6,
    pop=0.35, drop=0.4, move=0.6, rotate=0.4, scale=0.4, vanish=0.3, erase=0.5, count=0.8, zoom=0.8, face=0.0,
    show=0.0, hide=0.0, attach=0.0, detach=0.0, color=0.0, look=0.3, text=0.0, emote=1.4, nod=0.6,
    headshake=0.8, dance=2.0, celebrate=1.0, fall=0.7, get_up=0.6, bow=1.0, pulse=0.8, spin=1.0, wiggle=0.6,
    float=FOREVER, bounce=0.6, follow=None, punch=0.35,
)  # fmt: skip
DEFAULT_DURATION.update({kind: d for kind, (d, _count) in effects.PARTICLE_DEFAULTS.items()})

# Sound played automatically by some actions: (file in sounds/, when (0 start .. 1 end), volume).
AUTO_SFX = dict(
    pop=("pluck_001.ogg", 0.0, 0.45),
    drop=("drop_002.ogg", 1.0, 0.55),
    hop=("drop_004.ogg", 0.8, 0.45),
    jump=("drop_004.ogg", 0.8, 0.45),
    vanish=("minimize_001.ogg", 0.0, 0.35),
    count=("confirmation_001.ogg", 1.0, 0.3),
    shake=("error_006.ogg", 0.0, 0.2),
    celebrate=("confirmation_002.ogg", 0.2, 0.45),
    fall=("drop_003.ogg", 0.85, 0.5),
    confetti=("maximize_006.ogg", 0.0, 0.4),
    sparkles=("glass_001.ogg", 0.0, 0.35),
    coins=("confirmation_003.ogg", 0.3, 0.35),
    hearts=("pluck_002.ogg", 0.0, 0.35),
)
EMOTE_SFX = {"?": "question_001.ogg", "!": "select_001.ogg", "idea": "glass_002.ogg", "heart": "pluck_002.ogg"}

_POSITION_KEYS = ("type", "x", "y", "angle", "scale", "front")


def _duration(action: dict, fallback: float = 0.5) -> float:
    value = action.get("duration", DEFAULT_DURATION.get(action["do"], fallback))
    return fallback if value is None else value


def _ease(action: dict, default=ease):
    """The easing an action asks for with ``"ease"``, else ``default``."""
    return by_name(action.get("ease"), default)


def _seed(name: str) -> int:
    return zlib.crc32(name.encode("utf-8"))


class Scene:
    def __init__(self, spec, clock, index, after, theme, language, speaker=None, speech=None, cast=None, talker=None):
        self.spec, self.clock, self.index = spec, clock, index
        self.language = language
        self.theme = theme.variant(spec.get("decor"))
        self.start = self._time(spec.get("start", 0), after, f"scenes[{index}].start")
        self.ground = spec.get("ground", 1250)
        self.speaker = speaker
        self.talker = talker  # who speaks at a time, in a dialogue
        self.speech = speech or (lambda t: 0.0)
        self.cast = cast or {}
        self._looks: dict = {}
        cam = spec.get("camera", {})
        center = cam.get("center", [540, 960])
        self.cam0 = (center[0], center[1], cam.get("zoom", 1.0))
        self.actors = spec.get("actors", {})
        self.objects = {}
        for name, obj in spec.get("objects", {}).items():
            obj = dict(obj)
            if obj.get("type") in props.CURRENCY:
                obj.setdefault("symbol", language.currency)
            self.objects[name] = obj
        self.actions = []
        for i, action in enumerate(spec.get("actions", [])):
            action = dict(action)
            action["_t"] = self._time(action.get("at", 0), self.start, f"scenes[{index}].actions[{i}].at")
            action["_i"] = i
            self.actions.append(action)
        self.actions.sort(key=lambda a: a["_t"])
        known = set(self.actors) | set(self.objects) | {"camera", "fx"}
        for action in self.actions:
            if action.get("who") not in known:
                raise SystemExit(f"scenes[{index}]: action for unknown {action.get('who')!r} (known: {sorted(known)})")
        self.particles = self._particles()

    def _time(self, anchor, after, where):
        try:
            return self.clock(anchor, after=after)
        except AnchorError as exc:
            raise SystemExit(f"{where}: {exc}") from None

    def acts(self, who: str, t: float) -> list[dict]:
        """Actions of ``who`` that have started at time ``t``, in order."""
        return [a for a in self.actions if a["who"] == who and a["_t"] <= t]

    # ------------------------------------------------------------------ camera

    def camera(self, t: float):
        cx, cy, zoom = self.cam0
        dx = dy = 0.0
        punch = 1.0
        for a in self.acts("camera", t):
            d = _duration(a, 0.6)
            r = progress(t, a["_t"], a["_t"] + d)
            u = _ease(a)(r)
            if a["do"] == "zoom":
                c = a.get("center", [cx, cy])
                cx, cy, zoom = lerp(cx, c[0], u), lerp(cy, c[1], u), lerp(zoom, a.get("zoom", zoom), u)
            elif a["do"] == "follow" and a.get("target") in self.actors:
                d = a.get("duration", FOREVER)
                st = self.actor_state(a["target"], min(t, a["_t"] + d))
                off = a.get("offset", [0, 0])
                tx = st["x"] + st["dx"] + off[0]
                ty = st["ground"] - st["lift"] - st["S"] * 0.95 + off[1]
                blend = ease(progress(t, a["_t"], a["_t"] + a.get("blend", 0.6)))
                cx, cy = lerp(cx, tx, blend), lerp(cy, ty, blend)
                zoom = lerp(zoom, a.get("zoom", zoom), blend)
            elif a["do"] == "punch" and r < 1:
                punch *= 1 + a.get("strength", 0.12) * math.sin(math.pi * r) * (1 - r) * 1.6
            elif a["do"] == "shake" and r < 1:
                amp = a.get("strength", 14) * (1 - r)
                dx += amp * math.sin(t * 61)
                dy += amp * math.cos(t * 47)
        return (cx - dx / zoom, cy - dy / zoom, zoom * punch)

    # ------------------------------------------------------------------ objects

    def object_state(self, name: str, t: float) -> dict:
        obj = self.objects[name]
        enters = any(a["do"] in ("appear", "pop", "drop") for a in self.actions if a["who"] == name)
        st = dict(
            x=obj.get("x", 540),
            y=obj.get("y", 960),
            angle=math.radians(obj.get("angle", 0)),
            scale=obj.get("scale", 1.0),
            reveal=0.0 if enters else 1.0,
            dx=0.0,
            dy=0.0,
            params={k: v for k, v in obj.items() if k not in _POSITION_KEYS},
            attach=None,
            pop=1.0,
        )
        for a in self.acts(name, t):
            kind = a["do"]
            d = _duration(a)
            r = progress(t, a["_t"], a["_t"] + d)
            u = _ease(a)(r)
            if kind == "appear":
                st["reveal"] = ease_out(r) if r < 1 else 1.0
            elif kind == "pop":
                st["reveal"] = 1.0
                st["pop"] = 0.0 if r <= 0 else (1 + 2.2 * (r - 1) ** 3 + 1.2 * (r - 1) ** 2 if r < 1 else 1.0)
            elif kind == "drop":
                st["reveal"] = 1.0
                h = a.get("height", st["y"] + 300)
                st["dy"] = -h * (1 - _ease(a, ease_in)(r))
                landed = t - a["_t"] - d
                if r >= 1 and landed < 0.12 and "ease" not in a:  # small bounce on landing
                    st["dy"] -= 12 * math.sin(math.pi * landed / 0.12)
            elif kind == "move":
                to = a.get("to", [st["x"], st["y"]])
                arc = a.get("arc", 0)
                x0, y0 = st["x"], st["y"]
                st["x"], st["y"] = (
                    lerp(x0, to[0], u),
                    lerp(y0, to[1], u) - arc * math.sin(math.pi * min(1.0, max(0.0, u))),
                )
                if "angle" in a:
                    st["angle"] = lerp(st["angle"], math.radians(a["angle"]), u)
            elif kind == "follow":
                self._follow_path(st, a, t)
            elif kind == "rotate":
                st["angle"] = lerp(st["angle"], math.radians(a.get("angle", 0)), u)
            elif kind == "scale":
                st["scale"] = lerp(st["scale"], a.get("scale", 1.0), u)
            elif kind == "spin":
                st["angle"] += 2 * math.pi * a.get("turns", 1) * u
            elif kind == "pulse" and r < 1:
                beats = a.get("count", 2)
                st["scale"] *= 1 + a.get("strength", 0.15) * abs(math.sin(math.pi * beats * r))
            elif kind == "wiggle" and r < 1:
                st["angle"] += math.radians(a.get("strength", 12)) * math.sin(2 * math.pi * 3 * r) * (1 - r)
            elif kind == "float" and r < 1:
                period = a.get("speed", 2.0)
                st["dy"] -= a.get("strength", 10) * math.sin(2 * math.pi * (t - a["_t"]) / period)
            elif kind == "bounce" and r < 1:
                hops = a.get("count", 1)
                st["dy"] -= a.get("height", 60) * abs(math.sin(math.pi * hops * r)) * (1 - 0.5 * r)
            elif kind == "shake" and r < 1:
                amp = a.get("strength", 10) * (1 - r)
                st["dx"] += amp * math.sin(t * 45)
                st["dy"] += amp * 0.4 * math.cos(t * 37)
            elif kind == "vanish":
                st["pop"] *= 1 - ease_in(r)
            elif kind == "erase":
                st["reveal"] = min(st["reveal"], 1 - r)
            elif kind == "count":
                value = lerp(a.get("from", 0), a.get("to", 1), _ease(a, ease_out)(r))
                shown = a.get("format", "{:.0f}").format(value)
                if a.get("decimal_comma", self.language.decimal_comma):
                    shown = shown.replace(".", ",")
                st["params"] = dict(st["params"], text=shown)
            elif kind == "text":
                st["params"] = dict(st["params"], text=a.get("text", ""))
            elif kind == "color":
                st["params"] = dict(st["params"], color=a.get("color", "ink"))
            elif kind == "attach":
                st["attach"] = (a.get("actor"), a.get("limb", "hand1"), a.get("offset", [0, 0]))
                st["reveal"] = max(st["reveal"], 1.0)
            elif kind == "detach":
                if st["attach"]:
                    who, limb, off = st["attach"]
                    joints = self.actor_joints(who, a["_t"])
                    st["x"], st["y"] = joints[limb][0] + off[0], joints[limb][1] + off[1]
                st["attach"] = None
            elif kind in ("show", "hide"):
                st["reveal"] = 1.0 if kind == "show" else 0.0
        return st

    def _follow_path(self, st, a, t):
        """Move an object along the path of another object (chart, mountain, line)."""
        path = self.object_path(a["path"], a["_t"])
        if a.get("reverse"):
            path = path[::-1]
        total = sum(math.dist(p, q) for p, q in zip(path, path[1:]))
        d = a.get("duration", total / a.get("speed", 400))
        x, y = _point_along(path, _ease(a)(progress(t, a["_t"], a["_t"] + d)))
        st["x"], st["y"] = x, y

    def geometry(self, name: str, st: dict, t: float) -> dict:
        kind = self.objects[name].get("type", "text")
        if kind not in props.BUILDERS:
            raise SystemExit(f"Unknown object type {kind!r}. Types: {', '.join(sorted(props.BUILDERS))}")
        params = dict(st["params"])
        if kind in props.ANIMATED:
            return props.BUILDERS[kind](t=t - self.start, **params)
        return _cached_geometry(kind, json.dumps(params, sort_keys=True, ensure_ascii=False))

    @staticmethod
    def world(st: dict, pts):
        """Object-local points -> world points (position, rotation, scale)."""
        c, s = math.cos(st["angle"]), math.sin(st["angle"])
        k = st["scale"] * st["pop"]
        ox, oy = st["x"] + st["dx"], st["y"] + st["dy"]
        return [(ox + (x * c - y * s) * k, oy + (x * s + y * c) * k) for x, y in pts]

    def object_path(self, name: str, t: float):
        st = self.object_state(name, t)
        geo = self.geometry(name, st, t)
        if not geo.get("path"):
            raise SystemExit(f"Object {name!r} has no path to follow (use a chart, mountain or line)")
        return self.world(st, geo["path"])

    # ------------------------------------------------------------------ actors

    def character(self, name: str):
        """The character played by actor ``name``, or ``None`` for the theme's own look."""
        who = self.actors[name].get("character")
        if not who:
            return None
        if who not in self.cast:
            from mimo import characters

            self.cast[who] = characters.find(who)
        return self.cast[who]

    def look_of(self, name: str) -> dict:
        """How actor ``name`` is drawn: its character's look in this scene's theme."""
        if name not in self._looks:
            character = self.character(name)
            self._looks[name] = character.look_for(self.theme) if character else self.theme.look
        return self._looks[name]

    def speaks(self, name: str, t: float) -> bool:
        if self.talker:
            return self.talker(t) == name
        return self.actors[name].get("speaks", name == self.speaker)

    def actor_state(self, name: str, t: float) -> dict:
        a0 = self.actors[name]
        character = self.character(name)
        size = a0.get("size", 150 * (character.size if character else 1.0))
        st = dict(
            x=a0.get("x", 540),
            ground=a0.get("ground", self.ground),
            facing=a0.get("facing", 1),
            pose=poses.get(a0.get("pose", "neutral")),
            visible=not a0.get("hidden", False),
            S=size,
            dx=0.0,
            lift=0.0,
            tilt=0.0,
            emotes=[],
        )
        mouth_busy = False
        for a in self.acts(name, t):
            kind, start = a["do"], a["_t"]
            d = _duration(a)
            r = progress(t, start, start + d)
            if kind in ("walk", "run"):
                self._walk(st, a, t, kind, start, size)
            elif kind == "pose":
                before = st["pose"]
                st["pose"] = rig.blend(before, poses.get(a.get("pose", "neutral")), _ease(a)(r))
                if "hold" in a:  # return to the previous pose after `hold` seconds
                    t2 = start + d + a["hold"]
                    st["pose"] = rig.blend(st["pose"], before, ease(progress(t, t2, t2 + d)))
            elif kind == "look":
                target = dict(st["pose"], look=a.get("value", 0.5))
                st["pose"] = rig.blend(st["pose"], target, _ease(a)(r))
            elif kind == "face":
                st["facing"] = a.get("facing", -st["facing"])
            elif kind in ("hop", "jump", "celebrate"):
                self._hop(st, a, t, start, victory=kind == "celebrate")
            elif kind == "shake" and r < 1:
                st["dx"] += a.get("strength", 6) * math.sin(t * 50)
            elif kind == "wave" and 0 < r < 1:
                hello = poses.get("hello")
                hello["e1"] = 0.5 + 0.45 * math.sin((t - start) * 14)
                st["pose"] = rig.blend(st["pose"], hello, min(1.0, ease(r / 0.15), ease((1 - r) / 0.15)))
            elif kind == "talk" and 0 <= r < 1:
                st["pose"] = dict(st["pose"], open=0.15 + 0.6 * abs(math.sin((t - start) * 15)))
                mouth_busy = True
            elif kind == "reach":
                target = a.get("target")
                if isinstance(target, str):
                    ts = self.object_state(target, start)
                    target = [ts["x"] + ts["dx"], ts["y"] + ts["dy"]]
                look = self.look_of(name)
                reached = rig.reach(
                    st["pose"], size, st["x"], st["ground"], st["facing"], target, str(a.get("arm", 1)), look
                )
                before = st["pose"]
                st["pose"] = rig.blend(before, reached, _ease(a)(r))
                if "hold" in a:
                    t2 = start + d + a["hold"]
                    st["pose"] = rig.blend(st["pose"], before, ease(progress(t, t2, t2 + d)))
            elif kind == "emote" and r < 1:
                st["emotes"].append((a.get("emote", "!"), t - start, d))
            elif kind == "nod" and 0 < r < 1:
                st["pose"] = dict(
                    st["pose"], look=st["pose"]["look"] - 0.35 * math.sin(2 * math.pi * a.get("count", 2) * r)
                )
            elif kind == "headshake" and 0 < r < 1:
                st["pose"] = dict(
                    st["pose"], turn=0.75 * math.sin(2 * math.pi * a.get("count", 2.5) * r) * (1 - r * 0.5)
                )
            elif kind == "dance" and 0 < r < 1:
                self._dance(st, t - start, min(1.0, ease(r / 0.1), ease((1 - r) / 0.1)), a.get("speed", 2.2))
            elif kind == "bow" and 0 < r < 1:
                st["pose"] = dict(st["pose"], lean=st["pose"]["lean"] + 0.7 * math.sin(math.pi * r) ** 0.7)
            elif kind == "fall":
                direction = -1 if a.get("direction", "back") == "back" else 1
                st["tilt"] = direction * 1.45 * _ease(a, ease_bounce)(r)
            elif kind == "get_up":
                st["tilt"] = lerp(st["tilt"], 0.0, _ease(a)(r))
            elif kind in ("show", "hide"):
                st["visible"] = kind == "show"
        self._alive(name, st, t, mouth_busy)
        return st

    def _alive(self, name, st, t, mouth_busy):
        """Small automatic motions: breathing, blinking and lip sync with the narration."""
        a0, p = self.actors[name], dict(st["pose"])
        phase = (_seed(name) % 1000) / 1000 * 2 * math.pi
        if a0.get("idle", True):
            breath = math.sin(2 * math.pi * t / 3.2 + phase)
            p["a1"] += 0.035 * breath
            p["a2"] -= 0.035 * breath
            p["look"] += 0.02 * math.sin(2 * math.pi * t / 4.1 + phase)
        if not mouth_busy and self.speaks(name, t):
            level = self.speech(t)
            if level > 0.03:
                p["open"] = max(p.get("open", 0.0), level)
                p["look"] += 0.05 * level
        if a0.get("blink", True) and p["eyes"] == "dot":
            period = 3.0 + (_seed(name) % 97) / 97 * 1.8
            if (t + phase) % period < 0.13:
                p["eyes"] = "blink"
        p["tilt"] = st["tilt"]
        st["pose"] = p

    def _dance(self, st, age, weight, speed):
        beat = age * speed * math.pi
        groove = rig.pose(
            a1=1.9 + 0.7 * math.sin(beat), e1=0.8, a2=-1.9 - 0.7 * math.sin(beat + math.pi), e2=-0.8,
            lean=0.12 * math.sin(beat), h1=0.15 + 0.25 * max(0.0, math.sin(beat)), k1=0.5 * max(0.0, math.sin(beat)),
            h2=-0.15 + 0.25 * max(0.0, -math.sin(beat)), k2=0.5 * max(0.0, -math.sin(beat)), mouth=0.9, open=0.25,
            look=0.2, eyes="closed", hand1="open", hand2="open",
        )  # fmt: skip
        st["pose"] = rig.blend(st["pose"], groove, weight)
        st["lift"] += 16 * abs(math.sin(beat)) * weight

    def _walk(self, st, a, t, kind, start, size):
        speed = a.get("speed", 600 if kind == "run" else 330)
        smooth = _ease(a) if a.get("smooth", True) else by_name("linear")
        if "path" in a:
            path = self.object_path(a["path"], start)
            if a.get("reverse"):
                path = path[::-1]
            total = sum(math.dist(p, q) for p, q in zip(path, path[1:]))
            d = a.get("duration", total / speed)
            r = progress(t, start, start + d)
            u = smooth(r)
            if path[-1][0] != path[0][0]:
                st["facing"] = 1 if path[-1][0] > path[0][0] else -1
            st["x"], st["ground"] = _point_along(path, u)
            travelled = total * u
        else:
            x0, to = st["x"], a.get("to", st["x"])
            d = a.get("duration", max(0.3, abs(to - x0) / speed))
            r = progress(t, start, start + d)
            u = smooth(r)
            if to != x0 and not a.get("backwards"):
                st["facing"] = 1 if to > x0 else -1
            st["x"] = lerp(x0, to, u)
            travelled = abs(to - x0) * u
            if "ground" in a:
                st["ground"] = lerp(st["ground"], a["ground"], u)
        if 0 < r < 1:
            base = st["pose"]
            if kind == "run":
                base = dict(base, lean=0.22)
            step = rig.walk_pose(travelled / (0.9 * size) * math.pi, base=base, amp=0.6 if kind == "run" else 0.42)
            step["stride"] = progress(r, 0.0, 0.12)  # turn sideways, then back to the front
            st["pose"] = rig.blend(step, base, progress(r, 0.88, 1.0))
            st["lift"] += (5 if kind == "walk" else 12) * abs(math.sin(travelled / (0.9 * size) * math.pi))

    def _hop(self, st, a, t, start, victory=False):
        d = _duration(a, 0.7)
        r = progress(t, start, start + d)
        base = st["pose"]
        to = a.get("to", [st["x"], st["ground"]])
        if isinstance(to, (int, float)):  # "to": x jumps along the same ground
            to = [to, st["ground"]]
        x0, g0 = st["x"], st["ground"]
        air = progress(r, 0.2, 0.8)  # 0-20 %: crouch, 20-80 %: in the air, 80-100 %: land
        if to[0] != x0:
            st["facing"] = 1 if to[0] > x0 else -1
        st["x"] = lerp(x0, to[0], ease(air))
        st["ground"] = lerp(g0, to[1], ease(air))
        st["lift"] = a.get("height", 110) * math.sin(math.pi * air)
        crouch, leap = poses.get("crouch"), poses.get("victory" if victory else "leap")
        if r < 0.2:
            p = rig.blend(base, crouch, ease(r / 0.2) * 0.6)
        elif r < 0.8:
            p = rig.blend(rig.blend(base, crouch, 0.6), leap, ease(progress(r, 0.2, 0.45)))
            p = rig.blend(p, crouch, ease(progress(r, 0.65, 0.8)) * 0.6)
        else:
            end = leap if victory else base
            p = rig.blend(rig.blend(base, crouch, 0.6), end, ease(progress(r, 0.8, 1.0)))
        st["pose"] = p if r < 1 else (leap if victory else base)
        if 0 < r < 1:  # squash before take-off and on landing, stretch in the air
            if r < 0.2:
                squash = 0.35 * math.sin(math.pi * r / 0.2)
            elif r < 0.8:
                squash = -0.3 * math.sin(math.pi * air)
            else:
                squash = 0.35 * math.sin(math.pi * (r - 0.8) / 0.2)
            st["pose"] = dict(st["pose"], squash=squash)

    def actor_joints(self, name: str, t: float) -> dict:
        st = self.actor_state(name, t)
        x = st["x"] + st["dx"]
        return rig.place(st["pose"], st["S"], x, st["ground"] - st["lift"], st["facing"], self.look_of(name))

    # ------------------------------------------------------------------ particles

    def _particles(self) -> list[dict]:
        """Particle bursts: from "fx" actions, and automatic ones (landing dust, celebration)."""
        out = []
        for a in self.actions:
            kind, t0 = a["do"], a["_t"]
            seed = self.index * 1000 + a["_i"]
            if a["who"] == "fx":
                default_d, default_n = effects.PARTICLE_DEFAULTS.get(kind, (1.0, 10))
                out.append(
                    dict(kind=kind, t0=t0, d=a.get("duration", default_d), n=a.get("count", default_n), seed=seed,
                         x=a.get("x", 540), y=a.get("y", 700), actor=a.get("actor"), anchor="head")
                )  # fmt: skip
            elif a["who"] in self.actors and kind in ("hop", "jump", "celebrate"):
                land = t0 + _duration(a, 0.7) * 0.8
                out.append(dict(kind="dust", t0=land, d=0.5, n=6, seed=seed, actor=a["who"], anchor="feet"))
                if kind == "celebrate":
                    out.append(
                        dict(kind="confetti", t0=t0 + 0.15, d=2.0, n=36, seed=seed, actor=a["who"], anchor="head")
                    )
            elif a["who"] in self.actors and kind == "fall":
                land = t0 + _duration(a) * 0.4
                out.append(dict(kind="dust", t0=land, d=0.6, n=8, seed=seed, actor=a["who"], anchor="body"))
        return out

    def _particle_origin(self, fx: dict):
        if not fx.get("actor") or fx["actor"] not in self.actors:
            return fx.get("x", 540), fx.get("y", 700)
        st = self.actor_state(fx["actor"], fx["t0"])
        look = self.look_of(fx["actor"])
        j = rig.place(st["pose"], st["S"], st["x"] + st["dx"], st["ground"] - st["lift"], st["facing"], look)
        if fx["anchor"] == "feet":
            return st["x"], st["ground"]
        if fx["anchor"] == "body":
            return j["hip"][0], st["ground"]
        return j["head"][0], j["head"][1] - st["S"] * 0.3

    # ------------------------------------------------------------------ drawing

    def draw(self, img, t: float):
        pen = Pen(img, boil_seed=int(t * 8) * 0.7, cam=self.camera(t))  # lines "boil" 8 times a second
        theme = self.theme
        if self.ground:
            theme.ground(pen, self.ground, t)
            theme.decor(pen, t, self.ground)
        objects = {n: self.object_state(n, t) for n in self.objects}
        actors = {n: self.actor_state(n, t) for n in self.actors}
        joints = {
            n: rig.place(
                st["pose"], st["S"], st["x"] + st["dx"], st["ground"] - st["lift"], st["facing"], self.look_of(n)
            )
            for n, st in actors.items()
        }
        for st in objects.values():
            if st["attach"]:
                who, limb, off = st["attach"]
                st["x"], st["y"] = joints[who][limb][0] + off[0], joints[who][limb][1] + off[1]
        front = [n for n in self.objects if self.objects[n].get("front") or objects[n]["attach"]]
        for i, name in enumerate(self.objects):
            if name not in front:
                self.draw_object(pen, img, name, objects[name], t, i)
        layer = theme.layer()
        actor_pen = pen if layer is None else Pen(layer, boil_seed=pen.boil, cam=pen.cam)
        actor_pen.hard = layer is not None
        theme.behind(img, [st for st in actors.values() if st["visible"]], self.camera(t))
        for i, (name, st) in enumerate(actors.items()):
            if st["visible"]:
                if self.look_of(name).get("shadow"):
                    x = st["x"] + st["dx"]
                    cartoon.draw_shadow(pen, x, st["ground"], st["S"], st["lift"], theme.shadow_color,
                                        0.5 if self.look_of(name).get("doodle") else 0.8)  # fmt: skip
                pose = dict(st["pose"], marks="") if st["emotes"] else st["pose"]  # one sign at a time
                figure.draw(
                    actor_pen, pose, st["S"], st["x"] + st["dx"], st["ground"] - st["lift"], st["facing"],
                    width=6 * st["S"] / 150 * theme.fig_width, color=theme.fig_color, seed=50 + i * 20,
                    fill_head=theme.head_fill, look=self.look_of(name),
                )  # fmt: skip
        if layer is not None:
            theme.outline(img, layer)
        for i, name in enumerate(self.objects):
            if name in front:
                self.draw_object(pen, img, name, objects[name], t, i)
        self._draw_effects(pen, img, t, actors, joints)
        theme.finish(img, t)

    def _draw_effects(self, pen, img, t, actors, joints):
        palette, ink = self.theme.stroke, self.theme.stroke["ink"]
        for fx in self.particles:
            if fx["t0"] <= t <= fx["t0"] + fx["d"]:
                x, y = self._particle_origin(fx)
                effects.draw_particles(pen, fx["kind"], t - fx["t0"], fx["d"], x, y, fx["n"], fx["seed"], palette, ink)

        def put_text(text, x, y, size, colour):
            sx, sy = pen.xf(x, y)
            paste_text(
                img, text, sx, sy, size, self.theme.text.get(colour, self.theme.text["ink"]), anchor="mm", weight=2,
                scale=pen.k, stroke=self.theme.text_stroke, language=self.language.code,
            )  # fmt: skip

        for name, st in actors.items():
            if not st["visible"]:
                continue
            r = rig.HEAD_R * st["S"] * self.look_of(name).get("head_k", 1.0)
            for kind, age, d in st["emotes"]:
                effects.draw_emote(pen, kind, age, d, joints[name]["head"], r, st["facing"], palette, ink, put_text)

    def draw_object(self, pen, img, name: str, st: dict, t: float, idx: int):
        if st["reveal"] <= 0 or st["pop"] <= 0.01:
            return
        geo = self.geometry(name, st, t)
        k = st["scale"] * st["pop"]
        strokes = geo["strokes"]
        lengths = [sum(math.dist(p, q) for p, q in zip(s["pts"], s["pts"][1:])) for s in strokes]
        total = sum(lengths) or 1.0
        if st["reveal"] >= 1:
            for pts, colour in geo["fills"]:
                pen.poly_fill(self.world(st, pts), self.theme.stroke[colour])
        ink_left = st["reveal"] * total  # strokes are drawn one after another
        for j, (stroke, length) in enumerate(zip(strokes, lengths)):
            if ink_left <= 0:
                break
            part = 1.0 if ink_left >= length else ink_left / length
            ink_left -= length
            pen.line(
                self.world(st, stroke["pts"]), 5 * stroke["w"] * max(0.5, k) ** 0.5, self.theme.stroke[stroke["c"]],
                amp=1.3, seed=200 + idx * 13 + j, reveal=part,
            )  # fmt: skip
        text_reveal = st["reveal"] if not strokes else progress(st["reveal"], 0.6, 1.0)
        for txt, x, y, size, colour in geo["texts"]:
            if not txt:
                continue
            ((sx, sy),) = [pen.xf(*q) for q in self.world(st, [(x, y)])]
            paste_text(
                img, str(txt), sx, sy, size, self.theme.text.get(colour, self.theme.text["ink"]), reveal=text_reveal,
                anchor="mm", weight=2, scale=k * pen.k, angle=-math.degrees(st["angle"]), stroke=self.theme.text_stroke,
                language=self.language.code,
            )  # fmt: skip

    def sfx(self) -> list[tuple]:
        """Sound effects of this scene: [(file, time, volume)]."""
        out = []
        for a in self.actions:
            sound = a.get("sound")
            d = a.get("duration", DEFAULT_DURATION.get(a["do"], 0.5)) or 0.0  # walks: sound at the start
            d = min(d, 10.0)
            if sound == "none":
                continue
            if sound:
                out.append((sound, a["_t"] + d * a.get("sound_at", 0.0), a.get("volume", 0.4)))
            elif a["do"] == "emote" and a.get("emote", "!") in EMOTE_SFX:
                out.append((EMOTE_SFX[a.get("emote", "!")], a["_t"], 0.35))
            elif a["do"] in AUTO_SFX:
                file, at, volume = AUTO_SFX[a["do"]]
                out.append((file, a["_t"] + d * at, volume))
        return out


def _point_along(path, u: float):
    """The point at fraction ``u`` of a polyline's length."""
    lengths = [math.dist(p, q) for p, q in zip(path, path[1:])]
    remain, pos = sum(lengths) * max(0.0, min(1.0, u)), path[0]
    for (p, q), length in zip(zip(path, path[1:]), lengths):
        if remain <= length:
            return lerp_pt(p, q, remain / length if length else 1)
        remain -= length
        pos = q
    return pos


@lru_cache(maxsize=512)
def _cached_geometry(kind: str, params_json: str) -> dict:
    return props.BUILDERS[kind](**json.loads(params_json))
