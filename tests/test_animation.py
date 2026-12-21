"""The Phase 2 animation features: actions, emotes, particles, easings, transitions and lip sync."""

import pytest

from mimo import easing, effects, encode, film, languages, schema, themes
from mimo.scene import Scene
from mimo.timing import Clock

WORDS = [{"word": w, "start": i * 0.5, "end": i * 0.5 + 0.4} for i, w in enumerate("one two three four five".split())]
ACTOR_MOVES = ["nod", "headshake", "dance", "celebrate", "fall", "bow", "wave", "talk"]
OBJECT_MOVES = ["pulse", "spin", "wiggle", "float", "bounce"]


def make_scene(actions, theme="pop", speech=None, objects=None):
    spec = {
        "start": 0,
        "actors": {"mimo": {"x": 400}},
        "objects": objects or {"coin": {"type": "coin", "x": 700, "y": 900}},
        "actions": actions,
    }
    return Scene(spec, Clock(WORDS, 3.0), 0, 0.0, themes.get(theme), languages.get("en"), speaker="mimo", speech=speech)


def draw(scene, t):
    img = encode.new_canvas(scene.theme.bg_color)
    background = scene.theme.background()
    if background is not None:
        img.paste(background)
    scene.draw(img, t)
    return img


@pytest.mark.parametrize("move", ACTOR_MOVES)
def test_actor_moves_draw(move):
    scene = make_scene([{"at": "one", "who": "mimo", "do": move}])
    for t in (0.2, 0.5, 0.9, 1.6):
        draw(scene, t)


@pytest.mark.parametrize("move", OBJECT_MOVES)
def test_object_moves_change_the_object(move):
    scene = make_scene([{"at": "one", "who": "coin", "do": move}])
    still, moving = scene.object_state("coin", 0.0), scene.object_state("coin", 0.22)
    keys = ("x", "y", "dx", "dy", "angle", "scale")
    assert any(abs(still[k] - moving[k]) > 1e-6 for k in keys)


@pytest.mark.parametrize("emote", list(effects.EMOTES))
def test_every_emote_draws(emote):
    scene = make_scene([{"at": "one", "who": "mimo", "do": "emote", "emote": emote}])
    draw(scene, 0.8)


@pytest.mark.parametrize("kind", list(effects.PARTICLES))
def test_every_particle_effect_draws(kind):
    scene = make_scene([{"at": "one", "who": "fx", "do": kind, "x": 540, "y": 700}])
    assert scene.particles
    draw(scene, 0.6)


def test_fall_tilts_and_get_up_straightens():
    scene = make_scene([
        {"at": "one", "who": "mimo", "do": "fall"},
        {"at": "three", "who": "mimo", "do": "get_up"},
    ])  # fmt: skip
    assert abs(scene.actor_state("mimo", 0.9)["tilt"]) > 1.0
    assert scene.actor_state("mimo", 2.0)["tilt"] == pytest.approx(0.0)


def test_lip_sync_opens_the_speakers_mouth():
    loud = make_scene([], speech=lambda t: 0.8)
    quiet = make_scene([], speech=lambda t: 0.0)
    assert loud.actor_state("mimo", 1.0)["pose"]["open"] >= 0.8
    assert quiet.actor_state("mimo", 1.0)["pose"]["open"] < 0.1


def test_camera_follow_and_punch():
    scene = make_scene([
        {"at": "one", "who": "mimo", "do": "walk", "to": 900},
        {"at": "one", "who": "camera", "do": "follow", "target": "mimo", "zoom": 1.4},
        {"at": "four", "who": "camera", "do": "punch"},
    ])  # fmt: skip
    x0, _, _ = scene.camera(0.0)
    x1, _, zoom = scene.camera(1.4)
    assert x1 > x0 and zoom > 1.2
    assert scene.camera(1.6)[2] > scene.camera(1.4)[2] * 0.99


@pytest.mark.parametrize("name", list(easing.EASINGS))
def test_easings_start_at_0_and_end_at_1(name):
    f = easing.by_name(name)
    assert f(0.0) == pytest.approx(0.0, abs=1e-6)
    assert f(1.0) == pytest.approx(1.0, abs=1e-6)


@pytest.mark.parametrize("kind", film.TRANSITIONS)
def test_transitions_blend_two_frames(kind):
    a, b = encode.new_canvas((0, 0, 0)), encode.new_canvas((255, 255, 255))
    assert film._blend(kind, a, b, 0.5).size == a.size
    assert film._blend(kind, a, b, 1.0).getpixel((540, 960))[0] > 200


def test_validator_knows_the_new_features():
    good = {
        "text": "one two three",
        "speaker": "mimo",
        "transition": "fade",
        "scenes": [{
            "start": 0, "transition": {"type": "circle", "duration": 0.3},
            "actors": {"mimo": {"x": 300}},
            "actions": [
                {"at": "one", "who": "mimo", "do": "emote", "emote": "idea", "ease": "back"},
                {"at": "two", "who": "fx", "do": "confetti", "actor": "mimo"},
                {"at": "two", "who": "camera", "do": "follow", "target": "mimo"},
            ],
        }],
    }  # fmt: skip
    assert not [i for i in schema.validate(good) if i.level == "error"]
    bad = dict(good, transition="spiral")
    bad["scenes"] = [dict(good["scenes"][0], actions=[{"at": "one", "who": "mimo", "do": "emote", "emote": "lol"}])]
    messages = " ".join(i.message for i in schema.validate(bad))
    assert "spiral" in messages and "lol" in messages
