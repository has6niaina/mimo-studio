"""A1 'Noir & blanc' engine: one JSON scene file -> voiced, captioned 9:16 video.

Usage:
  python -m studio.a1 projets/mon-film/scene.json            # full render
  python -m studio.a1 projets/mon-film/scene.json --planche  # contact sheet, 1 image/s
  python -m studio.a1 projets/mon-film/scene.json --image 4.2 # one frame
"""
import argparse
import json
import math
import re
import subprocess
import unicodedata
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw

from . import film, poses, props, rig, styles, voice
from .pen import (SS, Pen, ease, ease_in, ease_out, font, lerp, lerp_pt, paste_text, seg, text_layer)


DEFAULT_DUR = dict(walk=None, run=None, pose=0.3, hop=0.7, jump=0.6, shake=0.5, wave=1.0, talk=1.0, reach=0.35,
                   appear=0.6, pop=0.35, drop=0.4, move=0.6, rotate=0.4, scale=0.4, vanish=0.3, erase=0.5,
                   count=0.8, zoom=0.8, face=0.0, show=0.0, hide=0.0, attach=0.0, detach=0.0, color=0.0, look=0.3,
                   text=0.0)

AUTO_SFX = dict(pop=("pluck_001.ogg", 0.0, 0.45), drop=("drop_002.ogg", 1.0, 0.55), hop=("drop_004.ogg", 0.8, 0.45),
                jump=("drop_004.ogg", 0.8, 0.45), vanish=("minimize_001.ogg", 0.0, 0.35),
                count=("confirmation_001.ogg", 1.0, 0.3), shake=("error_006.ogg", 0.0, 0.2))


def _norm(s):
    s = s.replace("’", "'").lower()
    return "".join(c for c in s if c.isalnum() or c == "'")


def _plain(s):
    return "".join(c for c in unicodedata.normalize("NFD", _norm(s)) if unicodedata.category(c) != "Mn")


class Clock:
    """Resolve 'mot', 'mot#2', 'mot+0.3', 'fin:mot', 'fin', or numbers into seconds."""

    def __init__(self, words, duration):
        self.words, self.duration = words, duration

    def __call__(self, at, after=0.0):
        """Words are searched from `after` on (the scene start), so 'rien' = first 'rien' of this scene."""
        if at is None:
            return 0.0
        if isinstance(at, (int, float)):
            return float(at)
        s = str(at).strip()
        m = re.match(r"^(fin:)?(.*?)(?:#(\d+))?\s*([+-]\s*\d+(?:\.\d+)?)?$", s)
        end, needle, nth, off = m.group(1), m.group(2).strip(), int(m.group(3) or 1), m.group(4)
        off = float(off.replace(" ", "")) if off else 0.0
        if needle == "fin" and not end:
            return self.duration + off
        try:
            return float(needle) + off
        except ValueError:
            pass
        key = _plain(needle)
        pool = [w for w in self.words if w["start"] >= after - 0.05]
        hits = [w for w in pool if _plain(w["word"]) == key] or [w for w in pool if key and key in _plain(w["word"])]
        if len(hits) < nth:
            raise SystemExit(f"Repère introuvable : {at!r} (cherché après {after:.2f}s). Mots : " + " ".join(w["word"] for w in pool))
        return hits[nth - 1]["end" if end else "start"] + off


# ---------------------------------------------------------------- captions
GLUE = {"un", "une", "le", "la", "les", "des", "du", "de", "d'un", "d'une", "au", "aux", "pour", "tu", "il", "elle",
        "on", "je", "ne", "te", "se", "me", "et", "ou", "si", "en", "a", "à", "ton", "ta", "tes", "mon", "ma", "son", "sa",
        "ce", "cette", "qui", "que", "plus", "tres", "très", "par", "sur", "dans", "avec", "sans", "nous", "vous",
        "deux", "trois", "quatre", "cinq", "dix", "vingt", "trente", "cent", "mille"}


def caption_groups(words, text, maxc=34):
    src = text.replace("’", "'")
    low = src.lower()
    spans, pos = [], 0
    for w in words:
        ww = w["word"].replace("’", "'").lower()
        i = low.find(ww, pos)
        if i < 0 or i - pos > 40:
            spans.append(None)
            continue
        spans.append((i, i + len(ww)))
        pos = i + len(ww)
    def length(idx):
        return len(" ".join(words[j]["word"] for j in idx))

    clauses, cur = [], []
    for k in range(len(words)):
        cur.append(k)
        if spans[k] and k + 1 < len(words) and spans[k + 1]:
            between = src[spans[k][1]:spans[k + 1][0]]
        elif spans[k]:
            between = src[spans[k][1]:spans[k][1] + 2]
        else:
            between = ""
        between = words[k]["word"][-1:] + between
        if any(c in between for c in ".?!:;…") or ("," in between and length(cur) >= 10):
            clauses.append(cur)
            cur = []
    if cur:
        clauses.append(cur)

    def split(idx):
        if length(idx) <= maxc or len(idx) < 2:
            return [idx]
        best, cut = None, 1
        for c in range(1, len(idx)):
            left, right = idx[:c], idx[c:]
            cost = abs(length(left) - length(right))
            if _plain(words[idx[c - 1]]["word"]) in GLUE:
                cost += 100
            if best is None or cost < best:
                best, cut = cost, c
        return split(idx[:cut]) + split(idx[cut:])

    groups = [g for c in clauses for g in split(c)]
    cues = []
    for gi, g in enumerate(groups):
        a, b = g[0], g[-1]
        if spans[a] and spans[b]:
            j = spans[b][1]
            while j < len(src) and src[j] in " .,?!:;…»":
                j += 1
            disp = src[spans[a][0]:j].strip()
            disp = re.sub(r"\s+([?!:;»])", "\u00a0\\1", disp)
        else:
            disp = " ".join(words[i]["word"] for i in g)
        # time of each displayed token = first word that starts inside it
        toks, t_starts, cursor = disp.split(" "), [], spans[a][0] if spans[a] else 0
        token_ranges = []
        for tok in toks:
            i = src.find(tok.replace("\u00a0", " ").split("\u00a0")[0], cursor)
            i = cursor if i < 0 else i
            token_ranges.append((i, i + len(tok)))
            cursor = i + len(tok)
        for (i0, i1) in token_ranges:
            ts = [words[k]["start"] for k in g if spans[k] and i0 <= spans[k][0] < i1]
            t_starts.append(min(ts) if ts else None)
        last = words[a]["start"]
        for i, v in enumerate(t_starts):
            last = v if v is not None else last
            t_starts[i] = last
        start = words[a]["start"]
        end = words[b]["end"] + 0.5
        if gi + 1 < len(groups):
            nxt = words[groups[gi + 1][0]]["start"]
            end = nxt - 0.03 if nxt - words[b]["end"] < 0.9 else min(end, nxt - 0.03)
        cues.append(dict(start=start, end=end, tokens=toks, token_starts=t_starts))
    return cues


def draw_caption(img, cue, t, y, size, color, hl, stroke=None, index=2):
    """One line, baseline-aligned; the word being spoken is highlighted."""
    f = font(size * SS, index)
    sw = stroke[0] * SS if stroke else 0
    d = ImageDraw.Draw(img)
    space = f.getlength(" ")
    widths = [f.getlength(tok) for tok in cue["tokens"]]
    x = 540 * SS - (sum(widths) + space * (len(widths) - 1)) / 2
    cur = max([i for i, ts in enumerate(cue["token_starts"]) if ts <= t] or [0])
    for i, tok in enumerate(cue["tokens"]):
        d.text((x, y * SS), tok, font=f, fill=hl if (hl and i == cur) else color, anchor="ls",
               stroke_width=sw, stroke_fill=stroke[1] if stroke else None)
        x += widths[i] + space


# ---------------------------------------------------------------- scene model
class Scene:
    def __init__(self, spec, clock, index, after=0.0, style=None):
        self.spec, self.clock, self.index = spec, clock, index
        self.style = (style or styles.get("a1")).variant(spec.get("decor"))
        self.start = clock(spec.get("debut", 0), after=after)
        self.ground = spec.get("sol", 1250)
        cam = spec.get("camera", {})
        self.cam0 = (cam.get("centre", [540, 960])[0], cam.get("centre", [540, 960])[1], cam.get("zoom", 1.0))
        self.actors = spec.get("acteurs", {})
        self.props = spec.get("objets", {})
        self.actions = []
        for a in spec.get("actions", []):
            a = dict(a)
            a["_t"] = clock(a.get("a", a.get("à", 0)), after=self.start)
            self.actions.append(a)
        self.actions.sort(key=lambda a: a["_t"])
        known = set(self.actors) | set(self.props) | {"camera"}
        for a in self.actions:
            if a.get("qui") not in known:
                raise SystemExit(f"Scène {index + 1} : action pour {a.get('qui')!r} inconnu (connus : {sorted(known)})")

    def acts(self, who, t):
        return [a for a in self.actions if a["qui"] == who and a["_t"] <= t]

    # -------------------------------------------------- camera
    def camera(self, t):
        cx, cy, z = self.cam0
        dx = dy = 0.0
        for a in self.acts("camera", t):
            d = a.get("duree", DEFAULT_DUR.get(a["fait"], 0.6))
            u = ease(seg(t, a["_t"], a["_t"] + d))
            if a["fait"] == "zoom":
                c = a.get("centre", [cx, cy])
                cx, cy, z = lerp(cx, c[0], u), lerp(cy, c[1], u), lerp(z, a.get("zoom", z), u)
            elif a["fait"] == "shake":
                r = seg(t, a["_t"], a["_t"] + d)
                if r < 1:
                    amp = a.get("force", 14) * (1 - r)
                    dx += amp * math.sin(t * 61)
                    dy += amp * math.cos(t * 47)
        return (cx - dx / z, cy - dy / z, z)

    # -------------------------------------------------- props (without attachment)
    def prop_state(self, name, t):
        p = self.props[name]
        acts = self.acts(name, t)
        enters = any(a["fait"] in ("appear", "pop", "drop") for a in self.actions if a["qui"] == name)
        st = dict(x=p.get("x", 540), y=p.get("y", 960), angle=math.radians(p.get("angle", 0)),
                  scale=p.get("echelle", 1.0), reveal=0.0 if enters else 1.0, dx=0.0, dy=0.0,
                  params={k: v for k, v in p.items() if k not in ("type", "x", "y", "angle", "echelle", "devant")},
                  attach=None, pop=1.0)
        for a in acts:
            kind = a["fait"]
            d = a.get("duree", DEFAULT_DUR.get(kind, 0.5))
            r = seg(t, a["_t"], a["_t"] + d)
            u = ease(r)
            if kind == "appear":
                st["reveal"] = ease_out(r) if r < 1 else 1.0
            elif kind == "pop":
                st["reveal"] = 1.0
                st["pop"] = 0.0 if r <= 0 else (1 + 2.2 * (r - 1) ** 3 + 1.2 * (r - 1) ** 2 if r < 1 else 1.0)
            elif kind == "drop":
                st["reveal"] = 1.0
                h = a.get("hauteur", st["y"] + 300)
                st["dy"] = -h * (1 - ease_in(r))
                if r >= 1 and t - a["_t"] - d < 0.12:
                    st["dy"] -= 12 * math.sin(math.pi * (t - a["_t"] - d) / 0.12)
            elif kind == "move":
                to = a.get("vers", [st["x"], st["y"]])
                arc = a.get("arc", 0)
                x0, y0 = st["x"], st["y"]
                st["x"], st["y"] = lerp(x0, to[0], u), lerp(y0, to[1], u) - arc * math.sin(math.pi * u)
                if "angle" in a:
                    st["angle"] = lerp(st["angle"], math.radians(a["angle"]), u)
            elif kind == "rotate":
                st["angle"] = lerp(st["angle"], math.radians(a.get("angle", 0)), u)
            elif kind == "scale":
                st["scale"] = lerp(st["scale"], a.get("echelle", 1.0), u)
            elif kind == "shake":
                if r < 1:
                    amp = a.get("force", 10) * (1 - r)
                    st["dx"] += amp * math.sin(t * 45)
                    st["dy"] += amp * 0.4 * math.cos(t * 37)
            elif kind == "vanish":
                st["pop"] *= 1 - ease_in(r)
            elif kind == "erase":
                st["reveal"] = min(st["reveal"], 1 - r)
            elif kind == "count":
                v = lerp(a.get("de", 0), a.get("jusqua", 1), ease_out(r))
                txt = a.get("format", "{:.0f}").format(v)
                if a.get("virgule", True):
                    txt = txt.replace(".", ",")
                st["params"] = dict(st["params"], texte=txt)
            elif kind == "text":
                st["params"] = dict(st["params"], texte=a.get("texte", ""))
            elif kind == "color":
                st["params"] = dict(st["params"], couleur=a.get("couleur", "ink"))
            elif kind == "attach":
                st["attach"] = (a.get("acteur"), a.get("membre", "hand1"), a.get("decalage", [0, 0]))
                st["reveal"] = max(st["reveal"], 1.0)
            elif kind == "detach":
                if st["attach"]:
                    who, joint, off = st["attach"]
                    J = self.actor_joints(who, a["_t"])
                    st["x"], st["y"] = J[joint][0] + off[0], J[joint][1] + off[1]
                st["attach"] = None
            elif kind in ("show", "hide"):
                st["reveal"] = 1.0 if kind == "show" else 0.0
        return st

    def geometry(self, name, st, t):
        p = self.props[name]
        kind = p.get("type", "texte")
        if kind not in props.BUILDERS:
            raise SystemExit(f"Objet inconnu {kind!r}. Objets : {', '.join(sorted(props.BUILDERS))}")
        params = dict(st["params"])
        if kind in props.ANIMATED:
            return props.BUILDERS[kind](t=t - self.start, **params)
        return _cached_geo(kind, json.dumps(params, sort_keys=True, ensure_ascii=False))

    def world(self, st, pts):
        c, s = math.cos(st["angle"]), math.sin(st["angle"])
        k = st["scale"] * st["pop"]
        ox, oy = st["x"] + st["dx"], st["y"] + st["dy"]
        return [(ox + (x * c - y * s) * k, oy + (x * s + y * c) * k) for x, y in pts]

    def prop_path(self, name, t):
        st = self.prop_state(name, t)
        g = self.geometry(name, st, t)
        if not g.get("path"):
            raise SystemExit(f"L'objet {name!r} n'a pas de chemin (graphique, montagne ou trait seulement)")
        return self.world(st, g["path"])

    # -------------------------------------------------- actors
    def actor_state(self, name, t):
        a0 = self.actors[name]
        S = a0.get("taille", 150)
        st = dict(x=a0.get("x", 540), ground=a0.get("sol", self.ground), facing=a0.get("sens", 1),
                  pose=poses.get(a0.get("pose", "neutre")), visible=not a0.get("cache", False), S=S, dx=0.0, lift=0.0)
        for a in self.acts(name, t):
            kind = a["fait"]
            start = a["_t"]
            if kind in ("walk", "run"):
                speed = a.get("vitesse", 600 if kind == "run" else 330)
                if "chemin" in a:
                    path = self.prop_path(a["chemin"], start)
                    if a.get("inverse"):
                        path = path[::-1]
                    lens = [math.dist(p, q) for p, q in zip(path, path[1:])]
                    total = sum(lens)
                    d = a.get("duree", total / speed)
                    r = seg(t, start, start + d)
                    u = ease(r) if a.get("doux", True) else r
                    remain, pos = total * u, path[0]
                    for (p, q), L in zip(zip(path, path[1:]), lens):
                        if remain <= L:
                            pos = lerp_pt(p, q, remain / L if L else 1)
                            break
                        remain -= L
                        pos = q
                    if path[-1][0] != path[0][0]:
                        st["facing"] = 1 if path[-1][0] > path[0][0] else -1
                    st["x"], st["ground"] = pos
                    traveled = total * u
                else:
                    x0, to = st["x"], a.get("vers", st["x"])
                    d = a.get("duree", max(0.3, abs(to - x0) / speed))
                    r = seg(t, start, start + d)
                    u = ease(r) if a.get("doux", True) else r
                    if to != x0 and not a.get("recule"):
                        st["facing"] = 1 if to > x0 else -1
                    st["x"] = lerp(x0, to, u)
                    traveled = abs(to - x0) * u
                    if "sol" in a:
                        st["ground"] = lerp(st["ground"], a["sol"], u)
                if 0 < r < 1:
                    base = st["pose"]
                    if kind == "run":
                        base = dict(base, lean=0.22)
                    w = rig.walk_pose(traveled / (0.9 * S) * math.pi, base=base, amp=0.6 if kind == "run" else 0.42)
                    st["pose"] = rig.blend(w, base, seg(r, 0.88, 1.0))
            elif kind == "pose":
                d = a.get("duree", 0.3)
                prev = st["pose"]
                target = poses.get(a.get("pose", "neutre"))
                st["pose"] = rig.blend(prev, target, ease(seg(t, start, start + d)))
                if "tenir" in a:
                    t2 = start + d + a["tenir"]
                    st["pose"] = rig.blend(st["pose"], prev, ease(seg(t, t2, t2 + d)))
            elif kind == "look":
                d = a.get("duree", 0.3)
                st["pose"] = rig.blend(st["pose"], dict(st["pose"], look=a.get("valeur", 0.5)), ease(seg(t, start, start + d)))
            elif kind == "face":
                st["facing"] = a.get("sens", -st["facing"])
            elif kind in ("hop", "jump"):
                d = a.get("duree", 0.7)
                r = seg(t, start, start + d)
                base = st["pose"]
                to = a.get("vers", [st["x"], st["ground"]])
                x0, g0 = st["x"], st["ground"]
                ua = seg(r, 0.2, 0.8)
                if to[0] != x0:
                    st["facing"] = 1 if to[0] > x0 else -1
                st["x"] = lerp(x0, to[0], ease(ua))
                st["ground"] = lerp(g0, to[1], ease(ua))
                st["lift"] = a.get("hauteur", 110) * math.sin(math.pi * ua)
                crouch, air = poses.get("accroupi"), poses.get("saut")
                if r < 0.2:
                    p = rig.blend(base, crouch, ease(r / 0.2) * 0.6)
                elif r < 0.8:
                    p = rig.blend(rig.blend(base, crouch, 0.6), air, ease(seg(r, 0.2, 0.45)))
                    p = rig.blend(p, crouch, ease(seg(r, 0.65, 0.8)) * 0.6)
                else:
                    p = rig.blend(rig.blend(base, crouch, 0.6), base, ease(seg(r, 0.8, 1.0)))
                st["pose"] = p if r < 1 else base
            elif kind == "shake":
                d = a.get("duree", 0.5)
                r = seg(t, start, start + d)
                if r < 1:
                    st["dx"] += a.get("force", 6) * math.sin(t * 50)
            elif kind == "wave":
                d = a.get("duree", 1.0)
                r = seg(t, start, start + d)
                if 0 < r < 1:
                    w = poses.get("salut")
                    w["e1"] = 0.5 + 0.45 * math.sin((t - start) * 14)
                    st["pose"] = rig.blend(st["pose"], w, min(1.0, ease(r / 0.15), ease((1 - r) / 0.15)))
            elif kind == "talk":
                d = a.get("duree", 1.0)
                if start <= t < start + d:
                    st["pose"] = dict(st["pose"], mouth=0.1 + 0.8 * abs(math.sin((t - start) * 15)))
            elif kind == "reach":
                d = a.get("duree", 0.35)
                tgt = a.get("cible")
                if isinstance(tgt, str):
                    ps = self.prop_state(tgt, start)
                    tgt = [ps["x"] + ps["dx"], ps["y"] + ps["dy"]]
                q = rig.reach(st["pose"], S, st["x"], st["ground"], st["facing"], tgt, str(a.get("bras", 1)))
                prev = st["pose"]
                st["pose"] = rig.blend(prev, q, ease(seg(t, start, start + d)))
                if "tenir" in a:
                    t2 = start + d + a["tenir"]
                    st["pose"] = rig.blend(st["pose"], prev, ease(seg(t, t2, t2 + d)))
            elif kind in ("show", "hide"):
                st["visible"] = kind == "show"
        return st

    def actor_joints(self, name, t):
        st = self.actor_state(name, t)
        return rig.place(st["pose"], st["S"], st["x"] + st["dx"], st["ground"] - st["lift"], st["facing"], self.style.head_k)

    # -------------------------------------------------- draw
    def draw(self, img, t):
        pen = Pen(img, boil_seed=int(t * 8) * 0.7, cam=self.camera(t))
        sty = self.style
        if self.ground:
            sty.ground(pen, self.ground, t)
            sty.decor(pen, t, self.ground)
        pstates = {n: self.prop_state(n, t) for n in self.props}
        astates = {n: self.actor_state(n, t) for n in self.actors}
        joints = {}
        for n, st in astates.items():
            joints[n] = rig.place(st["pose"], st["S"], st["x"] + st["dx"], st["ground"] - st["lift"], st["facing"],
                                  sty.head_k)
        for n, st in pstates.items():
            if st["attach"]:
                who, joint, off = st["attach"]
                st["x"], st["y"] = joints[who][joint][0] + off[0], joints[who][joint][1] + off[1]
        front = [n for n in self.props if self.props[n].get("devant") or pstates[n]["attach"]]
        for i, n in enumerate(self.props):
            if n not in front:
                self.draw_prop(pen, img, n, pstates[n], t, i)
        for i, (n, st) in enumerate(astates.items()):
            if st["visible"]:
                rig.draw(pen, st["pose"], st["S"], st["x"] + st["dx"], st["ground"] - st["lift"], st["facing"],
                         width=6 * st["S"] / 150 * sty.fig_width, color=sty.fig_color, seed=50 + i * 20,
                         fill_head=sty.head_fill, look=sty.look)
        for i, n in enumerate(self.props):
            if n in front:
                self.draw_prop(pen, img, n, pstates[n], t, i)

    def draw_prop(self, pen, img, name, st, t, idx):
        if st["reveal"] <= 0 or st["pop"] <= 0.01:
            return
        g = self.geometry(name, st, t)
        k = st["scale"] * st["pop"]
        strokes = g["strokes"]
        lens = [sum(math.dist(p, q) for p, q in zip(s["pts"], s["pts"][1:])) for s in strokes]
        total = sum(lens) or 1.0
        if st["reveal"] >= 1:
            for pts, c in g["fills"]:
                pen.poly_fill(self.world(st, pts), self.style.stroke[c])
        done = st["reveal"] * total
        for j, (s, L) in enumerate(zip(strokes, lens)):
            if done <= 0:
                break
            part = 1.0 if done >= L else done / L
            done -= L
            pen.line(self.world(st, s["pts"]), 5 * s["w"] * max(0.5, k) ** 0.5, self.style.stroke[s["c"]], amp=1.3,
                     seed=200 + idx * 13 + j, reveal=part)
        tr = st["reveal"] if not strokes else seg(st["reveal"], 0.6, 1.0)
        for txt, x, y, size, c in g["texts"]:
            if not txt:
                continue
            (sx, sy), = [pen.xf(*q) for q in self.world(st, [(x, y)])]
            paste_text(img, str(txt), sx, sy, size, self.style.text.get(c, self.style.text["ink"]), reveal=tr,
                       anchor="mm", index=2, scale=k * pen.k, angle=-math.degrees(st["angle"]),
                       stroke=self.style.text_stroke)

    def sfx(self):
        out = []
        for a in self.actions:
            snd = a.get("son")
            d = a.get("duree", DEFAULT_DUR.get(a["fait"], 0.5)) or 0.0
            if snd == "aucun":
                continue
            if snd:
                out.append((snd, a["_t"] + d * a.get("son_a", 0.0), a.get("volume", 0.4)))
            elif a["fait"] in AUTO_SFX:
                f, at, vol = AUTO_SFX[a["fait"]]
                out.append((f, a["_t"] + d * at, vol))
        return out


@lru_cache(maxsize=512)
def _cached_geo(kind, params_json):
    return props.BUILDERS[kind](**json.loads(params_json))


# ---------------------------------------------------------------- film
def default_style():
    """Studio-wide default theme, from config.json at the project root (a2 = pop couleur)."""
    cfg = Path(__file__).resolve().parents[1] / "config.json"
    if cfg.exists():
        return json.loads(cfg.read_text()).get("style", "a1")
    return "a1"


class Film:
    def __init__(self, spec_path, style=None):
        self.path = Path(spec_path).resolve()
        self.dir = self.path.parent
        self.spec = json.loads(self.path.read_text())
        sp = self.spec
        self.style = styles.get(style or sp.get("style", default_style()))
        audio = self.dir / "audio"
        key = json.dumps([sp["texte"], sp.get("voix", "fr-FR-HenriNeural"), sp.get("debit", "+0%")], ensure_ascii=False)
        if (audio / "key.json").exists() and (audio / "key.json").read_text() == key and (audio / "voice.wav").exists():
            words = json.loads((audio / "words.json").read_text())
            dur = voice._duration(audio / "voice.wav")
        else:
            r = voice.synth(sp["texte"], audio, voice=sp.get("voix", "fr-FR-HenriNeural"), rate=sp.get("debit", "+0%"))
            words, dur = r["words"], r["duration"]
            (audio / "key.json").write_text(key)
        self.words = words
        self.duration = round(dur + sp.get("fin_silence", 0.4), 2)
        self.clock = Clock(words, dur)
        self.scenes, prev = [], 0.0
        for i, s in enumerate(sp["scenes"]):
            sc = Scene(s, self.clock, i, after=prev + 0.01 if i else 0.0, style=self.style)
            self.scenes.append(sc)
            prev = sc.start
        cap = sp.get("sous_titres", {})
        self.cap = dict(y=cap.get("y", 1470), size=cap.get("taille", 52), hl=cap.get("surligne", True))
        self.cues = caption_groups(words, sp["texte"], cap.get("max_car", 34)) if cap.get("actifs", True) else []

    def scene_at(self, t):
        cur = self.scenes[0]
        for s in self.scenes:
            if s.start <= t:
                cur = s
        return cur

    def frame(self, img, t):
        scene = self.scene_at(t)
        bg = scene.style.background()
        if bg is not None:
            img.paste(bg)
        scene.draw(img, t)
        cap = self.style.caption
        for c in self.cues:
            if c["start"] <= t < c["end"]:
                draw_caption(img, c, t, self.cap["y"], self.cap["size"], cap["color"],
                             cap["hl"] if self.cap["hl"] else None, cap["stroke"], cap["index"])

    def all_sfx(self):
        out = []
        for i, s in enumerate(self.scenes):
            end = self.scenes[i + 1].start if i + 1 < len(self.scenes) else self.duration
            out += [x for x in s.sfx() if s.start - 0.01 <= x[1] < end]
        if self.spec.get("son_transition"):
            out += [(self.spec["son_transition"], s.start, 0.3) for s in self.scenes[1:]]
        return out

    def render(self):
        name = self.spec.get("sortie", self.dir.name + ".mp4")
        if self.style.name != self.spec.get("style", default_style()):
            name = name.replace(".mp4", f"-{self.style.name}.mp4")
        pic = self.dir / f"picture-{self.style.name}.mp4"
        film.render(pic, self.duration, self.frame, self.style.bg_color)
        music = self.spec.get("musique")
        film.mix_and_mux(pic, self.dir / "audio/voice.wav", self.all_sfx(), self.dir / name, self.duration,
                         music=(self.dir / music["fichier"], music.get("volume", 0.12)) if music else None)
        pic.unlink(missing_ok=True)
        return self.dir / name

    def still(self, t, out):
        film.still(out, t, self.frame, self.style.bg_color)

    def sheet(self, out, step=1.0, cols=8):
        n = int(self.duration / step) + 1
        thumbs = []
        for i in range(n):
            t = min(i * step + 0.5 * step, self.duration - 0.05)
            img = Image.new("RGB", (1080 * SS, 1920 * SS), self.style.bg_color)
            self.frame(img, t)
            th = img.resize((270, 480), Image.LANCZOS)
            ImageDraw.Draw(th).text((8, 6), f"{t:.1f}s", fill=(255, 90, 90))
            thumbs.append(th)
        rows = math.ceil(len(thumbs) / cols)
        sheet = Image.new("RGB", (cols * 274, rows * 484), (90, 90, 90))
        for i, th in enumerate(thumbs):
            sheet.paste(th, ((i % cols) * 274 + 2, (i // cols) * 484 + 2))
        sheet.save(out, quality=88)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("scene")
    ap.add_argument("--image", type=float)
    ap.add_argument("--planche", action="store_true")
    ap.add_argument("--pas", type=float, default=1.0)
    ap.add_argument("--style", help="a1, b1, a2 ou a3 (sinon celui du fichier)")
    a = ap.parse_args()
    f = Film(a.scene, a.style)
    review = f.dir / "review"
    review.mkdir(exist_ok=True)
    if a.image is not None:
        out = review / f"image-{f.style.name}-{a.image:.2f}.png"
        f.still(a.image, out)
        print(out)
    elif a.planche:
        out = review / f"planche-{f.style.name}.jpg"
        f.sheet(out, a.pas)
        print(out, f"(durée {f.duration}s)")
    else:
        print(f.render())


if __name__ == "__main__":
    main()
