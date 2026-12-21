"""One scene: its actors, objects, camera and timed actions, and how a frame of it is drawn.

All state is computed from the time ``t`` alone (no simulation), so any frame can be drawn on its
own: this is what makes ``mimo frame`` and contact sheets instant.
"""

from __future__ import annotations

import json
import math
from functools import lru_cache

from mimo import poses, props, rig
from mimo.easing import ease, ease_in, ease_out, lerp, lerp_pt, progress
from mimo.pen import Pen
from mimo.text import paste_text
from mimo.timing import AnchorError

# Default duration in seconds of each action (None: computed from distance and speed).
DEFAULT_DURATION = dict(
    walk=None, run=None, pose=0.3, hop=0.7, jump=0.6, shake=0.5, wave=1.0, talk=1.0, reach=0.35, appear=0.6,
    pop=0.35, drop=0.4, move=0.6, rotate=0.4, scale=0.4, vanish=0.3, erase=0.5, count=0.8, zoom=0.8, face=0.0,
    show=0.0, hide=0.0, attach=0.0, detach=0.0, color=0.0, look=0.3, text=0.0,
)  # fmt: skip

# Sound played automatically by some actions: (file in sounds/, when (0 start .. 1 end), volume).
AUTO_SFX = dict(
    pop=("pluck_001.ogg", 0.0, 0.45),
    drop=("drop_002.ogg", 1.0, 0.55),
    hop=("drop_004.ogg", 0.8, 0.45),
    jump=("drop_004.ogg", 0.8, 0.45),
    vanish=("minimize_001.ogg", 0.0, 0.35),
    count=("confirmation_001.ogg", 1.0, 0.3),
    shake=("error_006.ogg", 0.0, 0.2),
)

_POSITION_KEYS = ("type", "x", "y", "angle", "scale", "front")


def _duration(action: dict, fallback: float = 0.5) -> float:
    value = action.get("duration", DEFAULT_DURATION.get(action["do"], fallback))
    return fallback if value is None else value


class Scene:
    def __init__(self, spec: dict, clock, index: int, after: float, theme, language):
        self.spec, self.clock, self.index = spec, clock, index
        self.language = language
        self.theme = theme.variant(spec.get("decor"))
        self.start = self._time(spec.get("start", 0), after, f"scenes[{index}].start")
        self.ground = spec.get("ground", 1250)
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
            self.actions.append(action)
        self.actions.sort(key=lambda a: a["_t"])
        known = set(self.actors) | set(self.objects) | {"camera"}
        for action in self.actions:
            if action.get("who") not in known:
                raise SystemExit(f"scenes[{index}]: action for unknown {action.get('who')!r} (known: {sorted(known)})")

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
        for a in self.acts("camera", t):
            d = _duration(a, 0.6)
            u = ease(progress(t, a["_t"], a["_t"] + d))
            if a["do"] == "zoom":
                c = a.get("center", [cx, cy])
                cx, cy, zoom = lerp(cx, c[0], u), lerp(cy, c[1], u), lerp(zoom, a.get("zoom", zoom), u)
            elif a["do"] == "shake":
                r = progress(t, a["_t"], a["_t"] + d)
                if r < 1:
                    amp = a.get("strength", 14) * (1 - r)
                    dx += amp * math.sin(t * 61)
                    dy += amp * math.cos(t * 47)
        return (cx - dx / zoom, cy - dy / zoom, zoom)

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
            u = ease(r)
            if kind == "appear":
                st["reveal"] = ease_out(r) if r < 1 else 1.0
            elif kind == "pop":
                st["reveal"] = 1.0
                st["pop"] = 0.0 if r <= 0 else (1 + 2.2 * (r - 1) ** 3 + 1.2 * (r - 1) ** 2 if r < 1 else 1.0)
            elif kind == "drop":
                st["reveal"] = 1.0
                h = a.get("height", st["y"] + 300)
                st["dy"] = -h * (1 - ease_in(r))
                landed = t - a["_t"] - d
                if r >= 1 and landed < 0.12:  # small bounce on landing
                    st["dy"] -= 12 * math.sin(math.pi * landed / 0.12)
            elif kind == "move":
                to = a.get("to", [st["x"], st["y"]])
                arc = a.get("arc", 0)
                x0, y0 = st["x"], st["y"]
                st["x"], st["y"] = lerp(x0, to[0], u), lerp(y0, to[1], u) - arc * math.sin(math.pi * u)
                if "angle" in a:
                    st["angle"] = lerp(st["angle"], math.radians(a["angle"]), u)
            elif kind == "rotate":
                st["angle"] = lerp(st["angle"], math.radians(a.get("angle", 0)), u)
            elif kind == "scale":
                st["scale"] = lerp(st["scale"], a.get("scale", 1.0), u)
            elif kind == "shake":
                if r < 1:
                    amp = a.get("strength", 10) * (1 - r)
                    st["dx"] += amp * math.sin(t * 45)
                    st["dy"] += amp * 0.4 * math.cos(t * 37)
            elif kind == "vanish":
                st["pop"] *= 1 - ease_in(r)
            elif kind == "erase":
                st["reveal"] = min(st["reveal"], 1 - r)
            elif kind == "count":
                value = lerp(a.get("from", 0), a.get("to", 1), ease_out(r))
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
            raise SystemExit(f"Object {name!r} has no walkable path (use a chart, mountain or line)")
        return self.world(st, geo["path"])

    # ------------------------------------------------------------------ actors

    def actor_state(self, name: str, t: float) -> dict:
        a0 = self.actors[name]
        size = a0.get("size", 150)
        st = dict(
            x=a0.get("x", 540),
            ground=a0.get("ground", self.ground),
            facing=a0.get("facing", 1),
            pose=poses.get(a0.get("pose", "neutral")),
            visible=not a0.get("hidden", False),
            S=size,
            dx=0.0,
            lift=0.0,
        )
        for a in self.acts(name, t):
            kind, start = a["do"], a["_t"]
            if kind in ("walk", "run"):
                self._walk(st, a, t, kind, start, size)
            elif kind == "pose":
                d = a.get("duration", 0.3)
                before = st["pose"]
                st["pose"] = rig.blend(before, poses.get(a.get("pose", "neutral")), ease(progress(t, start, start + d)))
                if "hold" in a:  # return to the previous pose after `hold` seconds
                    t2 = start + d + a["hold"]
                    st["pose"] = rig.blend(st["pose"], before, ease(progress(t, t2, t2 + d)))
            elif kind == "look":
                d = a.get("duration", 0.3)
                target = dict(st["pose"], look=a.get("value", 0.5))
                st["pose"] = rig.blend(st["pose"], target, ease(progress(t, start, start + d)))
            elif kind == "face":
                st["facing"] = a.get("facing", -st["facing"])
            elif kind in ("hop", "jump"):
                self._hop(st, a, t, start)
            elif kind == "shake":
                if progress(t, start, start + a.get("duration", 0.5)) < 1:
                    st["dx"] += a.get("strength", 6) * math.sin(t * 50)
            elif kind == "wave":
                d = a.get("duration", 1.0)
                r = progress(t, start, start + d)
                if 0 < r < 1:
                    hello = poses.get("hello")
                    hello["e1"] = 0.5 + 0.45 * math.sin((t - start) * 14)
                    st["pose"] = rig.blend(st["pose"], hello, min(1.0, ease(r / 0.15), ease((1 - r) / 0.15)))
            elif kind == "talk":
                if start <= t < start + a.get("duration", 1.0):
                    st["pose"] = dict(st["pose"], mouth=0.1 + 0.8 * abs(math.sin((t - start) * 15)))
            elif kind == "reach":
                d = a.get("duration", 0.35)
                target = a.get("target")
                if isinstance(target, str):
                    ts = self.object_state(target, start)
                    target = [ts["x"] + ts["dx"], ts["y"] + ts["dy"]]
                reached = rig.reach(st["pose"], size, st["x"], st["ground"], st["facing"], target, str(a.get("arm", 1)))
                before = st["pose"]
                st["pose"] = rig.blend(before, reached, ease(progress(t, start, start + d)))
                if "hold" in a:
                    t2 = start + d + a["hold"]
                    st["pose"] = rig.blend(st["pose"], before, ease(progress(t, t2, t2 + d)))
            elif kind in ("show", "hide"):
                st["visible"] = kind == "show"
        return st

    def _walk(self, st, a, t, kind, start, size):
        speed = a.get("speed", 600 if kind == "run" else 330)
        if "path" in a:
            path = self.object_path(a["path"], start)
            if a.get("reverse"):
                path = path[::-1]
            lengths = [math.dist(p, q) for p, q in zip(path, path[1:])]
            total = sum(lengths)
            d = a.get("duration", total / speed)
            r = progress(t, start, start + d)
            u = ease(r) if a.get("smooth", True) else r
            remain, pos = total * u, path[0]
            for (p, q), length in zip(zip(path, path[1:]), lengths):
                if remain <= length:
                    pos = lerp_pt(p, q, remain / length if length else 1)
                    break
                remain -= length
                pos = q
            if path[-1][0] != path[0][0]:
                st["facing"] = 1 if path[-1][0] > path[0][0] else -1
            st["x"], st["ground"] = pos
            travelled = total * u
        else:
            x0, to = st["x"], a.get("to", st["x"])
            d = a.get("duration", max(0.3, abs(to - x0) / speed))
            r = progress(t, start, start + d)
            u = ease(r) if a.get("smooth", True) else r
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
            st["pose"] = rig.blend(step, base, progress(r, 0.88, 1.0))

    def _hop(self, st, a, t, start):
        d = a.get("duration", 0.7)
        r = progress(t, start, start + d)
        base = st["pose"]
        to = a.get("to", [st["x"], st["ground"]])
        x0, g0 = st["x"], st["ground"]
        air = progress(r, 0.2, 0.8)  # 0-20 %: crouch, 20-80 %: in the air, 80-100 %: land
        if to[0] != x0:
            st["facing"] = 1 if to[0] > x0 else -1
        st["x"] = lerp(x0, to[0], ease(air))
        st["ground"] = lerp(g0, to[1], ease(air))
        st["lift"] = a.get("height", 110) * math.sin(math.pi * air)
        crouch, leap = poses.get("crouch"), poses.get("leap")
        if r < 0.2:
            p = rig.blend(base, crouch, ease(r / 0.2) * 0.6)
        elif r < 0.8:
            p = rig.blend(rig.blend(base, crouch, 0.6), leap, ease(progress(r, 0.2, 0.45)))
            p = rig.blend(p, crouch, ease(progress(r, 0.65, 0.8)) * 0.6)
        else:
            p = rig.blend(rig.blend(base, crouch, 0.6), base, ease(progress(r, 0.8, 1.0)))
        st["pose"] = p if r < 1 else base

    def actor_joints(self, name: str, t: float) -> dict:
        st = self.actor_state(name, t)
        x = st["x"] + st["dx"]
        return rig.place(st["pose"], st["S"], x, st["ground"] - st["lift"], st["facing"], self.theme.head_k)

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
            n: rig.place(st["pose"], st["S"], st["x"] + st["dx"], st["ground"] - st["lift"], st["facing"], theme.head_k)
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
        for i, st in enumerate(actors.values()):
            if st["visible"]:
                rig.draw(
                    pen, st["pose"], st["S"], st["x"] + st["dx"], st["ground"] - st["lift"], st["facing"],
                    width=6 * st["S"] / 150 * theme.fig_width, color=theme.fig_color, seed=50 + i * 20,
                    fill_head=theme.head_fill, look=theme.look,
                )  # fmt: skip
        for i, name in enumerate(self.objects):
            if name in front:
                self.draw_object(pen, img, name, objects[name], t, i)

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
            if sound == "none":
                continue
            if sound:
                out.append((sound, a["_t"] + d * a.get("sound_at", 0.0), a.get("volume", 0.4)))
            elif a["do"] in AUTO_SFX:
                file, at, volume = AUTO_SFX[a["do"]]
                out.append((file, a["_t"] + d * at, volume))
        return out


@lru_cache(maxsize=512)
def _cached_geometry(kind: str, params_json: str) -> dict:
    return props.BUILDERS[kind](**json.loads(params_json))
