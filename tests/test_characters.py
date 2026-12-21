"""Characters: loading character files, drawing every one in every theme, image parts and errors."""

import pytest
from PIL import Image

from mimo import cartoon, characters, doodle, encode, figure, languages, poses, rig, schema, themes
from mimo.scene import Scene
from mimo.timing import Clock

MOVES = ["walk", "jump", "dance", "fall", "celebrate", "emote", "talk"]


def scene_with(character, theme="pop", actions=(), inline=None, project_dir=None):
    spec = {"start": 0, "actors": {"a": {"character": character, "x": 400}}, "actions": list(actions)}
    cast = {character: characters.find(character, inline, project_dir)}
    return Scene(spec, Clock([], 3.0), 0, 0.0, themes.get(theme), languages.get("en"), cast=cast)


def draw(scene, t=0.5):
    img = encode.new_canvas(scene.theme.bg_color)
    scene.draw(img, t)
    return img


@pytest.mark.parametrize("name", characters.builtin_names())
@pytest.mark.parametrize("theme", list(themes.THEMES))
def test_every_builtin_character_draws_in_every_theme(name, theme):
    assert draw(scene_with(name, theme)).getbbox()


@pytest.mark.parametrize("name", ["lina", "clara", "noa", "zak"])
@pytest.mark.parametrize("move", MOVES)
def test_characters_play_every_move(name, move):
    scene = scene_with(name, actions=[{"at": 0.0, "who": "a", "do": move, "to": 700}])
    for t in (0.2, 0.6, 1.2):
        draw(scene, t)


def test_mimo_follows_the_theme():
    mimo = characters.find("house", {"house": {"base": "mimo"}})
    assert mimo.look_for(themes.get("pop"))["hat"] == themes.get("pop").look["hat"]
    assert "hat" not in mimo.look_for(themes.get("cave"))


def test_inline_character_inherits_and_overrides():
    inline = {"boss": {"base": "max", "size": 1.2, "hair": "none", "hat": {"style": "tophat", "color": "#111111"}}}
    boss = characters.find("boss", inline)
    look = boss.look_for(themes.get("pop"))
    assert boss.size == 1.2
    assert look["hat_style"] == "tophat" and look["hat"] == (17, 17, 17)
    assert "hair" not in look
    assert look["top_style"] == "jacket"  # from max


def test_size_of_a_character_sets_the_actor_size():
    assert scene_with("max").actor_state("a", 0.0)["S"] == pytest.approx(150 * characters.find("max").size)


def test_colours_in_any_form():
    assert characters.parse_color("#ff8000") == (255, 128, 0)
    assert characters.parse_color("f80") == (255, 136, 0)
    assert characters.parse_color([10, 20, 30]) == (10, 20, 30)
    with pytest.raises(characters.CharacterError):
        characters.parse_color("orange-ish")


@pytest.mark.parametrize(
    "spec, message",
    [
        ({"hair": {"style": "pony"}}, "ponytail"),
        ({"top": {"style": "tshirt", "color": "pinkish"}}, "colour"),
        ({"body": {"heads": 1.2}}, "head"),
        ({"hats": "cap"}, "hat"),
        ({"images": {"head": "missing.png"}}, "not found"),
        ({"images": {"elbow": "x.png"}}, "upper_arm"),
        ({"size": 9}, "size"),
    ],
)
def test_helpful_errors(spec, message):
    with pytest.raises(characters.CharacterError, match=message):
        characters.find("bad", {"bad": spec})


def test_unknown_character_suggests_a_name():
    with pytest.raises(characters.CharacterError, match="lina"):
        characters.find("lena")


def test_project_characters_with_images(tmp_path):
    folder = tmp_path / "characters" / "blob"
    folder.mkdir(parents=True)
    Image.new("RGBA", (40, 40), (200, 50, 50, 255)).save(folder / "head.png")
    Image.new("RGBA", (40, 40), (50, 50, 200, 255)).save(folder / "head_blink.png")
    (folder / "character.json").write_text(
        '{"base": "lina", "images": {"head": "head.png", "head_blink": "head_blink.png"}}'
    )
    blob = characters.find("blob", project_dir=tmp_path)
    assert set(blob.images) == {"head", "head_blink"}
    draw(scene_with("blob", project_dir=tmp_path))


def test_head_images_follow_the_expression():
    ink = type("Ink", (), {"images": {"head": 1, "head_blink": 2, "head_talk": 3, "head_happy": 4}})()
    pose = rig.pose()
    assert figure._head_image(ink, pose) == "head"
    assert figure._head_image(ink, dict(pose, eyes="blink")) == "head_blink"
    assert figure._head_image(ink, dict(pose, open=0.6)) == "head_talk"
    assert figure._head_image(ink, dict(pose, mouth=0.9)) == "head_happy"
    assert figure._head_image(ink, dict(pose, eyes="wide")) == "head"  # no surprised image: plain head


def test_face_stays_readable_on_any_skin():
    chalk = themes.get("chalk")
    light = characters.find("light", {"light": {"base": "lina", "skin": "#f8dcc4"}}).look_for(chalk)
    ink = figure._Ink(None, light, 150, 6, chalk.fig_color, light["skin"], 0, 1)
    assert ink.face != chalk.fig_color  # white chalk lines would vanish on light skin


def test_validator_checks_characters():
    spec = {"text": "hello there", "scenes": [{"start": 0, "actors": {"a": {"character": "clarra"}}}]}
    messages = " ".join(i.message for i in schema.validate(spec))
    assert "clara" in messages


def test_model_sheet(tmp_path):
    out = characters.sheet(characters.find("kofi"), themes.get("ink"), tmp_path / "sheet.jpg")
    assert Image.open(out).size[0] > 1000


# ----------------------------------------------------------------------------- cartoon style


def test_every_pose_uses_known_hands():
    for name in poses.NAMES:
        pose = poses.get(name)
        assert pose["hand1"] in cartoon.HAND_SHAPES and pose["hand2"] in cartoon.HAND_SHAPES, name


def test_cartoon_characters_face_the_viewer_and_turn_to_walk():
    assert cartoon.frontness(rig.pose()) == 1
    assert cartoon.frontness(rig.walk_pose(1.0)) == 0
    assert cartoon.frontness(poses.get("sit")) == 0


def test_relaxed_arms_hang_clear_of_the_body_but_reach_stays_exact():
    look = characters.find("zak").look_for(themes.get("ink"))
    out = rig.place(rig.pose(), 100, 0, 1000, 1, look)
    close = rig.place(rig.pose(), 100, 0, 1000, 1, dict(look, arm_out=0.0))
    assert out["hand1"][0] > close["hand1"][0] and out["hand2"][0] < close["hand2"][0]
    target = (close["shoulder1"][0] + 15, close["shoulder1"][1] + 70)
    reached = rig.place(rig.reach(rig.pose(), 100, 0, 1000, 1, target, "1", look), 100, 0, 1000, 1, look)
    assert reached["hand1"] == pytest.approx(target, abs=0.5)


def test_cartoon_keys_and_errors():
    look = characters.flatten({"style": "cartoon", "hands": "fingers", "shoes": "line", "top": "barrel"})
    assert look["cartoon"] and look["fingers"] and look["shoes"] is True and look["top_style"] == "barrel"
    colored = characters.flatten({"top": {"style": "barrel", "color": "#ffd34d"}})
    assert colored["barrel"] == (255, 211, 77)
    for bad in ({"style": "manga"}, {"hands": "claws"}, {"hair": {"style": "mesy"}}):
        with pytest.raises(characters.CharacterError):
            characters.flatten(bad)


# ----------------------------------------------------------------------------- default character


def test_default_character(monkeypatch):
    monkeypatch.setattr(characters, "config", lambda: {"character": "zak"})
    scenes = [{"actors": {"a": {"x": 1}, "b": {"character": "lina"}}}, {}]
    filled = characters.with_default({"scenes": scenes})["scenes"]
    assert [actor["character"] for actor in filled[0]["actors"].values()] == ["zak", "lina"]
    assert "character" not in scenes[0]["actors"]["a"]  # the scene file itself is left alone
    chosen = characters.with_default({"character": "mimo", "scenes": scenes})["scenes"]
    assert chosen[0]["actors"]["a"]["character"] == "mimo"
    monkeypatch.setattr(characters, "config", dict)
    assert characters.default_name() == "mimo"


def test_unknown_default_character_is_reported():
    issues = schema.validate({"character": "zack", "text": "hi", "scenes": [{"start": 0}]})
    assert any(i.where == "character" and "'zak'" in i.message for i in issues)


# ----------------------------------------------------------------------------- doodle style


def test_the_whole_cast_is_drawn_in_the_same_style():
    assert not {"robo", "whiskers"} & set(characters.builtin_names())
    for name in characters.builtin_names():
        if not name.startswith("my-"):
            assert characters.find(name).look_for(themes.get("cinema"))["doodle"], name


@pytest.mark.parametrize("pose", ["angry", "victory", "think", "rage", "despair", "shock", "panic", "love"])
def test_emotions_show_a_sign_until_an_emote_replaces_it(pose):
    actor = {"character": "mimo", "x": 540, "pose": pose, "idle": False}
    spec = {"start": 0, "decor": "studio", "actors": {"a": actor}, "actions": []}
    with_sign, plain = (dict(spec, actors={"a": dict(actor, pose=p)}) for p in (pose, {"base": pose, "marks": ""}))
    pictures = []
    for one in (with_sign, plain):
        scene = Scene(one, Clock([], 3.0), 0, 0.0, themes.get("pop"), languages.get("en"),
                      cast={"mimo": characters.find("mimo")})  # fmt: skip
        pictures.append(draw(scene))
    assert pictures[0].tobytes() != pictures[1].tobytes()


def test_colouring_strokes_stay_in_the_shape():
    shape = doodle._outline("scribble", 0.74)
    across, up = zip(*doodle._hatch(shape, 0.06, 5))
    assert max(map(abs, across)) < 0.46 and -0.3 < min(up) and max(up) < 0.8
