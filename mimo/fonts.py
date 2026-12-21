"""Font selection per writing system.

Every piece of text is drawn with a font that can actually display it. The script of the text
(Latin, Arabic, Devanagari, Han...) is detected from its characters, then the first available
font for that script is used, in this order:

1. your own font in ``fonts/`` (``custom-Light.ttf``, ``custom-Regular.ttf``, ``custom-Bold.ttf``),
   used for Latin text;
2. a font installed with the operating system (never copied into this repository);
3. a free font downloaded by ``mimo fonts install`` (Comic Neue and Noto, SIL Open Font License).

Weights are numbered 0 = light, 1 = regular, 2 = bold.
"""

from __future__ import annotations

import sys
import unicodedata
import urllib.request
from functools import lru_cache
from pathlib import Path

from PIL import ImageFont, features

from mimo.paths import FONTS_DIR

WEIGHTS = ("Light", "Regular", "Bold")

# Scripts that need text shaping (joined letters, reordering, right-to-left).
COMPLEX_SCRIPTS = {"arabic", "hebrew", "devanagari", "bengali", "thai"}
RTL_SCRIPTS = {"arabic", "hebrew"}

_UNICODE_PREFIXES = (
    ("CJK", "han"),
    ("HIRAGANA", "japanese"),
    ("KATAKANA", "japanese"),
    ("HANGUL", "korean"),
    ("ARABIC", "arabic"),
    ("HEBREW", "hebrew"),
    ("DEVANAGARI", "devanagari"),
    ("BENGALI", "bengali"),
    ("THAI", "thai"),
    ("CYRILLIC", "cyrillic"),
    ("GREEK", "greek"),
)

# Which script a language writes in, when the text alone is ambiguous (Han for Japanese).
LANGUAGE_SCRIPT = {"ja": "japanese", "ko": "korean", "zh": "han"}

_GOOGLE = "https://github.com/google/fonts/raw/main/ofl/"

# Free fonts that `mimo fonts install <script>` can download: script -> [(file name, url)].
DOWNLOADS = {
    "latin": [(f"ComicNeue-{w}.ttf", f"{_GOOGLE}comicneue/ComicNeue-{w}.ttf") for w in WEIGHTS],
    "cyrillic": [("NotoSans.ttf", _GOOGLE + "notosans/NotoSans%5Bwdth%2Cwght%5D.ttf")],
    "greek": [("NotoSans.ttf", _GOOGLE + "notosans/NotoSans%5Bwdth%2Cwght%5D.ttf")],
    "arabic": [("NotoSansArabic.ttf", _GOOGLE + "notosansarabic/NotoSansArabic%5Bwdth%2Cwght%5D.ttf")],
    "hebrew": [("NotoSansHebrew.ttf", _GOOGLE + "notosanshebrew/NotoSansHebrew%5Bwdth%2Cwght%5D.ttf")],
    "devanagari": [("NotoSansDevanagari.ttf", _GOOGLE + "notosansdevanagari/NotoSansDevanagari%5Bwdth%2Cwght%5D.ttf")],
    "bengali": [("NotoSansBengali.ttf", _GOOGLE + "notosansbengali/NotoSansBengali%5Bwdth%2Cwght%5D.ttf")],
    "thai": [("NotoSansThai.ttf", _GOOGLE + "notosansthai/NotoSansThai%5Bwdth%2Cwght%5D.ttf")],
    "han": [("NotoSansSC.ttf", _GOOGLE + "notosanssc/NotoSansSC%5Bwght%5D.ttf")],
    "japanese": [("NotoSansJP.ttf", _GOOGLE + "notosansjp/NotoSansJP%5Bwght%5D.ttf")],
    "korean": [("NotoSansKR.ttf", _GOOGLE + "notosanskr/NotoSansKR%5Bwght%5D.ttf")],
    "symbols": [("NotoSans.ttf", _GOOGLE + "notosans/NotoSans%5Bwdth%2Cwght%5D.ttf")],
}

_MAC = "/System/Library/Fonts/"
_MAC_SUP = _MAC + "Supplemental/"
_WIN = "C:/Windows/Fonts/"
_LINUX_NOTO = (
    "/usr/share/fonts/truetype/noto/",
    "/usr/share/fonts/noto/",
    "/usr/share/fonts/google-noto/",
)

# System fonts per script. A tuple holds one file per weight (light, regular, bold); a plain
# string is a single file used for every weight. ``.ttc`` collections use face index = weight
# only for Chalkboard SE, whose faces are ordered light, regular, bold.
SYSTEM_FONTS = {
    "latin": [
        _MAC_SUP + "ChalkboardSE.ttc",
        (_WIN + "comic.ttf", _WIN + "comic.ttf", _WIN + "comicbd.ttf"),
    ],
    "cyrillic": [
        (_MAC_SUP + "Comic Sans MS.ttf", _MAC_SUP + "Comic Sans MS.ttf", _MAC_SUP + "Comic Sans MS Bold.ttf"),
        (_WIN + "comic.ttf", _WIN + "comic.ttf", _WIN + "comicbd.ttf"),
        *[d + "NotoSans-Regular.ttf" for d in _LINUX_NOTO],
    ],
    "arabic": [_MAC + "GeezaPro.ttc", _WIN + "arial.ttf", *[d + "NotoSansArabic-Regular.ttf" for d in _LINUX_NOTO]],
    "hebrew": [_MAC + "ArialHB.ttc", _WIN + "arial.ttf", *[d + "NotoSansHebrew-Regular.ttf" for d in _LINUX_NOTO]],
    "devanagari": [
        _MAC + "Kohinoor.ttc",
        _WIN + "Nirmala.ttf",
        *[d + "NotoSansDevanagari-Regular.ttf" for d in _LINUX_NOTO],
    ],
    "bengali": [
        _MAC + "KohinoorBangla.ttc",
        _WIN + "Nirmala.ttf",
        *[d + "NotoSansBengali-Regular.ttf" for d in _LINUX_NOTO],
    ],
    "thai": [_MAC_SUP + "Thonburi.ttc", _WIN + "tahoma.ttf", *[d + "NotoSansThai-Regular.ttf" for d in _LINUX_NOTO]],
    "han": [_MAC + "STHeiti Medium.ttc", _MAC + "Hiragino Sans GB.ttc", _WIN + "msyh.ttc"],
    "japanese": [_MAC + "ヒラギノ角ゴシック W4.ttc", _WIN + "YuGothM.ttc", _WIN + "meiryo.ttc"],
    "korean": [_MAC + "AppleSDGothicNeo.ttc", _WIN + "malgun.ttf"],
}
# Broad fallback for characters the script font lacks, such as currency signs (₽ ₪ ₺ ₱).
SYSTEM_FONTS["symbols"] = [
    _MAC + "SFNSRounded.ttf",
    _MAC_SUP + "Arial Unicode.ttf",
    _WIN + "seguisym.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    *[d + "NotoSans-Regular.ttf" for d in _LINUX_NOTO],
]
SYSTEM_FONTS["greek"] = SYSTEM_FONTS["cyrillic"]
# Linux distributions often ship Noto CJK as one big collection.
for _script in ("han", "japanese", "korean"):
    SYSTEM_FONTS[_script] += ["/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"]


def script_of(text: str, language: str | None = None) -> str:
    """The writing system of ``text``: the first non-Latin script found, else ``latin``."""
    for ch in text:
        if ch.isascii() or not ch.isalpha():
            continue
        name = unicodedata.name(ch, "")
        for prefix, script in _UNICODE_PREFIXES:
            if name.startswith(prefix):
                if script == "han" and language:
                    return LANGUAGE_SCRIPT.get(language.split("-")[0], "han")
                return script
    return "latin"


def needs_shaping(script: str) -> bool:
    return script in COMPLEX_SCRIPTS


def shaping_available() -> bool:
    """True when Pillow can shape complex scripts (libraqm and FriBiDi are present)."""
    return bool(features.check("raqm"))


def _candidates(script: str):
    """Yield (path, face index, variable-font weight name) for ``script``, best first."""
    if script == "latin":
        custom = [FONTS_DIR / f"custom-{w}.ttf" for w in WEIGHTS]
        if all(p.exists() for p in custom):
            yield tuple(str(p) for p in custom), None
    for entry in SYSTEM_FONTS.get(script, []):
        yield entry, None
    for name, _url in DOWNLOADS.get(script, []):
        yield None, name


def _resolve(script: str, weight: int) -> tuple[str, int, str | None]:
    for entry, download_name in _candidates(script):
        if download_name:
            if script == "latin":
                path = FONTS_DIR / f"ComicNeue-{WEIGHTS[weight]}.ttf"
                if path.exists():
                    return str(path), 0, None
                continue
            path = FONTS_DIR / download_name
            if path.exists():
                return str(path), 0, WEIGHTS[weight]
            continue
        if isinstance(entry, tuple):
            path = entry[weight]
            if Path(path).exists():
                return path, 0, None
        elif Path(entry).exists():
            index = weight if entry.endswith("ChalkboardSE.ttc") else 0
            return entry, index, None
    raise SystemExit(
        f"No font can display {script} text on this computer.\nInstall a free one with:  mimo fonts install {script}"
    )


@lru_cache(maxsize=128)
def font(size: int, weight: int = 1, script: str = "latin") -> ImageFont.FreeTypeFont:
    """A font of ``size`` pixels for ``script`` (weight 0 light, 1 regular, 2 bold)."""
    path, index, variation = _resolve(script, weight)
    face = ImageFont.truetype(path, size, index=index)
    if variation:
        try:
            face.set_variation_by_name(variation)
        except (OSError, ValueError):
            pass  # static font or unnamed instance: keep its default weight
    return face


def _missing_glyphs(face: ImageFont.FreeTypeFont, text: str) -> bool:
    """True when ``face`` draws some character of ``text`` as the empty "notdef" box."""

    def shape(ch):
        mask = face.getmask(ch)
        return mask.size, bytes(mask)

    notdef = shape("\ue000")
    return any(shape(ch) == notdef for ch in set(text) if not ch.isspace())


@lru_cache(maxsize=1024)
def font_for(text: str, size: int, weight: int = 1, language: str | None = None) -> ImageFont.FreeTypeFont:
    """The best font for ``text``: its script's font, or a broad Unicode font if glyphs are missing."""
    face = font(size, weight, script_of(text, language))
    if len(text) <= 12 and _missing_glyphs(face, text):  # short texts only: symbols, labels
        try:
            return font(size, weight, "symbols")
        except SystemExit:
            pass
    return face


def install(script: str, quiet: bool = False) -> list[Path]:
    """Download the free fonts for ``script`` into ``fonts/``. Returns the files written."""
    if script not in DOWNLOADS:
        raise SystemExit(f"Unknown script {script!r}. Scripts: {', '.join(sorted(DOWNLOADS))}")
    FONTS_DIR.mkdir(exist_ok=True)
    written = []
    for name, url in DOWNLOADS[script]:
        target = FONTS_DIR / name
        if target.exists():
            continue
        if not quiet:
            print(f"Downloading {name} ...", file=sys.stderr)
        tmp = target.with_suffix(".part")
        urllib.request.urlretrieve(url, tmp)
        tmp.rename(target)
        written.append(target)
    font.cache_clear()
    font_for.cache_clear()
    return written


def report() -> list[tuple[str, str]]:
    """(script, font file or 'missing') for every supported script."""
    rows = []
    for script in sorted(DOWNLOADS):
        try:
            rows.append((script, _resolve(script, 1)[0]))
        except SystemExit:
            rows.append((script, "missing"))
    return rows
