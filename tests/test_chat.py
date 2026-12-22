"""The chat studio: understanding the AI, mending its mistakes, and the conversation itself."""

import http.client
import io
import json
import stat
import threading
import time
import urllib.error
import urllib.request

import pytest
from PIL import Image, ImageDraw

from mimo import (
    access,
    backdrops,
    brains,
    casting,
    characters,
    director,
    languages,
    mcp_server,
    music,
    painters,
    repair,
    schema,
    uploads,
    voice,
    web,
)
from mimo.director import Director, parse

SLOPPY = {
    "title": "Night train",
    "language": "en",
    "text": "The last train is late. 🚂 [door creaks] Lina hears a strange noise behind her.",
    "mood": "dark",
    "scenes": [
        {
            "start": 3,
            "backdrop": "an empty station at night",
            "actors": {"zak": {"x": 500, "pose": "scarred"}, "lina": {"x": "560", "facing": "left", "size": 90}},
            "objects": {"sign": {"type": "txt", "text": "LAST TRAIN TONIGHT, REALLY THE LAST", "x": 1000, "size": 200}},
            "actions": [
                {"at": "train", "who": "zak", "do": "waving"},
                {"at": "traain", "who": "zak", "do": "scared"},
                {"at": "nowhere", "who": "camera", "do": "zoom", "zoom": 9},
                {"at": "late", "who": "ghost", "do": "wave"},
                {"at": "late", "who": "lina", "do": "walk"},
            ],
        },
        {"start": "noise", "actors": {"lina": {}}, "actions": [{"at": "behind", "who": "lina", "do": "jump"}]},
    ],
}


def _words(text):
    return [{"word": w, "start": i * 0.4, "end": i * 0.4 + 0.3} for i, w in enumerate(text.split())]


# ----------------------------------------------------------------------------- reading the answers


def test_parse_questions_scenes_and_plain_text():
    assert parse('{"ask": "About what?", "options": ["A cat", 2]}') == {"ask": "About what?", "options": ["A cat", "2"]}
    fenced = "Sure!\n```json\n" + json.dumps({"say": "Done", "scene": SLOPPY}) + "\n```"
    assert parse(fenced)["say"] == "Done" and parse(fenced)["scene"]["title"] == "Night train"
    assert parse(json.dumps(SLOPPY))["scene"]["language"] == "en"
    assert parse("What is it about?") == {"ask": "What is it about?", "options": []}
    assert parse('{"say": "x", "scene": {"text": "a", "scenes": [{"a": {"b": {"c": ') == {"broken": True}


def test_prompt_contains_the_choices_of_the_user():
    text = director.system_prompt({"cast": ["zak", "stranger"], "theme": "ink", "seconds": 45})
    assert (
        "zak (adult male" in text
        and "nana" not in text.split("Rules")[0].split("Length")[1][:300]
        and '"theme": "ink"' in text
        and "about 45 seconds" in text
    )
    assert "stranger" not in text


# ----------------------------------------------------------------------------- mending


def test_structure_makes_a_sloppy_scene_valid(tmp_path):
    spec = repair.structure(SLOPPY, ["zak", "lina"], "cinema")
    assert [i for i in schema.validate(spec, tmp_path) if i.level == "error"] == []
    assert "🚂" not in spec["text"] and "creaks" not in spec["text"]
    first = spec["scenes"][0]
    assert first["actors"]["zak"]["pose"] == "scared" and first["actors"]["lina"]["facing"] == -1
    assert first["actors"]["lina"]["x"] - first["actors"]["zak"]["x"] >= 230
    assert first["objects"]["sign"]["type"] == "text" and first["objects"]["sign"]["size"] < 60
    done = [(a["who"], a["do"]) for a in first["actions"]]
    assert ("zak", "wave") in done and ("zak", "pose") in done
    assert ("lina", "walk") not in done and all(who != "ghost" for who, _ in done)
    assert next(a for a in first["actions"] if a["who"] == "camera")["zoom"] <= 1.9


def test_structure_keeps_to_the_chosen_cast_and_leaves_the_input_alone():
    before = json.dumps(SLOPPY)
    spec = repair.structure(SLOPPY, ["clara", "nana"], "pop")
    used = {a["character"] for s in spec["scenes"] for a in s["actors"].values()}
    assert used == {"clara", "nana"} and spec["theme"] == "pop"
    assert spec["scenes"][0]["actors"]["lina"]["character"] == spec["scenes"][1]["actors"]["lina"]["character"]
    assert all("backdrop" not in s for s in spec["scenes"])
    assert json.dumps(SLOPPY) == before


def test_anchors_land_on_spoken_words():
    spec = repair.structure(SLOPPY, ["zak", "lina"], "cinema")
    words = _words(spec["text"])
    duration = words[-1]["end"] + 0.4
    repair.anchors(spec, words, duration)
    first, second = spec["scenes"]
    assert first["start"] == 0 and second["start"] == "noise"
    assert [a["at"] for a in first["actions"] if a["who"] == "zak"] == ["train", "train"]
    assert all(a["at"] != "nowhere" for a in first["actions"])


# ----------------------------------------------------------------------------- the AIs


@pytest.fixture
def own_settings(tmp_path, monkeypatch):
    monkeypatch.setattr(brains, "SETTINGS", tmp_path / "config" / "settings.json")
    for name in brains.KEY_NAMES.values():
        monkeypatch.delenv(name, raising=False)
    return brains.SETTINGS


def test_keys_are_private_and_can_be_forgotten(own_settings):
    brains.save_settings(gemini_key="secret")
    assert brains.key("gemini") == "secret"
    if hasattr(stat, "S_IRWXG") and own_settings.stat().st_uid:
        assert stat.S_IMODE(own_settings.stat().st_mode) & 0o077 == 0
    brains.save_settings(gemini_key="")
    assert brains.key("gemini") == "" and "secret" not in own_settings.read_text()


def test_another_claude_session_is_never_reused(monkeypatch):
    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "not ours")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "not ours")
    assert not [k for k in brains.clean_env() if k.startswith(("CLAUDE", "ANTHROPIC_"))]


def test_pick_prefers_the_wish_then_the_best(monkeypatch):
    ready = [{"id": "claude", "ready": False}, {"id": "ollama", "ready": True}, {"id": "free", "ready": True}]
    monkeypatch.setattr(brains, "available", lambda: ready)
    assert brains.pick("free") == "free" and brains.pick("claude") == "ollama" and brains.pick() == "ollama"


def test_free_ai_waits_for_its_turn(own_settings, monkeypatch):
    calls, waits = [], []

    def chat(url, model, messages, seed):
        calls.append(model)
        if len(calls) == 1:
            import io

            raise urllib.error.HTTPError(url, 402, "", {}, io.BytesIO(b"FREE_LIMIT. Retry after 30 seconds"))
        return "hello"

    monkeypatch.setattr(brains, "_chat", chat)
    monkeypatch.setattr(brains.time, "sleep", lambda s: None)
    assert brains.ask("free", "", [], waits.append) == "hello" and waits == [32]


# ----------------------------------------------------------------------------- the conversation


@pytest.fixture
def chat(tmp_path, monkeypatch):
    """A director whose AI, voice, painter and renderer are replaced by quick stand-ins."""
    answers, asked = [], []

    def ask(brain, system, messages, wait):
        asked.append(messages)
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer if isinstance(answer, str) else json.dumps(answer)

    class FakeFilm:
        duration = 6.0

        def __init__(self, path, painter="free"):
            self.out = path.parent / json.loads(path.read_text())["output"]

        def render(self, quiet, on_progress):
            on_progress(1, 2)
            self.out.write_bytes(b"video")
            return self.out

        def still(self, t, path):
            path.write_bytes(b"poster")

    monkeypatch.setattr(director, "Film", FakeFilm)
    monkeypatch.setattr(director, "narration", lambda folder, text, voice, rate, lines: (_words(text), 6.4))
    boss = Director(tmp_path, ask=ask, pick=lambda wish: "test", painter=lambda *a: None)
    boss.answers, boss.asked, boss.weak_points = answers, asked, director.weak_points
    monkeypatch.setattr(director, "weak_points", lambda spec, prefs: [])
    return boss


def _finish(boss, chat_id):
    for _ in range(200):
        state = boss.chat(chat_id)
        if not state["busy"]:
            return state["messages"]
        time.sleep(0.02)
    raise AssertionError("still busy")


PREFS = {"cast": ["zak", "lina"], "theme": "cinema", "seconds": 15}


def test_a_question_then_a_video_then_a_new_version(chat, tmp_path):
    chat.answers += [{"ask": "About what?", "options": ["Trains"]}, {"say": "Here it is", "scene": SLOPPY}]
    chat_id = chat.send(None, "make a video", PREFS)
    assert _finish(chat, chat_id)[-1]["options"] == ["Trains"]
    chat.send(chat_id, "Trains", PREFS)
    first = _finish(chat, chat_id)[-1]
    assert first["video"] == "night-train.mp4" and first["missing_pictures"] == 1
    chat.answers.append({"say": "Shorter now", "scene": SLOPPY})
    chat.send(chat_id, "shorter", PREFS)
    second = _finish(chat, chat_id)[-1]
    assert second["video"] == "night-train-v2.mp4" and second["project"] == first["project"]
    assert (tmp_path / "night-train" / "scene-v1.json").exists()
    assert '"scenes"' in chat.asked[-1][-2]["content"]  # the AI sees the scene it has to change
    fresh = Director(tmp_path)
    assert len(fresh.chat(chat_id)["messages"]) == 6 and fresh.list()[0]["video"] == "night-train-v2.mp4"


def test_a_broken_answer_is_asked_again_and_errors_are_shown(chat):
    chat.answers += ['{"say": "x", "scene": {"a": {"b": {"c": ', {"say": "Fixed", "scene": SLOPPY}]
    chat_id = chat.send(None, "trains", PREFS)
    assert _finish(chat, chat_id)[-1]["text"] == "Fixed" and "not valid" in chat.asked[-1][-1]["content"]
    chat.answers.append(brains.BrainError("out of order"))
    other = chat.send(None, "cats", PREFS)
    assert _finish(chat, other)[-1]["error"] == "out of order"


def test_stop_and_forget(chat):
    gate = threading.Event()
    chat.ask = lambda *a: gate.wait(5) and json.dumps({"say": "late", "scene": SLOPPY})
    chat_id = chat.send(None, "trains", PREFS)
    with pytest.raises(ValueError):
        chat.send(chat_id, "again", PREFS)
    chat.stop(chat_id)
    gate.set()
    assert _finish(chat, chat_id)[-1]["stopped"]
    chat.forget(chat_id)
    assert chat.list() == []
    with pytest.raises(ValueError):
        chat.chat("../../etc")


# ----------------------------------------------------------------------------- the page


@pytest.fixture
def page(chat, tmp_path, own_settings):
    httpd = web.make_server(0, mcp_server.Studio(tmp_path), chat)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()
    httpd.server_close()


def _get(url, body=None, headers=None):
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(url, data=data, headers=headers or {})
    try:
        with urllib.request.urlopen(request) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


def test_page_routes(page, chat):
    assert b'id="talk"' in _get(page + "/")[1] and b"Mimo" in _get(page + "/advanced")[1]
    start = json.loads(_get(page + "/api/start")[1])
    assert start["looks"][:2] == ["cinema", "stroll"] and {c["name"] for c in start["cast"]} == set(
        characters.builtin_names()
    )
    assert _get(page + "/portrait/zak.png")[1].startswith(b"\x89PNG") and _get(page + "/portrait/x.png")[0] == 404
    chat.answers.append({"say": "Here", "scene": SLOPPY})
    status, body = _get(page + "/api/send", {"text": "trains", "prefs": {**PREFS, "seconds": 999, "brain": "x"}})
    chat_id = json.loads(body)["id"]
    assert status == 200 and _finish(chat, chat_id)[-1]["video"]
    assert json.loads(_get(page + f"/api/chat?id={chat_id}")[1])["prefs"]["seconds"] == 90
    assert _get(page + "/files/projects/night-train/night-train.mp4")[1] == b"video"
    assert _get(page + "/api/send", {"text": " "})[0] == 400
    assert _get(page + f"/files/projects/.chats/{chat_id}.json")[0] == 404


def test_page_never_shows_keys_and_refuses_other_sites(page):
    assert _get(page + "/api/key", {"name": "gemini", "key": "secret"})[0] == 200
    assert b"secret" not in _get(page + "/api/start")[1]
    assert _get(page + "/api/key", {"name": "openai", "key": "k", "url": "http://evil.example"})[0] == 400
    assert _get(page + "/api/send", {"text": "x"}, {"Origin": "https://evil.example"})[0] == 403
    assert _get(page + "/api/connect", {"name": "rm", "do": "install"})[0] == 400


# ----------------------------------------------------------------------------- pictures and music


def test_backdrops_fall_back_when_offline(tmp_path, monkeypatch):
    def offline(*args, **kwargs):
        raise OSError("offline")

    monkeypatch.setattr(backdrops.urllib.request, "urlopen", offline)
    assert backdrops.paint("a quiet street", tmp_path, tries=1) is None
    assert backdrops.paint("a quiet street", tmp_path, service="none") is None


@pytest.mark.parametrize("mood", sorted(music.MOODS))
def test_music_has_the_right_length(mood, tmp_path):
    import wave

    out = music.write(mood, 3.0, tmp_path / "m.wav") or tmp_path / "m.wav"
    with wave.open(str(out)) as f:
        assert abs(f.getnframes() / f.getframerate() - 3.0) < 0.2


# ----------------------------------------------------------------------------- voices


def _talk(*who):
    spec = {"language": "fr", "dialogue": [{"who": w, "text": "Bonjour."} for w in ("narrator", *who, *who)]}
    spec["scenes"] = [{"actors": {w: {"character": w} for w in who}}]
    cast = {w: characters.find(w) for w in who}
    return casting.lines_of(spec, cast, languages.get("fr").storyteller())


def test_every_character_has_a_voice_of_its_age_and_gender():
    lines = {line["who"]: line["voice"] for line in _talk("nana", "tycoon", "lina", "max", "noa")}
    assert len({v.name for v in lines.values()}) == 6  # nobody shares a voice
    women = set(casting.pool(languages.get("fr"), "female"))
    assert lines["nana"].name in women and lines["lina"].name in women and lines["max"].name not in women
    assert lines["nana"].rate < 0 and "vibrato" in lines["nana"].filter and lines["tycoon"].rate < 0
    assert lines["noa"].name == "fr-FR-EloiseNeural"
    robot = casting.choose({"gender": "male", "age": "adult", "effect": "robot"}, languages.get("fr"), set())
    assert "flanger" in robot.filter
    assert lines["lina"].filter == "" and lines["narrator"].pitch == 0


def test_every_built_in_character_says_who_it_is():
    for name in characters.builtin_names():
        profile = casting.profile_of(characters.find(name))
        assert profile["gender"] in casting.GENDERS and profile["age"] in casting.AGES, name


@pytest.mark.parametrize("code", sorted(languages.LANGUAGES))
def test_voices_exist_for_every_language(code):
    for age in casting.AGES:
        for gender in casting.GENDERS:
            assert casting.choose({"age": age, "gender": gender}, languages.get(code), set()).name.endswith("Neural")


def test_dialogue_lines_are_joined_in_order(tmp_path, monkeypatch):
    async def stream(lines, folder):
        out = []
        for i, _ in enumerate(lines):
            tone = ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=300:d=1", str(folder / f"line-{i}.mp3")]
            voice.subprocess.run(tone, check=True)
            out.append([{"word": "Bonjour", "start": 0.1, "end": 0.7}])
        return out

    monkeypatch.setattr(voice, "_stream_all", stream)
    made = voice.synth_lines(_talk("nana"), tmp_path)
    assert [w["who"] for w in made["words"]] == ["narrator", "nana", "nana"]
    starts = [w["start"] for w in made["words"]]
    assert starts == sorted(starts) and starts[1] - made["words"][0]["end"] > 0.25
    assert abs(voice.duration_of(tmp_path / "voice.wav") - made["duration"]) < 0.02


def test_chosen_characters_are_never_forgotten():
    scenes = [{"start": 0}, {"start": "trains"}]
    spec = repair.structure({**SLOPPY, "scenes": scenes}, ["zak", "nana"], "cinema")
    assert all(set(s["actors"]) == {"zak", "nana"} for s in spec["scenes"])
    assert not [i for i in schema.validate(spec) if i.level == "error"]


def test_dialogue_is_mended():
    talk = [
        {"who": "Zak", "text": "zak: Hello! 🙂"},
        {"who": "ghost", "text": "It was late."},
        {"who": "x", "text": " "},
    ]
    spec = repair.structure({**SLOPPY, "dialogue": talk}, ["zak", "lina"], "cinema")
    assert spec["dialogue"] == [{"who": "zak", "text": "Hello!"}, {"who": "narrator", "text": "It was late."}]
    assert spec["text"] == "Hello! It was late."
    bad = dict(spec, dialogue=[{"who": "zack", "text": "a"}])
    assert any("Did you mean 'zak'" in str(i) for i in schema.validate(bad))


# ----------------------------------------------------------------------------- the user's pictures


def _png(size=(300, 500), back="white"):
    import io

    image = Image.new("RGB", size, back)
    ImageDraw.Draw(image).ellipse((80, 60, 220, 440), fill="red", outline="black", width=8)
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


def test_pictures_are_all_used_and_nobody_plays():
    pictures = ["picture1.jpg", "picture2.jpg", "picture3.jpg"]
    spec = repair.structure(SLOPPY, theme="cinema", pictures=pictures, nobody=True)
    assert [s["backdrop"] for s in spec["scenes"]] == pictures[:2] and all(not s["actors"] for s in spec["scenes"])
    alone = repair.structure(SLOPPY, theme="cinema", nobody=True)
    assert alone["scenes"][0]["backdrop"].startswith("Illustration of")


def test_a_picture_becomes_a_character(tmp_path, monkeypatch):
    find, builtin = characters.find, characters.CHARACTERS_DIR
    monkeypatch.setattr(characters, "CHARACTERS_DIR", tmp_path)
    (tmp_path / "lina").symlink_to(builtin / "lina")
    whole = find(uploads.make_character(_png(), "Tante Zoé", "whole", "female", "old"))
    assert whole.name == "my-tante-zoe" and whole.images["whole"].getpixel((0, 0))[3] == 0
    assert casting.profile_of(whole) == {"gender": "female", "age": "old"}
    assert characters.portrait(whole, 64).size == (64, 64)
    head = find(uploads.make_character(_png(), "Head", "head", "female", "child"))
    assert "head" in head.images and head.base.name == "lina"
    with pytest.raises(ValueError):
        uploads.make_character(b"not a picture", "X")
    with pytest.raises(ValueError):
        uploads.forget_character("zak")
    uploads.forget_character("my-head")
    assert not (tmp_path / "my-head").exists()


def test_pictures_travel_from_the_page_to_the_video(page, chat, tmp_path):
    import base64

    data = "data:image/png;base64," + base64.b64encode(_png()).decode()
    name = json.loads(_get(page + "/api/upload", {"data": data})[1])["picture"]
    assert _get(page + f"/upload/{name}")[1][:2] == b"\xff\xd8"
    assert _get(page + "/api/upload", {"data": "data:,bm90IGFuIGltYWdl"})[0] == 400
    chat.answers.append({"say": "Here", "scene": SLOPPY})
    body = {"text": "my holidays", "prefs": {**PREFS, "nobody": True}, "pictures": [name, "../x.jpg"]}
    chat_id = json.loads(_get(page + "/api/send", body)[1])["id"]
    made = _finish(chat, chat_id)[-1]
    assert (tmp_path / made["project"] / "picture1.jpg").is_file()
    assert len(chat.asked[-1][-1]["pictures"]) == 1


def test_paid_painters_are_never_chosen_alone(own_settings):
    assert painters.pick("auto") == "free" and painters.pick("gemini") == "free"
    brains.save_settings(gemini_key="k", cloudflare_key="t", cloudflare_account="a" * 32)
    assert painters.pick("auto") == "cloudflare" and painters.pick("gemini") == "gemini"
    assert painters.pick("free") == "free"


def test_a_failing_painter_is_replaced_by_the_free_one(tmp_path, monkeypatch):
    def fail(prompt):
        raise RuntimeError("no credit left")

    monkeypatch.setitem(backdrops.SERVICES, "higgsfield", fail)
    monkeypatch.setitem(backdrops.SERVICES, "free", lambda description: _png())
    assert backdrops.paint("a street", tmp_path, "higgsfield").is_file()


# ----------------------------------------------------------------------------- other devices


@pytest.fixture
def online(chat, tmp_path, own_settings):
    code = access.Access()
    httpd = web.make_server(0, mcp_server.Studio(tmp_path), chat, code)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield httpd.server_address[1], code
    httpd.shutdown()
    httpd.server_close()


def _ask(port, method, path, body="", **headers):
    connection = http.client.HTTPConnection("127.0.0.1", port)
    connection.request(method, path, body, {"Host": "x.trycloudflare.com", **headers})
    response = connection.getresponse()
    return response.status, response.read(), response.getheader("Set-Cookie")


def test_other_devices_need_the_code(online):
    port, code = online
    assert b'name="code"' in _ask(port, "GET", "/")[1]
    for path in ("/api/start", "/api/chats", "/files/a/a.mp4", "/advanced", "/portrait/zak.png"):
        assert _ask(port, "GET", path)[0] == 401
        # A tunnel that rewrites the host does not make a device local.
        assert _ask(port, "GET", path, **{"Host": f"127.0.0.1:{port}", "Cf-Connecting-Ip": "1.2.3.4"})[0] == 401
    assert _ask(port, "POST", "/api/send", "{}")[0] == 401
    assert _ask(port, "POST", "/login", "code=wrong")[0] == 401
    status, _, cookie = _ask(port, "POST", "/login", f"code={code.code}", Origin="https://x.trycloudflare.com")
    assert status == 303 and all(word in cookie for word in ("HttpOnly", "Secure", "SameSite=Strict"))
    signed = {"Cookie": cookie.split(";")[0]}
    assert json.loads(_ask(port, "GET", "/api/start", **signed)[1])["remote"] is True
    for path in access.LOCAL_ONLY:
        assert _ask(port, "POST", path, "{}", **signed)[0] == 403
    assert _ask(port, "POST", "/api/stop", "{}", Origin="https://evil.example", **signed)[0] == 403


def test_the_code_cannot_be_guessed_by_trying(online):
    port, code = online
    for _ in range(access.TRIES):
        assert _ask(port, "POST", "/login", "code=no")[0] == 401
    assert _ask(port, "POST", "/login", f"code={code.code}")[0] == 401


def test_other_devices_never_spend_money(online, chat, monkeypatch):
    port, code = online
    seen = []
    monkeypatch.setattr(chat, "send", lambda chat_id, text, prefs, pictures=None: seen.append(prefs["painter"]) or "x")
    signed = {"Cookie": _ask(port, "POST", "/login", f"code={code.code}")[2].split(";")[0]}
    body = json.dumps({"text": "a", "prefs": {"painter": "gemini"}})
    assert _ask(port, "POST", "/api/send", body, **signed)[0] == 200 and seen == ["auto"]


def test_without_online_other_devices_are_refused(page):
    assert _ask(int(page.rsplit(":", 1)[1]), "GET", "/")[0] == 403


def test_the_free_ai_tries_another_name_when_one_is_broken(monkeypatch):
    asked = []

    def chat(url, model, messages, *args, **more):
        asked.append(model)
        if len(asked) == 1:
            body = io.BytesIO(b'{"error": {"message": "Invalid model or alias"}}')
            raise urllib.error.HTTPError(url, 400, "Bad Request", {}, body)
        return "hello"

    monkeypatch.setattr(brains, "key", lambda name: "")
    monkeypatch.setattr(brains, "_chat", chat)
    monkeypatch.setattr(brains.time, "sleep", lambda seconds: None)
    assert brains._ask_free("", [], lambda seconds: None) == "hello"
    assert len(set(asked)) == 2


def test_the_example_given_to_the_ai_is_a_valid_dialogue():
    spec = repair.structure(json.loads(json.dumps(director.TALKING)), None, "cinema")
    assert not [i for i in schema.validate(spec) if i.level == "error"]
    assert spec["music"] == director.TALKING["music"] and spec["dialogue"] == director.TALKING["dialogue"]
    assert director.weak_points(spec, {"seconds": 25}) == []
    assert "The diet" in director.system_prompt({"voice": "auto"})
    assert "The diet" not in director.system_prompt({"voice": "female"})


def test_a_dull_first_draft_gets_a_second_look(chat, monkeypatch):
    monkeypatch.setattr(director, "weak_points", chat.weak_points)
    told = {"title": "T", "text": "Zak met Lina.", "scenes": [
        {"start": 0, "actors": {"zak": {"character": "zak"}, "lina": {"character": "lina"}}}]}  # fmt: skip
    talk = json.loads(json.dumps(director.TALKING))
    chat.answers += [{"say": "one", "scene": told}, {"say": "two", "scene": talk}]
    wish = {"cast": [], "theme": "cinema", "seconds": 25}
    assert _finish(chat, chat.send(None, "a joke", wish))[-1]["text"] == "two"
    request = chat.asked[-1][-1]["content"]
    assert "first person" in request and "words" in request
    # the first draft is kept when the second one is worse
    chat.answers += [{"say": "one", "scene": told}, "sorry", "sorry"]
    assert _finish(chat, chat.send(None, "a joke", wish))[-1]["text"] == "one"


@pytest.mark.parametrize(
    "camera", [{"zoom": 1.2, "center": [500, 800]}, {"zoom": 1.8}, {"zoom": 1.5, "center": [1, 9]}]
)
def test_the_feet_stay_above_the_captions(camera):
    spec = {"text": "hello there", "scenes": [{"start": 0, "actors": {"zak": {"character": "zak"}}, "camera": camera}]}
    camera = repair.structure(spec, None, "cinema")["scenes"][0]["camera"]
    assert 960 + (1250 - camera["center"][1]) * camera["zoom"] <= 1332


def test_a_close_up_does_not_cut_two_characters():
    actors = {"zak": {"character": "zak"}, "lina": {"character": "lina"}}
    spec = {"text": "hello there", "scenes": [{"start": 0, "actors": actors, "camera": {"zoom": 1.6}}]}
    assert repair.structure(spec, None, "cinema")["scenes"][0]["camera"]["zoom"] == 1.25
