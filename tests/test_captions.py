"""Caption line building in several languages (measured with a fixed width per character)."""

from mimo import captions, languages


def words_of(text, step=0.3):
    out, t = [], 0.0
    for raw in text.split():
        word = raw.strip('.,?!¿¡:;…«»"')
        if word:
            out.append({"word": word, "start": round(t, 2), "end": round(t + 0.25, 2)})
            t += step
    return out


def build(text, language, max_width=400):
    def measure(s):
        return 20 * len(s)

    return [c.text for c in captions.build(words_of(text), text, measure, max_width, languages.get(language))]


def test_sentences_never_share_a_line():
    assert build("Save money. Spend less.", "en") == ["Save money.", "Spend less."]


def test_long_clause_is_split_in_balanced_halves_not_after_glue_words():
    lines = build("If you get one percent better every day of the year", "en")
    assert all(20 * len(line) <= 400 for line in lines)
    assert not any(line.split()[-1] in languages.get("en").glue for line in lines[:-1])


def test_french_spaced_punctuation_stays_with_its_word():
    assert build("Tu es prêt ? Allons-y !", "fr") == ["Tu es prêt ?", "Allons-y !"]


def test_spanish_opening_marks_stay_with_the_next_word():
    assert build("¿Y si retrocedes? ¡Nada!", "es") == ["¿Y si retrocedes?", "¡Nada!"]


def test_scripts_without_spaces():
    text = "每天进步一点。一年后不同。"
    words = [
        {"word": w, "start": i * 0.3, "end": i * 0.3 + 0.2}
        for i, w in enumerate(["每天", "进步", "一点", "一年后", "不同"])
    ]
    cues = captions.build(words, text, lambda s: 40 * len(s), 900, languages.get("zh"))
    assert [c.text for c in cues] == ["每天进步一点。", "一年后不同。"]
