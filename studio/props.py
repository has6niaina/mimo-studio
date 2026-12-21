"""Drawable objects, in local coordinates around their anchor.

Each builder returns {"strokes": [{"pts","w","c"}], "fills": [(pts, c)], "texts": [(txt, x, y, size, c)],
"path": optional polyline}. Colours are palette keys: ink, dim, accent, red, green, bg.
Anchor: bottom-centre for standing things (boite, porte, drapeau, montagne, arbre, maison, sol),
bottom-left for escalier and graphique (origin of the axes), centre for everything else.
"""
import math

from .pen import circle, font

ANIMATED = {"horloge", "drapeau"}


def S(pts, w=1.0, c="ink", closed=False):
    pts = list(pts)
    if closed:
        pts = pts + [pts[0]]
    return {"pts": pts, "w": w, "c": c}


def _rect(x, y, w, h):
    return [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]


def boite(w=160, h=115, texte=None, taille=30, **_):
    r = _rect(-w / 2, -h, w, h)
    out = {"strokes": [S(r, closed=True), S([(-w / 2 + 10, -h + 26), (w / 2 - 10, -h + 26)], 0.6, "dim")],
           "fills": [(r, "bg")], "texts": []}
    if texte:
        out["texts"].append((texte, 0, -h / 2 + 12, taille, "dim"))
    return out


def texte(texte="", taille=70, couleur="ink", **_):
    return {"strokes": [], "fills": [], "texts": [(texte, 0, 0, taille, couleur)]}


def bulle(texte="", taille=44, couleur="ink", **_):
    f = font(taille, 2)
    l, t, r, b = f.getbbox(texte)
    w, h = r - l + 50, b - t + 40
    x0, y0 = -w / 2, -h - 40
    box = [(x0 + 14, y0), (x0 + w - 14, y0), (x0 + w, y0 + 14), (x0 + w, y0 + h - 14), (x0 + w - 14, y0 + h),
           (14, y0 + h), (0, 0), (-8, y0 + h), (x0 + 14, y0 + h), (x0, y0 + h - 14), (x0, y0 + 14)]
    return {"strokes": [S(box, closed=True)], "fills": [(box, "bg")],
            "texts": [(texte, 0, y0 + h / 2, taille, couleur)]}


def fleche(longueur=220, courbe=0, couleur="ink", **_):
    L = longueur / 2
    pts = []
    for i in range(25):
        u = i / 24
        x = -L + 2 * L * u
        y = -courbe * 4 * u * (1 - u)
        pts.append((x, y))
    (ax, ay), (bx, by) = pts[-2], pts[-1]
    ang = math.atan2(by - ay, bx - ax)
    head = [(bx - 34 * math.cos(ang - 0.5), by - 34 * math.sin(ang - 0.5)), (bx, by),
            (bx - 34 * math.cos(ang + 0.5), by - 34 * math.sin(ang + 0.5))]
    return {"strokes": [S(pts, 1.1, couleur), S(head, 1.1, couleur)], "fills": [], "texts": []}


def cercle(r=80, couleur="ink", **_):
    return {"strokes": [S(circle(0, 0, r, n=40), 1.0, couleur)], "fills": [], "texts": []}


def piece(r=46, symbole="€", **_):
    c = circle(0, 0, r, n=36)
    return {"strokes": [S(c, 1.0, "accent"), S(circle(0, 0, r * 0.76, n=30), 0.6, "accent")],
            "fills": [(c, "bg")], "texts": [(symbole, 0, 0, int(r * 1.0), "accent")]}


def coeur(taille=90, couleur="red", **_):
    k = taille / 34
    pts = [(16 * math.sin(a) ** 3 * k, -(13 * math.cos(a) - 5 * math.cos(2 * a) - 2 * math.cos(3 * a) - math.cos(4 * a)) * k)
           for a in [i * 2 * math.pi / 48 for i in range(49)]]
    return {"strokes": [S(pts, 1.1, couleur)], "fills": [], "texts": []}


def ampoule(taille=1.0, allumee=True, **_):
    k = taille
    glass = circle(0, -30 * k, 55 * k, start=125, sweep=290, n=36)
    st = [S(glass), S([glass[-1], (22 * k, 40 * k)]), S([glass[0], (-22 * k, 40 * k)]),
          S([(-24 * k, 40 * k), (24 * k, 40 * k)]), S([(-20 * k, 54 * k), (20 * k, 54 * k)]),
          S([(-6 * k, 40 * k), (-10 * k, -20 * k), (0, -34 * k), (10 * k, -20 * k), (6 * k, 40 * k)], 0.6, "dim")]
    if allumee:
        for a in (-150, -115, -90, -65, -30):
            r = math.radians(a)
            st.append(S([(math.cos(r) * 75 * k, -30 * k + math.sin(r) * 75 * k),
                         (math.cos(r) * 100 * k, -30 * k + math.sin(r) * 100 * k)], 0.9, "accent"))
    return {"strokes": st, "fills": [], "texts": []}


def nuage(w=260, couleur="ink", **_):
    rx, ry = w / 2, w / 3.2
    pts = []
    for i in range(61):
        a = i * 2 * math.pi / 60
        bump = 1 + 0.13 * abs(math.sin(2.5 * a))
        pts.append((math.cos(a) * rx * bump, math.sin(a) * ry * bump))
    return {"strokes": [S(pts, 1.0, couleur)], "fills": [(pts, "bg")], "texts": []}


def horloge(r=80, vitesse=1.0, t=0.0, **_):
    st = [S(circle(0, 0, r, n=44))]
    for i in range(12):
        a = i * math.pi / 6
        st.append(S([(math.cos(a) * r * 0.8, math.sin(a) * r * 0.8), (math.cos(a) * r * 0.9, math.sin(a) * r * 0.9)], 0.5, "dim"))
    am = -math.pi / 2 + t * vitesse * 2.0
    ah = -math.pi / 2 + 1.0 + t * vitesse * 0.17
    st.append(S([(0, 0), (math.cos(am) * r * 0.72, math.sin(am) * r * 0.72)], 0.8, "accent"))
    st.append(S([(0, 0), (math.cos(ah) * r * 0.48, math.sin(ah) * r * 0.48)], 1.0))
    return {"strokes": st, "fills": [(circle(0, 0, r, n=44), "bg")], "texts": []}


def telephone(w=110, h=200, **_):
    o = _rect(-w / 2, -h / 2, w, h)
    return {"strokes": [S(o, closed=True), S(_rect(-w / 2 + 12, -h / 2 + 22, w - 24, h - 56), 0.6, "dim", True),
                        S(circle(0, h / 2 - 17, 7, n=12), 0.6)], "fills": [(o, "bg")], "texts": []}


def porte(w=150, h=260, **_):
    o = _rect(-w / 2, -h, w, h)
    return {"strokes": [S(o, closed=True), S(circle(w / 2 - 26, -h / 2, 8, n=12), 0.8)], "fills": [(o, "bg")], "texts": []}


def drapeau(h=220, w=110, couleur="red", t=0.0, **_):
    cloth = [(0, -h)]
    for i in range(1, 9):
        u = i / 8
        cloth.append((w * u, -h + 8 * math.sin(u * 5 - t * 6)))
    for i in range(8, -1, -1):
        u = i / 8
        cloth.append((w * u, -h + 66 + 8 * math.sin(u * 5 - t * 6 + 0.4)))
    return {"strokes": [S([(0, 0), (0, -h)]), S(cloth, 1.0, couleur)], "fills": [], "texts": []}


def montagne(w=600, h=420, **_):
    pts = [(-w / 2, 0), (-w * 0.12, -h), (w * 0.08, -h * 0.62), (w * 0.24, -h * 0.82), (w / 2, 0)]
    snow = [(-w * 0.21, -h * 0.79), (-w * 0.16, -h * 0.72), (-w * 0.12, -h * 0.80), (-w * 0.08, -h * 0.71), (-w * 0.03, -h * 0.79)]
    return {"strokes": [S(pts), S(snow, 0.7, "dim")], "fills": [(pts, "bg")], "texts": [], "path": pts[:3]}


def escalier(marches=3, largeur=150, hauteur=90, **_):
    pts = [(0, 0)]
    for i in range(marches):
        pts += [(i * largeur, -(i + 1) * hauteur), ((i + 1) * largeur, -(i + 1) * hauteur)]
    pts += [(marches * largeur, 0)]
    return {"strokes": [S(pts, closed=True)], "fills": [(pts, "bg")], "texts": []}


def graphique(w=620, h=520, forme="exp", k=37.8, couleur="accent", **_):
    axes = [S([(0, 0), (0, -h - 30)], 0.8, "dim"), S([(-12, -h - 8), (0, -h - 30), (12, -h - 8)], 0.8, "dim"),
            S([(0, 0), (w + 30, 0)], 0.8, "dim"), S([(w + 8, -12), (w + 30, 0), (w + 8, 12)], 0.8, "dim")]
    curve = []
    for i in range(61):
        u = i / 60
        if forme == "exp":
            f = (k ** u - 1) / (k - 1)
        elif forme == "decroit":
            f = (k ** u - k) / (1 - k)
        else:
            f = u
        curve.append((u * w, -h * (0.04 + 0.92 * f)))
    return {"strokes": axes + [S(curve, 1.4, couleur)], "fills": [], "texts": [], "path": curve}


def coche(taille=80, couleur="green", **_):
    k = taille / 80
    return {"strokes": [S([(-36 * k, 0), (-10 * k, 28 * k), (40 * k, -34 * k)], 1.6, couleur)], "fills": [], "texts": []}


def croix(taille=80, couleur="red", **_):
    k = taille / 2
    return {"strokes": [S([(-k, -k), (k, k)], 1.6, couleur), S([(k, -k), (-k, k)], 1.6, couleur)], "fills": [], "texts": []}


def etoile(r=60, couleur="accent", **_):
    pts = [((r if i % 2 == 0 else r * 0.45) * math.cos(-math.pi / 2 + i * math.pi / 5),
            (r if i % 2 == 0 else r * 0.45) * math.sin(-math.pi / 2 + i * math.pi / 5)) for i in range(10)]
    return {"strokes": [S(pts, 1.0, couleur, True)], "fills": [], "texts": []}


def soleil(r=60, **_):
    st = [S(circle(0, 0, r, n=36), 1.0, "accent")]
    for i in range(10):
        a = i * math.pi / 5
        st.append(S([(math.cos(a) * r * 1.3, math.sin(a) * r * 1.3), (math.cos(a) * r * 1.65, math.sin(a) * r * 1.65)], 0.9, "accent"))
    return {"strokes": st, "fills": [], "texts": []}


def arbre(h=300, **_):
    crown = nuage(w=h * 0.75)["strokes"][0]["pts"]
    crown = [(x, y - h * 0.72) for x, y in crown]
    return {"strokes": [S([(-14, 0), (-10, -h * 0.5)]), S([(14, 0), (10, -h * 0.5)]), S(crown)],
            "fills": [(crown, "bg")], "texts": []}


def maison(w=260, **_):
    h = w * 0.75
    body = _rect(-w / 2, -h, w, h)
    roof = [(-w / 2 - 20, -h), (0, -h - w * 0.45), (w / 2 + 20, -h)]
    door = [(-w * 0.1, 0), (-w * 0.1, -h * 0.5), (w * 0.12, -h * 0.5), (w * 0.12, 0)]
    win = _rect(w * 0.22, -h * 0.72, w * 0.16, w * 0.16)
    return {"strokes": [S(body, closed=True), S(roof, closed=True), S(door, 0.8), S(win, 0.7, closed=True)],
            "fills": [(body, "bg"), (roof, "bg")], "texts": []}


def billet(w=190, **_):
    h = w * 0.5
    o = _rect(-w / 2, -h / 2, w, h)
    return {"strokes": [S(o, 1.0, "green", True), S(circle(0, 0, h * 0.32, n=24), 0.7, "green")],
            "fills": [(o, "bg")], "texts": [("€", 0, 0, int(h * 0.42), "green")]}


def batterie(niveau=0.3, w=170, **_):
    h = w * 0.5
    o = _rect(-w / 2, -h / 2, w, h)
    st = [S(o, closed=True), S(_rect(w / 2, -h / 6, 14, h / 3), 0.8, closed=True)]
    bars = max(0, min(5, round(niveau * 5)))
    c = "red" if niveau < 0.35 else ("accent" if niveau < 0.7 else "green")
    fills = [(o, "bg")]
    for i in range(bars):
        fills.append((_rect(-w / 2 + 12 + i * (w - 24) / 5, -h / 2 + 12, (w - 24) / 5 - 8, h - 24), c))
    return {"strokes": st, "fills": fills, "texts": []}


def cible(r=90, **_):
    return {"strokes": [S(circle(0, 0, r, n=40)), S(circle(0, 0, r * 0.62, n=32), 1.0, "red"),
                        S(circle(0, 0, r * 0.25, n=20), 1.2, "red")], "fills": [], "texts": []}


def sol(w=1000, **_):
    return {"strokes": [S([(-w / 2, 0), (w / 2, 0)], 0.7, "dim")], "fills": [], "texts": []}


def trait(points=(), couleur="ink", ferme=False, epaisseur=1.0, **_):
    return {"strokes": [S([tuple(p) for p in points], epaisseur, couleur, ferme)], "fills": [], "texts": [],
            "path": [tuple(p) for p in points]}


BUILDERS = {k: v for k, v in globals().items() if callable(v) and k not in ("S", "circle", "font") and not k.startswith("_")}
