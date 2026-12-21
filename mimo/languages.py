"""Languages: default voices, caption line-break rules, number and currency conventions.

Any of the 75+ languages offered by Edge TTS works: give a ``voice`` such as ``"sw-KE-ZuriNeural"``
and the language is taken from it. The languages listed here also get default voices, so
``"language": "es"`` alone is enough, plus better caption line breaks.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Language:
    code: str
    name: str
    male: str
    female: str
    # Short words a caption line should not end with ("the", "de", ...).
    glue: frozenset = field(default_factory=frozenset)
    decimal_comma: bool = False
    currency: str = "$"

    def storyteller(self, female: bool = False) -> str:
        """The most natural free voice for telling a story."""
        return STORYTELLERS.get(self.code, (self.male, self.female))[female]


def _words(text: str) -> frozenset:
    return frozenset(text.split())


_EN = _words(
    "a an the of to in on at for and or but with by from as into about your my his her its our their "
    "this that these those is are was were be been not no you we they he she it i if so very more than "
    "two three four five ten twenty hundred thousand"
)
_FR = _words(
    "un une le la les des du de d'un d'une au aux pour tu il elle on je ne te se me et ou si en a à ton ta "
    "tes mon ma mes son sa ses ce cette ces qui que plus tres très par sur dans avec sans nous vous leur leurs "
    "deux trois quatre cinq dix vingt trente cent mille"
)
_ES = _words(
    "el la los las un una unos unas de del al a en y o que por para con sin tu tus mi mis su sus se te me lo "
    "le les no muy más mas es si cada este esta estos estas dos tres cuatro cinco diez veinte cien mil"
)
_PT = _words(
    "o a os as um uma uns umas de do da dos das no na nos nas em e ou que por para com sem teu tua seu sua se "
    "te me não nao muito mais é"
)
_DE = _words(
    "der die das den dem des ein eine einen einem einer und oder zu in im an am auf mit von für fur ist "
    "nicht sehr mehr du dein deine sie er es wir ihr"
)
_IT = _words(
    "il lo la i gli le un uno una di del della dei delle a al alla in nel nella e o che per con senza tu tuo "
    "tua suo sua si ti mi non molto più piu è"
)

# Newer voices, more expressive than the defaults (male, female).
STORYTELLERS = {
    "en": ("en-US-AndrewMultilingualNeural", "en-US-AvaMultilingualNeural"),
    "fr": ("fr-FR-RemyMultilingualNeural", "fr-FR-VivienneMultilingualNeural"),
    "de": ("de-DE-FlorianMultilingualNeural", "de-DE-SeraphinaMultilingualNeural"),
}

LANGUAGES = {
    lang.code: lang
    for lang in (
        Language("en", "English", "en-US-AndrewNeural", "en-US-AvaNeural", _EN),
        Language("fr", "French", "fr-FR-HenriNeural", "fr-FR-DeniseNeural", _FR, True, "€"),
        Language("es", "Spanish", "es-ES-AlvaroNeural", "es-ES-ElviraNeural", _ES, True, "€"),
        Language("pt", "Portuguese", "pt-BR-AntonioNeural", "pt-BR-FranciscaNeural", _PT, True, "R$"),
        Language("de", "German", "de-DE-ChristophNeural", "de-DE-TanjaNeural", _DE, True, "€"),
        Language("it", "Italian", "it-IT-DiegoNeural", "it-IT-IsabellaNeural", _IT, True, "€"),
        Language("nl", "Dutch", "nl-NL-MaartenNeural", "nl-NL-FennaNeural", decimal_comma=True, currency="€"),
        Language("pl", "Polish", "pl-PL-MarekNeural", "pl-PL-ZofiaNeural", decimal_comma=True, currency="zł"),
        Language("ru", "Russian", "ru-RU-DmitryNeural", "ru-RU-SvetlanaNeural", decimal_comma=True, currency="₽"),
        Language("uk", "Ukrainian", "uk-UA-OstapNeural", "uk-UA-PolinaNeural", decimal_comma=True, currency="₴"),
        Language("tr", "Turkish", "tr-TR-AhmetNeural", "tr-TR-EmelNeural", decimal_comma=True, currency="₺"),
        Language("el", "Greek", "el-GR-NestorasNeural", "el-GR-AthinaNeural", decimal_comma=True, currency="€"),
        Language("ar", "Arabic", "ar-SA-HamedNeural", "ar-SA-ZariyahNeural"),
        Language("he", "Hebrew", "he-IL-AvriNeural", "he-IL-HilaNeural", currency="₪"),
        Language("hi", "Hindi", "hi-IN-MadhurNeural", "hi-IN-SwaraNeural", currency="₹"),
        Language("bn", "Bengali", "bn-IN-BashkarNeural", "bn-IN-TanishaaNeural", currency="₹"),
        Language("id", "Indonesian", "id-ID-ArdiNeural", "id-ID-GadisNeural", decimal_comma=True, currency="Rp"),
        Language("vi", "Vietnamese", "vi-VN-NamMinhNeural", "vi-VN-HoaiMyNeural", decimal_comma=True, currency="₫"),
        Language("th", "Thai", "th-TH-NiwatNeural", "th-TH-PremwadeeNeural", currency="฿"),
        Language("zh", "Chinese", "zh-CN-YunxiNeural", "zh-CN-XiaoxiaoNeural", currency="¥"),
        Language("ja", "Japanese", "ja-JP-KeitaNeural", "ja-JP-NanamiNeural", currency="¥"),
        Language("ko", "Korean", "ko-KR-InJoonNeural", "ko-KR-SunHiNeural", currency="₩"),
        Language("sw", "Swahili", "sw-KE-RafikiNeural", "sw-KE-ZuriNeural", currency="KSh"),
        Language("fil", "Filipino", "fil-PH-AngeloNeural", "fil-PH-BlessicaNeural", currency="₱"),
        Language("af", "Afrikaans", "af-ZA-WillemNeural", "af-ZA-AdriNeural", decimal_comma=True, currency="R"),
    )
}


def base_code(code: str) -> str:
    """``"pt-BR"`` -> ``"pt"``."""
    return code.split("-")[0].lower()


def from_voice(voice: str) -> str | None:
    """Language code of an Edge TTS voice name: ``"es-MX-DaliaNeural"`` -> ``"es"``."""
    parts = voice.split("-")
    return parts[0].lower() if len(parts) >= 3 else None


def get(code: str) -> Language:
    """The language for ``code``; unknown codes get neutral rules and no default voice."""
    key = base_code(code)
    return LANGUAGES.get(key) or Language(key, key, "", "")


def resolve(language: str | None, voice: str | None, default_language: str = "en") -> tuple[Language, str]:
    """Pick (language, voice) from what a scene file gives.

    ``voice`` may be a full Edge TTS name, ``"male"``/``"female"``, or missing. The language comes
    from ``language``, else from the voice name, else from ``default_language``.
    """
    explicit = voice not in (None, "", "male", "female")
    code = language or (from_voice(voice) if explicit else None) or default_language
    lang = get(code)
    if explicit:
        return lang, voice
    chosen = lang.female if voice == "female" else lang.male
    if not chosen:
        raise SystemExit(
            f"No default voice for language {code!r}. Pick one with:  mimo voices {code}\n"
            'then set it in the scene file, for example "voice": "xx-XX-NameNeural".'
        )
    return lang, chosen
