"""The stroll theme: places that scroll, light that changes, close shots, and what the AI may write for it."""

import json
import subprocess
import sys

import pytest

from mimo import casting, characters, director, encode, languages, repair, schema, stroll, themes
from mimo.scene import Scene
from mimo.timing import Clock

WORDS = [{"word": w, "start": i * 1.0, "end": i * 1.0 + 0.3} for i, w in enumerate("one two three four five".split())]


def scene(theme="stroll", index=0, after=0.0, **spec):
    spec = {"start": 0, "decor": "street", "actors": {"a": {"character": "zak", "x": 480}}, "actions": [], **spec}
    return Scene(spec, Clock(WORDS, 5.0), index, after, themes.get(theme), languages.get("en"))


def draw(s, t):
    img = encode.new_canvas(s.theme.bg_color)
    s.draw(img, t)
    return encode.shrink(img)


@pytest.mark.parametrize("light", list(stroll.LIGHTS))
@pytest.mark.parametrize("decor", list(stroll.SETS))
def test_every_place_draws_in_every_light(decor, light):
    s = scene(decor=decor, light=light, travel="walk")
    assert s.theme.decor_name == decor
    assert draw(s, 1.0).tobytes() != draw(s, 1.5).tobytes()


@pytest.mark.parametrize("theme", list(themes.THEMES))
def test_every_theme_takes_every_decor(theme):
    for decor in themes.decor_names():
        assert scene(theme, decor=decor).theme.name == theme
    assert not schema.validate(
        {"text": "one", "theme": theme, "scenes": [{"start": 0, "decor": "station", "travel": "walk"}]}
    )


def test_the_strips_repeat_without_a_seam():
    strip = stroll._strip(stroll._hills, "cool")
    left, right = strip.crop((0, 0, 1, strip.height)), strip.crop((strip.width - 1, 0, strip.width, strip.height))
    top = [next(y for y in range(edge.height) if edge.getpixel((0, y))[3] > 128) for edge in (left, right)]
    assert abs(top[0] - top[1]) <= 3


def test_the_place_moves_only_when_they_walk():
    walk, still = scene(travel="walk"), scene(travel="still")
    assert walk.scroll(2.0) - walk.scroll(1.0) == pytest.approx(stroll.SPEEDS["walk"])
    assert still.scroll(3.0) == 0
    assert scene("pop", travel="walk").scroll(3.0) == 0
    falls = [{"at": "two", "who": "a", "do": "fall"}]
    assert scene(actions=falls).speed == 0 and scene().speed > 0


def test_walking_on_the_spot_keeps_the_place_of_the_actor_and_the_arms_of_the_pose():
    s = scene(travel="walk", actors={"a": {"character": "zak", "x": 480, "pose": "phone", "facing": -1}})
    states = [s.actor_state("a", 1 + i / 10) for i in range(12)]
    assert {st["x"] for st in states} == {480} and {st["facing"] for st in states} == {1}
    assert max(st["pose"]["h1"] for st in states) > 0.3 > -0.3 > min(st["pose"]["h1"] for st in states)
    assert all(abs(st["pose"]["a1"] - 0.72) < 0.06 for st in states)


def test_the_walk_and_the_light_go_on_in_the_next_scene():
    warm = [{"at": "two", "who": "fx", "do": "light", "light": "warm"}]
    first = scene(travel="walk", actions=warm)
    second = scene(index=1, after=2.0, start="four", travel="still")
    second.follow(first)
    assert second.scroll(3.0) == pytest.approx(first.scroll(3.0))
    assert second.scroll(5.0) == pytest.approx(second.scroll(4.5))  # they stopped
    steps = [second.scroll(3.0 + i / 30) for i in range(40)]
    assert all(b >= a - 1e-6 for a, b in zip(steps, steps[1:]))
    assert first.light(0.5) == ("cool", "cool", 1.0) and first.light(1.5)[:2] == ("cool", "warm")
    assert second.light(3.5)[1] == "warm"
    elsewhere = scene(index=1, after=2.0, start="four", decor="forest", light="night")
    elsewhere.follow(first)
    assert elsewhere.scroll(3.0) == 0 and elsewhere.light(4.0)[1] == "night"


def test_objects_on_the_floor_go_away_with_it():
    things = {"box": {"type": "box", "x": 900, "y": 1250}, "sun": {"type": "sun", "x": 800, "y": 500}}
    s = scene(travel="walk", objects=things)
    assert s.object_state("box", 3.0)["dx"] < -600 and s.object_state("sun", 3.0)["dx"] == 0


@pytest.mark.parametrize("name", characters.builtin_names())
@pytest.mark.parametrize("travel,facing", [("walk", 1), ("still", 1), ("still", -1)])
def test_a_close_shot_shows_the_whole_head_and_the_hand(name, travel, facing):
    actor = {"character": name, "x": 300, "size": 205, "pose": "phone", "facing": facing}
    s = scene(shot="close", travel=travel, actors={"a": actor, "b": {"x": 900}})
    cx, cy, zoom = s.camera(1.0)
    joints = s.actor_joints("a", 1.0)
    head = [(v - c) * zoom + m for v, c, m in zip(joints["head"], (cx, cy), (540, 960))]
    hand = [(v - c) * zoom + m for v, c, m in zip(joints["hand1"], (cx, cy), (540, 960))]
    assert 300 < head[0] < 780 and 600 < head[1] < 900
    assert 40 < hand[0] < 1040 and hand[1] < 1500


def test_a_close_shot_hides_the_others():
    both = scene(shot="close", travel="still", actors={"a": {"x": 480}, "b": {"x": 560, "pose": "panic"}})
    alone = scene(shot="close", travel="still", actors={"a": {"x": 480}})
    assert draw(both, 1.0).tobytes() == draw(alone, 1.0).tobytes()


def test_wrong_words_are_explained():
    spec = {"text": "one", "theme": "stroll", "scenes": [{"start": 0, "travel": "wlak", "light": "worm"}]}
    messages = " ".join(str(i) for i in schema.validate(spec))
    assert "Did you mean 'walk'" in messages and "Did you mean 'warm'" in messages


def test_repair_makes_a_stroll_possible():
    scenes = [
        {"start": 0, "decor": "train station", "shot": "close", "light": "blue",
         "actors": {"zak": {"x": -100, "facing": -1}},
         "actions": [{"at": 0, "who": "zak", "do": "walk", "to": 500}, {"at": 0, "who": "fx", "do": "light"}]},
        {"start": "two", "travel": "walk", "actors": {"zak": {}},
         "actions": [{"at": "two", "who": "zak", "do": "hop"}]},
        {"start": "three", "travel": "walk", "actors": {"zak": {}, "lina": {}},
         "actions": [{"at": "three", "who": "zak", "do": "run", "to": 900}]},
    ]  # fmt: skip
    spec = repair.structure({"text": "one two three", "scenes": scenes}, ["zak", "lina"], "stroll")
    first, second, third = spec["scenes"]
    assert not [i for i in schema.validate(spec) if i.level == "error"]
    assert "shot" not in first and "light" not in first and spec["music"]["mood"] == "calm"
    assert first["decor"] == second["decor"] and second["travel"] == "still"
    alone = {"start": 0, "travel": "still", "actors": {"zak": {}}, "actions": []}
    pair = {**alone, "start": "two", "actors": {"zak": {}, "lina": {}}}
    mended = repair.structure({"text": "one two", "scenes": [alone, pair]}, ["zak", "lina"], "stroll")["scenes"]
    assert [s["travel"] for s in mended] == ["walk", "still"]
    both = [{**pair, "start": w} for w in ("one", "two", "three")]
    mended = repair.structure({"text": "one two three", "scenes": both}, ["zak", "lina"], "stroll")["scenes"]
    assert [s["travel"] for s in mended] == ["still", "walk", "still"]
    assert mended[-1]["actions"][0]["light"] == "warm" and not mended[0]["actions"]
    assert third["travel"] == "walk" and [a["do"] for a in third["actions"]] == ["light"]
    assert 200 <= third["actors"]["zak"]["x"] < third["actors"]["lina"]["x"] <= 880


def test_a_scene_starts_on_the_word_that_was_chosen():
    said = "Max runs in the street and Max is late again today".split()
    words = [{"word": w, "start": i * 0.5 + 0.1, "end": i * 0.5 + 0.5} for i, w in enumerate(said)]
    spec = {"scenes": [{"start": 0, "actions": []}, {"start": "Max", "actions": []}, {"start": "today", "actions": []}]}
    repair.anchors(spec, words, 7.0)
    clock, starts = Clock(words, 7.0), []
    for i, s in enumerate(spec["scenes"]):  # as the film does
        starts.append(clock(s["start"], after=starts[-1] + 0.01 if i else 0.0))
    assert starts == pytest.approx([0, 3.1, 5.1])


def test_a_close_shot_shows_the_one_who_speaks():
    words = [{"word": w, "start": i * 1.0, "end": i + 0.5, "who": who} for i, (w, who) in
             enumerate((("one", "a"), ("two", "a"), ("three", "b"), ("four", "b"), ("five", "a")))]  # fmt: skip
    scenes = [
        {"start": 0, "actions": []},
        {"start": "three", "shot": "close", "actions": [], "actors": {"a": {}, "b": {}}},
    ]
    repair.anchors({"scenes": scenes}, words, 5.0)
    assert list(scenes[1]["actors"]) == ["b", "a"]


@pytest.mark.parametrize("voice", ["auto", "male"])
def test_the_example_for_the_ai_is_valid(voice):
    prompt = director.system_prompt({"theme": "stroll", "voice": voice})
    assert '"travel"' in prompt and "painted" not in prompt.split("Directing rules")[0]
    spec = json.loads(prompt.rsplit("(write your own story, never this one):\n", 1)[1])
    assert ("dialogue" in spec) == (voice == "auto") and list(spec).index("scenes") == len(spec) - 1
    mended = repair.structure(spec, None, "stroll")
    assert not [i for i in schema.validate(mended) if i.level == "error"]
    assert mended["scenes"][1]["shot"] == "close" and [s["travel"] for s in mended["scenes"]] == [
        "walk",
        "walk",
        "still",
    ]
    assert casting.lines_of(mended, characters.cast_of(mended, "."), "en-US-GuyNeural") or voice == "male"


@pytest.mark.parametrize("module", ["themes", "cinema", "stroll", "scene", "film", "schema"])
def test_any_module_can_be_loaded_first(module):
    code = f"import mimo.{module}, mimo.themes; assert {{'cinema', 'stroll'}} <= set(mimo.themes.THEMES)"
    assert subprocess.run([sys.executable, "-c", code]).returncode == 0
