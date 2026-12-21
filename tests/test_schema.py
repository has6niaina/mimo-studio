"""Scene file normalisation (French keys -> English) and validation messages."""

from mimo import schema

OLD_FRENCH = {
    "texte": "Bonjour tout le monde.",
    "voix": "fr-FR-HenriNeural",
    "style": "a2",
    "sous_titres": {"taille": 60, "max_car": 30},
    "scenes": [
        {
            "debut": 0,
            "sol": 1200,
            "acteurs": {"mimo": {"x": 300, "sens": -1, "pose": "content"}},
            "objets": {"p": {"type": "piece", "echelle": 1.5}, "g": {"type": "graphique", "forme": "decroit"}},
            "actions": [
                {"a": "Bonjour", "qui": "mimo", "fait": "walk", "vers": 500, "duree": 1},
                {"a": "monde", "qui": "p", "fait": "pop", "son": "aucun"},
            ],
        }
    ],
}


def test_normalize_translates_french_keys_and_values():
    spec = schema.normalize(OLD_FRENCH)
    assert spec["text"] == "Bonjour tout le monde."
    assert spec["theme"] == "a2"
    assert spec["captions"] == {"size": 60, "max_width": 840}
    scene = spec["scenes"][0]
    assert scene["start"] == 0 and scene["ground"] == 1200
    assert scene["actors"]["mimo"] == {"x": 300, "facing": -1, "pose": "happy"}
    assert scene["objects"]["p"] == {"type": "coin", "scale": 1.5}
    assert scene["objects"]["g"] == {"type": "chart", "shape": "decay"}
    assert scene["actions"][0] == {"at": "Bonjour", "who": "mimo", "do": "walk", "to": 500, "duration": 1}
    assert scene["actions"][1]["sound"] == "none"


def test_normalize_does_not_modify_its_input():
    schema.normalize(OLD_FRENCH)
    assert "texte" in OLD_FRENCH


def test_valid_file_has_no_issues(tmp_path):
    assert schema.validate(schema.normalize(OLD_FRENCH), tmp_path) == []


def test_errors_carry_location_and_suggestion(tmp_path):
    spec = schema.normalize(OLD_FRENCH)
    spec["scenes"][0]["actions"][0]["do"] = "wlak"
    spec["scenes"][0]["decor"] = "citty"
    messages = [str(i) for i in schema.validate(spec, tmp_path)]
    assert any("scenes[0].actions[0]" in m and "'walk'" in m for m in messages)
    assert any("scenes[0]" in m and "'city'" in m for m in messages)


def test_dump_is_valid_json_and_keeps_actions_on_one_line():
    import json

    text = schema.dump(schema.normalize(OLD_FRENCH))
    assert json.loads(text) == schema.normalize(OLD_FRENCH)
    assert '{"at": "Bonjour", "who": "mimo", "do": "walk", "to": 500, "duration": 1}' in text
