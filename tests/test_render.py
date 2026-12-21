"""Draw frames of every theme and decor without network or voice (smoke test)."""

import pytest

from mimo import encode, languages, poses, props, themes
from mimo.scene import Scene
from mimo.timing import Clock

WORDS = [{"word": w, "start": i * 0.4, "end": i * 0.4 + 0.3} for i, w in enumerate("one two three four".split())]


def scene_spec(decor=None):
    return {
        "start": 0,
        "decor": decor,
        "actors": {"a": {"x": 300, "pose": "happy"}, "b": {"x": 800, "facing": -1}},
        "objects": {kind: {"type": kind, "x": 540, "y": 700} for kind in sorted(props.BUILDERS)},
        "actions": [
            {"at": "one", "who": "a", "do": "walk", "to": 500},
            {"at": "two", "who": "b", "do": "jump"},
            {"at": "two", "who": "coin", "do": "drop"},
            {"at": "three", "who": "camera", "do": "zoom", "zoom": 1.2},
            {"at": "three", "who": "chart", "do": "appear"},
        ],
    }


@pytest.mark.parametrize("theme", list(themes.THEMES))
def test_every_theme_draws(theme):
    t = themes.get(theme)
    scene = Scene(scene_spec(), Clock(WORDS, 2.0), 0, 0.0, t, languages.get("en"))
    img = encode.new_canvas(t.bg_color)
    scene.draw(img, 1.0)
    assert img.getbbox() is not None


@pytest.mark.parametrize("decor", list(themes.BACKDROPS))
def test_every_pop_decor_draws(decor):
    scene = Scene(scene_spec(decor), Clock(WORDS, 2.0), 0, 0.0, themes.get("pop"), languages.get("en"))
    img = encode.new_canvas(scene.theme.bg_color)
    img.paste(scene.theme.background())
    scene.draw(img, 1.5)


def test_every_pose_exists_in_english_and_french():
    for name in poses.NAMES:
        assert poses.get(name)
    assert poses.get("content") == poses.get("happy")
