"""Tests for working with any AI: the guide, the importer, the MCP server and the web studio."""

from __future__ import annotations

import io
import json
import threading
import urllib.error
import urllib.request

import pytest

from mimo import guide, importer, mcp_server, poses, props, schema, web

SCENE = {
    "title": "Tiny test",
    "language": "en",
    "text": "Hello friends, look at this coin.",
    "scenes": [
        {
            "start": 0,
            "actors": {"a": {"character": "lina", "x": 400}},
            "objects": {"coin": {"type": "coin", "x": 700, "y": 900}},
            "actions": [
                {"at": "Hello", "who": "a", "do": "wave"},
                {"at": "coin", "who": "coin", "do": "pop"},
            ],
        }
    ],
}


# ----------------------------------------------------------------------------- guide


def test_reference_lists_the_whole_vocabulary():
    text = guide.reference()
    for name in [*poses.NAMES, *props.BUILDERS, "lina", "whiskers", "celebrate", "confetti", "punch"]:
        assert name in text, name


def test_every_action_is_described():
    for name in schema.ACTOR_ACTIONS:
        assert guide.ACTOR_ACTIONS.get(name) is not None, name
    for name in schema.OBJECT_ACTIONS:
        assert guide.OBJECT_ACTIONS.get(name) is not None, name
    for name in schema.CAMERA_ACTIONS:
        assert guide.CAMERA_ACTIONS.get(name), name


def test_prompt_example_is_valid():
    assert schema.validate(guide.EXAMPLE) == []


def test_prompt_carries_the_brief():
    text = guide.prompt("why we dream", "pt", "chalk", 40, "lina, max")
    assert "Topic: why we dream" in text
    assert '"language": "pt"' in text
    assert "about 100 words" in text
    assert "Characters: lina, max" in text
    assert "Ask me for the topic" in guide.prompt()


def test_json_schema_covers_the_examples():
    s = guide.json_schema()
    top, scene = s["properties"], s["properties"]["scenes"]["items"]["properties"]
    actions = scene["actions"]["items"]["properties"]
    for path in sorted((importer.PROJECTS_DIR.parent / "examples").glob("*/scene.json")):
        spec = json.loads(path.read_text(encoding="utf-8"))
        assert set(spec) <= set(top), path
        for sc in spec["scenes"]:
            assert set(sc) <= set(scene), path
            for action in sc.get("actions", []):
                assert set(action) <= set(actions), (path, action)
                assert action["do"] in actions["do"]["enum"]


def test_errors_message_lists_only_errors():
    issues = schema.validate(
        {"text": "hi", "scenes": [{"actors": {"mimo": {}}, "actions": [{"at": "hi", "who": "mimo", "do": "dancing"}]}]}
    )
    message = guide.errors_message(issues)
    assert "dancing" in message and "dance" in message and message.startswith("Mimo Studio found")


# ----------------------------------------------------------------------------- importer


def test_extract_from_a_chatty_answer():
    answer = (
        'Sure!\n\n```json\n{\n  // the title\n  "title": "A",\n  "text": "hi",\n'
        '  "scenes": [{"start": 0,},],\n}\n```\nEnjoy!'
    )
    spec = importer.extract_json(answer)
    assert spec == {"title": "A", "text": "hi", "scenes": [{"start": 0}]}


def test_extract_bare_json_and_strings_with_braces():
    spec = importer.extract_json('Here: {"text": "a {b} // not a comment, ok", "scenes": []} done')
    assert spec["text"] == "a {b} // not a comment, ok"


def test_extract_prefers_the_scene_file():
    answer = 'A character: {"base": "lina"}\n```json\n{"text": "hi", "scenes": []}\n```'
    assert importer.extract_json(answer) == {"text": "hi", "scenes": []}


@pytest.mark.parametrize("text", ["no json here", '{"text": "hi", "scenes": [}', '{"a": 1}'])
def test_extract_errors(text):
    with pytest.raises(importer.SceneTextError):
        importer.extract_json(text)


def test_slug_and_save(tmp_path):
    assert importer.slug("Pourquoi les chats ronronnent ?") == "pourquoi-les-chats-ronronnent"
    assert importer.slug("!!!") == "my-video"
    first = importer.save_project(SCENE, projects_dir=tmp_path)
    second = importer.save_project(SCENE, projects_dir=tmp_path)
    assert first.parent.name == "tiny-test" and second.parent.name == "tiny-test-2"
    again = importer.save_project(SCENE, "tiny-test", force=True, projects_dir=tmp_path)
    assert again == first
    assert json.loads(first.read_text(encoding="utf-8"))["title"] == "Tiny test"


# ----------------------------------------------------------------------------- MCP server


def _rpc(studio, *messages):
    lines = "".join(json.dumps(m) + "\n" for m in messages)
    out = io.StringIO()
    mcp_server.serve(io.StringIO(lines), out, studio)
    return {m["id"]: m for m in map(json.loads, out.getvalue().splitlines())}


def _call(i, name, **arguments):
    return {"jsonrpc": "2.0", "id": i, "method": "tools/call", "params": {"name": name, "arguments": arguments}}


def test_mcp_session(tmp_path):
    studio = mcp_server.Studio(tmp_path)
    replies = _rpc(
        studio,
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        _call(3, "save_scene", project="tiny", scene=SCENE),
        _call(4, "read_scene", project="tiny"),
        _call(5, "frame", project="tiny", time=1.0),
        _call(6, "read_scene", project="../secret"),
        _call(7, "save_scene", project="showcase-en", scene=SCENE),
        _call(8, "no_such_tool"),
        _call(9, "mimo_guide"),
        {"jsonrpc": "2.0", "id": 10, "method": "resources/list"},
    )
    assert replies[1]["result"]["protocolVersion"] == "2024-11-05"
    assert {t["name"] for t in replies[2]["result"]["tools"]} >= {"save_scene", "preview", "render"}
    assert "No structural errors" in replies[3]["result"]["content"][0]["text"]
    assert json.loads(replies[4]["result"]["content"][0]["text"])["title"] == "Tiny test"
    assert replies[5]["result"]["content"][1]["type"] == "image"
    for i in (6, 7, 8):
        assert replies[i]["result"]["isError"], i
    assert "Poses:" in replies[9]["result"]["content"][0]["text"]
    assert replies[10]["error"]["code"] == -32601
    assert (tmp_path / "tiny" / "scene.json").exists()


def test_mcp_reports_scene_errors(tmp_path):
    bad = dict(SCENE, scenes=[{"actors": {"mimo": {}}, "actions": [{"at": 0, "who": "mimo", "do": "dancing"}]}])
    replies = _rpc(mcp_server.Studio(tmp_path), _call(1, "save_scene", project="bad", scene=json.dumps(bad)))
    assert "Did you mean 'dance'" in replies[1]["result"]["content"][0]["text"]


@pytest.mark.parametrize("app", ["claude-desktop", "claude-code", "gemini", "codex", "cursor", "vscode"])
def test_mcp_config_snippets(app):
    text = mcp_server.config_snippet(app)
    assert "mimo" in text and "mcp" in text


# ----------------------------------------------------------------------------- web studio


@pytest.fixture
def studio_url(tmp_path):
    httpd = web.make_server(0, mcp_server.Studio(tmp_path))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()
    httpd.server_close()


def _request(url, body=None, headers=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


def test_web_page_and_info(studio_url):
    status, page = _request(studio_url + "/")
    assert status == 200 and b"Mimo Studio" in page and b"{{version}}" not in page
    status, body = _request(studio_url + "/api/info")
    info = json.loads(body)
    assert any(c["name"] == "robo" for c in info["characters"]) and "ChatGPT" in info["chat_apps"]


def test_web_import_save_and_preview(studio_url):
    answer = "Here it is:\n```json\n" + json.dumps(SCENE) + "\n```"
    status, body = _request(studio_url + "/api/import", {"text": answer})
    data = json.loads(body)
    assert status == 200 and data["project"] == "tiny-test" and data["fix_message"] == ""
    broken = data["text"].replace('"wave"', '"waving"')
    status, body = _request(studio_url + "/api/save", {"project": "tiny-test", "text": broken})
    assert "waving" in json.loads(body)["fix_message"]
    status, body = _request(studio_url + "/api/save", {"project": "tiny-test", "text": data["text"]})
    assert json.loads(body)["issues"] == []
    status, body = _request(studio_url + "/api/prompt", {"topic": "cats", "language": "fr"})
    assert "Topic: cats" in json.loads(body)["prompt"]


def test_web_refuses_other_sites_and_paths(studio_url):
    assert _request(studio_url + "/api/info", headers={"Host": "evil.example"})[0] == 403
    assert _request(studio_url + "/api/save", {}, headers={"Origin": "https://evil.example"})[0] == 403
    assert _request(studio_url + "/files/projects/../../LICENSE")[0] == 404
    assert _request(studio_url + "/files/other/x.jpg")[0] == 404
    assert _request(studio_url + "/api/scene?project=../x")[0] == 400
