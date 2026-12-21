"""Word anchors -> seconds."""

import pytest

from mimo.timing import AnchorError, Clock, plain

WORDS = [
    {"word": "Un", "start": 0.3, "end": 0.5},
    {"word": "jour,", "start": 0.6, "end": 0.9},
    {"word": "un", "start": 1.0, "end": 1.1},
    {"word": "été", "start": 1.2, "end": 1.6},
]
clock = Clock(WORDS, duration=2.0)


def test_numbers_and_end():
    assert clock(1.25) == 1.25
    assert clock("end") == 2.0
    assert clock("fin-0.5") == 1.5


def test_words_ignore_case_accents_and_punctuation():
    assert clock("jour") == 0.6
    assert clock("ete") == 1.2
    assert plain("Été,") == "ete"


def test_occurrence_offset_and_word_end():
    assert clock("un#2") == 1.0
    assert clock("un+0.2") == pytest.approx(0.5)
    assert clock("end:jour") == 0.9
    assert clock("fin:jour") == 0.9


def test_search_starts_after_the_scene_start():
    assert clock("un", after=0.95) == 1.0


def test_unknown_word_lists_the_spoken_words():
    with pytest.raises(AnchorError, match="Words spoken from there"):
        clock("nuit")
