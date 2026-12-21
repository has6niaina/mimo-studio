"""Draw the image parts of the two sample image characters, ``whiskers`` (a cat) and ``robo`` (a robot).

They show how to build a character from your own pictures: head images for each expression, and
body parts stretched along the skeleton. Run it from the repository root to redraw them:

    python tools/make_sample_characters.py

Conventions the images follow (see docs/characters.md):

* heads face right, centred in the picture;
* limbs are drawn upright: the top edge sits on the first joint (shoulder, elbow, hip, knee), the
  bottom edge on the second one (elbow, hand, knee, foot);
* hands point down, feet point right.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
K = 4  # drawn 4 times larger, then scaled down for smooth edges
INK = (34, 30, 36, 255)
EXPRESSIONS = ("plain", "blink", "talk", "happy", "sad", "surprised")


def canvas(w: int, h: int):
    img = Image.new("RGBA", (w * K, h * K), (0, 0, 0, 0))
    return img, ImageDraw.Draw(img)


def save(img, folder: Path, name: str):
    folder.mkdir(parents=True, exist_ok=True)
    img.resize((img.width // K, img.height // K), Image.LANCZOS).save(folder / f"{name}.png")


def box(x0, y0, x1, y1):
    return [v * K for v in (x0, y0, x1, y1)]


def pts(*points):
    return [(x * K, y * K) for x, y in points]


# ----------------------------------------------------------------------------- whiskers, the cat


CAT = (240, 160, 70, 255)
CAT_DARK = (206, 120, 44, 255)
MUZZLE = (255, 244, 230, 255)
PINK = (244, 150, 160, 255)


def cat_head(expression: str):
    img, d = canvas(300, 300)
    line = 7 * K
    # Ears, then the head over them.
    for ear in (((70, 112), (88, 24), (150, 78)), ((160, 74), (226, 22), (236, 112))):
        d.polygon(pts(*ear), fill=CAT, outline=INK, width=line)
    for ear in (((90, 96), (96, 50), (134, 80)), ((172, 76), (214, 46), (218, 96))):
        d.polygon(pts(*ear), fill=PINK)
    d.ellipse(box(40, 60, 260, 270), fill=CAT, outline=INK, width=line)
    for x in (110, 140):  # stripes on the forehead
        d.line(pts((x, 70), (x + 6, 100)), fill=CAT_DARK, width=6 * K)
    d.ellipse(box(150, 170, 258, 250), fill=MUZZLE)
    d.ellipse(box(60, 180, 110, 205), fill=(250, 170, 150, 170))  # cheek
    eyes = ((150, 140), (212, 140))
    for x, y in eyes:
        if expression == "blink":
            d.line(pts((x - 16, y), (x + 16, y)), fill=INK, width=6 * K)
        elif expression == "happy":
            d.line(pts((x - 16, y + 6), (x, y - 10), (x + 16, y + 6)), fill=INK, width=6 * K, joint="curve")
        elif expression == "surprised":
            d.ellipse(box(x - 20, y - 24, x + 20, y + 24), fill=(255, 255, 255, 255), outline=INK, width=5 * K)
            d.ellipse(box(x - 9, y - 11, x + 9, y + 11), fill=INK)
        else:
            d.ellipse(box(x - 13, y - 18, x + 13, y + 18), fill=INK)
            d.ellipse(box(x - 2, y - 13, x + 7, y - 4), fill=(255, 255, 255, 255))
        if expression == "sad":
            d.line(pts((x - 18, y - 34), (x + 14, y - 26) if x < 180 else (x - 14, y - 26)), fill=INK, width=5 * K)
    d.polygon(pts((196, 178), (218, 178), (207, 192)), fill=PINK, outline=INK, width=3 * K)  # nose
    mouth_y = 200
    if expression in ("talk", "surprised"):
        h = 30 if expression == "talk" else 24
        d.ellipse(box(192, mouth_y, 222, mouth_y + h), fill=(110, 40, 50, 255), outline=INK, width=4 * K)
        d.ellipse(box(198, mouth_y + h - 12, 216, mouth_y + h - 2), fill=PINK)
    elif expression == "sad":
        d.arc(box(186, mouth_y + 8, 228, mouth_y + 34), 200, 340, fill=INK, width=5 * K)
    elif expression == "happy":
        d.chord(box(184, mouth_y - 6, 230, mouth_y + 30), 0, 180, fill=(110, 40, 50, 255), outline=INK, width=4 * K)
    else:
        d.arc(box(186, mouth_y - 10, 208, mouth_y + 10), 20, 160, fill=INK, width=5 * K)
        d.arc(box(206, mouth_y - 10, 228, mouth_y + 10), 20, 160, fill=INK, width=5 * K)
    for dy in (-8, 8):  # whiskers
        d.line(pts((236, 196 + dy), (292, 186 + dy * 2.4)), fill=INK, width=3 * K)
    return img


def make_whiskers():
    folder = ROOT / "characters" / "whiskers"
    for expression in EXPRESSIONS:
        name = "head" if expression == "plain" else f"head_{expression}"
        save(cat_head(expression), folder, name)


# ----------------------------------------------------------------------------- robo, the robot


METAL = (176, 196, 214, 255)
METAL_DARK = (120, 142, 168, 255)
SCREEN = (34, 48, 70, 255)
GLOW = (110, 230, 255, 255)
ORANGE = (250, 150, 50, 255)


def robot_head(expression: str):
    img, d = canvas(300, 300)
    line = 7 * K
    d.line(pts((150, 70), (150, 30)), fill=INK, width=6 * K)  # antenna
    d.ellipse(box(136, 14, 164, 42), fill=ORANGE, outline=INK, width=5 * K)
    d.rounded_rectangle(box(40, 66, 262, 262), radius=46 * K, fill=METAL, outline=INK, width=line)
    d.rounded_rectangle(box(22, 140, 46, 196), radius=8 * K, fill=METAL_DARK, outline=INK, width=5 * K)  # ear bolt
    d.rounded_rectangle(box(92, 100, 252, 226), radius=30 * K, fill=SCREEN, outline=INK, width=5 * K)
    eyes = ((150, 148), (210, 148))
    for x, y in eyes:
        if expression == "blink":
            d.line(pts((x - 16, y), (x + 16, y)), fill=GLOW, width=7 * K)
        elif expression == "happy":
            d.line(pts((x - 16, y + 8), (x, y - 8), (x + 16, y + 8)), fill=GLOW, width=7 * K, joint="curve")
        elif expression == "surprised":
            d.ellipse(box(x - 18, y - 18, x + 18, y + 18), outline=GLOW, width=7 * K)
        elif expression == "sad":
            d.rounded_rectangle(box(x - 14, y - 6, x + 14, y + 12), radius=6 * K, fill=GLOW)
        else:
            d.rounded_rectangle(box(x - 12, y - 16, x + 12, y + 16), radius=10 * K, fill=GLOW)
    y = 196
    if expression in ("talk", "surprised"):
        d.rounded_rectangle(box(160, y - 8, 202, y + 16), radius=8 * K, outline=GLOW, width=6 * K)
    elif expression == "sad":
        d.arc(box(156, y - 2, 206, y + 26), 200, 340, fill=GLOW, width=6 * K)
    elif expression == "happy":
        d.arc(box(152, y - 30, 210, y + 12), 20, 160, fill=GLOW, width=7 * K)
    else:
        d.line(pts((162, y), (200, y)), fill=GLOW, width=6 * K)
    return img


def capsule(w: int, h: int, fill, bolts: bool = True):
    """An upright limb part: its top edge goes on the first joint, its bottom edge on the second."""
    img, d = canvas(w, h)
    d.rounded_rectangle(box(4, 4, w - 4, h - 4), radius=(w // 2 - 4) * K, fill=fill, outline=INK, width=6 * K)
    if bolts:
        for y in (w // 2, h - w // 2):
            d.ellipse(box(w / 2 - 7, y - 7, w / 2 + 7, y + 7), fill=METAL_DARK, outline=INK, width=3 * K)
    return img


def robot_torso():
    img, d = canvas(220, 300)
    d.rounded_rectangle(box(8, 8, 212, 292), radius=40 * K, fill=METAL, outline=INK, width=7 * K)
    d.rounded_rectangle(box(52, 70, 168, 170), radius=16 * K, fill=SCREEN, outline=INK, width=5 * K)
    for i, color in enumerate((GLOW, ORANGE, (120, 220, 120, 255))):
        d.ellipse(box(72 + i * 30, 108, 92 + i * 30, 128), fill=color)
    d.line(pts((40, 220), (180, 220)), fill=METAL_DARK, width=6 * K)
    d.line(pts((40, 246), (180, 246)), fill=METAL_DARK, width=6 * K)
    return img


def robot_hand():
    img, d = canvas(90, 110)
    d.ellipse(box(18, 4, 72, 58), fill=METAL_DARK, outline=INK, width=5 * K)
    for side in (-1, 1):  # a pincer, pointing down
        x = 45 + side * 18
        d.line(pts((x, 50), (x + side * 10, 84), (x - side * 4, 104)), fill=INK, width=12 * K, joint="curve")
        d.line(pts((x, 50), (x + side * 10, 84), (x - side * 4, 104)), fill=METAL, width=5 * K, joint="curve")
    return img


def robot_foot():
    img, d = canvas(160, 80)
    d.rounded_rectangle(box(6, 10, 154, 72), radius=26 * K, fill=METAL_DARK, outline=INK, width=6 * K)
    d.line(pts((20, 58), (140, 58)), fill=INK, width=4 * K)
    return img


def make_robo():
    folder = ROOT / "characters" / "robo"
    for expression in EXPRESSIONS:
        name = "head" if expression == "plain" else f"head_{expression}"
        save(robot_head(expression), folder, name)
    save(robot_torso(), folder, "torso")
    save(capsule(56, 150, METAL), folder, "upper_arm")
    save(capsule(50, 140, METAL), folder, "forearm")
    save(capsule(64, 160, METAL), folder, "thigh")
    save(capsule(58, 150, METAL), folder, "shin")
    save(robot_hand(), folder, "hand")
    save(robot_foot(), folder, "foot")


if __name__ == "__main__":
    make_whiskers()
    make_robo()
    print("Drawn: characters/whiskers, characters/robo")
