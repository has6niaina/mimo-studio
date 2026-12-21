"""Burned-in captions: one line at a time, split by meaning, with the spoken word highlighted.

The narration text is aligned with the word timings from the voice, then cut:

1. at the end of every sentence or clause (``. ? ! : ;`` and their equivalents in other scripts);
2. then into balanced halves while a line is wider than ``max_width`` pixels, never right after a
   short "glue" word (``the``, ``de``, ``para`` ...) or a number.

Works with and without spaces between words (Chinese, Japanese, Thai) and right-to-left scripts.
"""

from __future__ import annotations

from dataclasses import dataclass

from PIL import ImageDraw

from mimo import fonts
from mimo.languages import Language
from mimo.pen import SS, W
from mimo.timing import plain

CLAUSE_END = set(".?!:;…。！？；：،؟।")
SOFT_BREAK = set(",，、")
CLOSING = set(".,?!:;…»)]}。，！？；：、،؟।\"'")


@dataclass
class Cue:
    start: float
    end: float
    tokens: list  # display text of each spoken word, with its punctuation
    seps: list  # what follows each token: " " or "" (no spaces in Chinese, Japanese ...)
    token_starts: list  # when each token starts being spoken

    @property
    def text(self) -> str:
        return "".join(tok + sep for tok, sep in zip(self.tokens, self.seps)).strip()


def _align(words: list[dict], src: str) -> list:
    """Character span of every spoken word inside the source text (None when not found)."""
    low = src.lower()
    spans, pos = [], 0
    for w in words:
        needle = w["word"].replace("\u2019", "'").lower()
        i = low.find(needle, pos)
        if i < 0 or i - pos > 60:
            spans.append(None)
            continue
        spans.append((i, i + len(needle)))
        pos = i + len(needle)
    return spans


def _split_gap(gap: str, last: bool) -> tuple:
    """Split the text between two words into (trailing part, leading part of the next, separator)."""
    if last:
        return gap.rstrip(), "", ""
    if not any(c.isspace() for c in gap):
        return gap, "", ""  # no space: attached punctuation or a script without spaces
    stripped = gap.rstrip()
    cut = len(stripped)
    while cut > 0 and not stripped[cut - 1].isspace():
        cut -= 1
    trail, lead = stripped[:cut].rstrip(), stripped[cut:]
    if lead and lead[0] in CLOSING:  # French " ?", " !" stay with the previous word
        trail, lead = stripped, ""
    return trail, lead, " "


def _tokens(words: list[dict], src: str):
    spans = _align(words, src)
    n = len(words)
    tokens, seps, gaps = [], [], []
    lead = src[: spans[0][0]].strip() if n and spans[0] else ""
    for k in range(n):
        span = spans[k]
        word = src[span[0] : span[1]] if span else words[k]["word"]
        if span and k + 1 < n and spans[k + 1]:
            gap = src[span[1] : spans[k + 1][0]]
        elif span and k + 1 == n:
            gap = src[span[1] :]
        else:
            gap = " "
        trail, next_lead, sep = _split_gap(gap, k + 1 == n)
        tokens.append(lead + word + trail)
        seps.append(sep)
        gaps.append(word[-1:] + gap)
        lead = next_lead
    return tokens, seps, gaps


def build(words: list[dict], text: str, measure, max_width: float, language: Language) -> list[Cue]:
    """Caption cues for the narration. ``measure(str)`` returns a width in output pixels."""
    if not words:
        return []
    src = text.replace("\u2019", "'")
    tokens, seps, gaps = _tokens(words, src)

    def width(idx) -> float:
        return measure("".join(tokens[j] + (seps[j] if j != idx[-1] else "") for j in idx))

    def is_glue(j) -> bool:
        key = plain(words[j]["word"])
        return key in language.glue or key.isdigit()

    clauses, current = [], []
    for k in range(len(words)):
        current.append(k)
        gap = gaps[k]
        if any(c in CLAUSE_END for c in gap) or (
            any(c in SOFT_BREAK for c in gap) and width(current) >= 0.3 * max_width
        ):
            clauses.append(current)
            current = []
    if current:
        clauses.append(current)

    def split(idx):
        if width(idx) <= max_width or len(idx) < 2:
            return [idx]
        best, cut = None, 1
        for c in range(1, len(idx)):
            cost = abs(width(idx[:c]) - width(idx[c:])) + (10_000 if is_glue(idx[c - 1]) else 0)
            if best is None or cost < best:
                best, cut = cost, c
        return split(idx[:cut]) + split(idx[cut:])

    groups = [g for clause in clauses for g in split(clause)]
    cues = []
    for gi, g in enumerate(groups):
        first, last = g[0], g[-1]
        start = words[first]["start"]
        end = words[last]["end"] + 0.5
        if gi + 1 < len(groups):
            nxt = words[groups[gi + 1][0]]["start"]
            # Close small pauses so the captions do not flicker.
            end = nxt - 0.03 if nxt - words[last]["end"] < 0.9 else min(end, nxt - 0.03)
        cues.append(Cue(start, end, [tokens[j] for j in g], [seps[j] for j in g], [words[j]["start"] for j in g]))
    return cues


def draw(img, cue: Cue, t: float, y: float, size: int, color, highlight, stroke=None, weight=2, language=None):
    """Draw one cue centred at baseline ``y``; the token being spoken gets the ``highlight`` colour."""
    face = fonts.font_for(cue.text, size * SS, weight, language)
    rtl = fonts.script_of(cue.text, language) in fonts.RTL_SCRIPTS
    stroke_w = stroke[0] * SS if stroke else 0
    space = face.getlength(" ")
    widths = [face.getlength(tok) for tok in cue.tokens]
    gaps = [space if sep else 0.0 for sep in cue.seps[:-1]] + [0.0]
    total = sum(widths) + sum(gaps)
    current = max([i for i, ts in enumerate(cue.token_starts) if ts <= t] or [0])
    pen = ImageDraw.Draw(img)
    x = W * SS / 2 + (total / 2 if rtl else -total / 2)
    for i, tok in enumerate(cue.tokens):
        fill = highlight if (highlight and i == current) else color
        left = x - widths[i] if rtl else x
        pen.text(
            (left, y * SS), tok, font=face, fill=fill, anchor="ls", stroke_width=stroke_w,
            stroke_fill=stroke[1] if stroke else None,
        )  # fmt: skip
        x += -(widths[i] + gaps[i]) if rtl else widths[i] + gaps[i]
