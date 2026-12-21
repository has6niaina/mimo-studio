"""The chat studio: understanding the AI, mending its mistakes, and the conversation itself."""

import json
import stat
import threading
import time
import urllib.error
import urllib.request

import pytest

from mimo import backdrops, brains, characters, director, mcp_server, music, repair, schema, web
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
    assert "Characters: zak." in text and '"theme": "ink"' in text and "about 45 seconds" in text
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
    spec = repair.structure(SLOPPY, ["robo", "nana"], "pop")
    used = {a["character"] for s in spec["scenes"] for a in s["actors"].values()}
    assert used == {"robo", "nana"} and spec["theme"] == "pop"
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
    monkeypatch.setattr(director, "narration", lambda folder, text, voice, rate: (_words(text), 6.4))
    boss = Director(tmp_path, ask=ask, pick=lambda wish: "test", painter=lambda *a: None)
    boss.answers, boss.asked = answers, asked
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
    assert start["looks"][0] == "cinema" and set(start["cast"]) == set(characters.builtin_names())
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
