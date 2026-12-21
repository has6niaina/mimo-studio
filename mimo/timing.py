"""Turn time anchors from a scene file into seconds.

An anchor is either a number of seconds or a spoken word:

* ``"money"``: when the first "money" is spoken (after the start of the current scene);
* ``"money#2"``: the second one;
* ``"money+0.3"`` / ``"money-0.2"``: shifted by seconds;
* ``"end:money"``: when that word finishes;
* ``"end"``: the end of the narration.

Matching ignores case, accents and punctuation. The French forms ``"fin"`` and ``"fin:mot"`` are
accepted too.
"""

from __future__ import annotations

import re
import unicodedata

_ANCHOR = re.compile(r"^((?:end|fin):)?(.*?)(?:#(\d+))?\s*([+-]\s*\d+(?:\.\d+)?)?$")


def plain(text: str) -> str:
    """Lower case, no accents or diacritics, letters, digits and apostrophes only."""
    text = text.replace("\u2019", "'").lower()
    text = "".join(c for c in text if c.isalnum() or c == "'")
    return "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn")


class AnchorError(ValueError):
    pass


class Clock:
    """Resolves anchors against the word timings of the narration."""

    def __init__(self, words: list[dict], duration: float):
        self.words, self.duration = words, duration

    def __call__(self, anchor, after: float = 0.0) -> float:
        """Seconds for ``anchor``; words are searched from ``after`` on (the scene start)."""
        if anchor is None:
            return 0.0
        if isinstance(anchor, (int, float)):
            return float(anchor)
        match = _ANCHOR.match(str(anchor).strip())
        at_end, needle = match.group(1), match.group(2).strip()
        nth = int(match.group(3) or 1)
        offset = float(match.group(4).replace(" ", "")) if match.group(4) else 0.0
        if needle in ("end", "fin") and not at_end:
            return self.duration + offset
        try:
            return float(needle) + offset
        except ValueError:
            pass
        key = plain(needle)
        pool = [w for w in self.words if w["start"] >= after - 0.05]
        hits = [w for w in pool if plain(w["word"]) == key] or [w for w in pool if key and key in plain(w["word"])]
        if len(hits) < nth:
            spoken = " ".join(w["word"] for w in pool)
            raise AnchorError(f"anchor {anchor!r} not found after {after:.2f}s. Words spoken from there: {spoken}")
        return hits[nth - 1]["end" if at_end else "start"] + offset
