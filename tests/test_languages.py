"""Language and voice resolution, scripts and fonts."""

import pytest

from mimo import fonts, languages


def test_language_gives_default_voices():
    assert languages.resolve("es", None) == (languages.get("es"), "es-ES-AlvaroNeural")
    assert languages.resolve("es", "female")[1] == "es-ES-ElviraNeural"


def test_voice_gives_the_language():
    lang, voice = languages.resolve(None, "pt-BR-FranciscaNeural")
    assert lang.code == "pt" and voice == "pt-BR-FranciscaNeural"


def test_unknown_language_without_voice_explains_what_to_do():
    with pytest.raises(SystemExit, match="mimo voices"):
        languages.resolve("mg", None)


def test_number_conventions():
    assert languages.get("fr").decimal_comma and not languages.get("en").decimal_comma
    assert languages.get("hi").currency == "₹"


def test_script_detection():
    assert fonts.script_of("Hello") == "latin"
    assert fonts.script_of("Привет") == "cyrillic"
    assert fonts.script_of("مرحبا") == "arabic"
    assert fonts.script_of("こんにちは") == "japanese"
    assert fonts.script_of("你好", "zh") == "han"
    assert fonts.script_of("你好", "ja") == "japanese"
