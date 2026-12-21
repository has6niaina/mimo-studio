# Languages

Mimo speaks every language of Microsoft Edge TTS: more than 300 free voices in about 75 languages.

```json
{"language": "es", "voice": "female", "text": "¿Sabías que ...?"}
```

The language sets:

- the **default voices** (`"voice": "male"` or `"female"`);
- the **caption rules**: where a line may break, spacing of punctuation, right-to-left layout;
- the **font** used for captions and text objects;
- **numbers and money**: decimal comma or point in `count`, the symbol drawn on `coin` and `banknote`.

## Languages with default voices

`mimo languages` prints this table.

| code | language | male voice | female voice |
|---|---|---|---|
| `en` | English | en-US-AndrewNeural | en-US-AvaNeural |
| `fr` | French | fr-FR-HenriNeural | fr-FR-DeniseNeural |
| `es` | Spanish | es-ES-AlvaroNeural | es-ES-ElviraNeural |
| `pt` | Portuguese | pt-BR-AntonioNeural | pt-BR-FranciscaNeural |
| `de` | German | de-DE-ChristophNeural | de-DE-TanjaNeural |
| `it` | Italian | it-IT-DiegoNeural | it-IT-IsabellaNeural |
| `nl` | Dutch | nl-NL-MaartenNeural | nl-NL-FennaNeural |
| `pl` | Polish | pl-PL-MarekNeural | pl-PL-ZofiaNeural |
| `ru` | Russian | ru-RU-DmitryNeural | ru-RU-SvetlanaNeural |
| `uk` | Ukrainian | uk-UA-OstapNeural | uk-UA-PolinaNeural |
| `tr` | Turkish | tr-TR-AhmetNeural | tr-TR-EmelNeural |
| `el` | Greek | el-GR-NestorasNeural | el-GR-AthinaNeural |
| `ar` | Arabic | ar-SA-HamedNeural | ar-SA-ZariyahNeural |
| `he` | Hebrew | he-IL-AvriNeural | he-IL-HilaNeural |
| `hi` | Hindi | hi-IN-MadhurNeural | hi-IN-SwaraNeural |
| `bn` | Bengali | bn-IN-BashkarNeural | bn-IN-TanishaaNeural |
| `id` | Indonesian | id-ID-ArdiNeural | id-ID-GadisNeural |
| `vi` | Vietnamese | vi-VN-NamMinhNeural | vi-VN-HoaiMyNeural |
| `th` | Thai | th-TH-NiwatNeural | th-TH-PremwadeeNeural |
| `zh` | Chinese | zh-CN-YunxiNeural | zh-CN-XiaoxiaoNeural |
| `ja` | Japanese | ja-JP-KeitaNeural | ja-JP-NanamiNeural |
| `ko` | Korean | ko-KR-InJoonNeural | ko-KR-SunHiNeural |
| `sw` | Swahili | sw-KE-RafikiNeural | sw-KE-ZuriNeural |
| `fil` | Filipino | fil-PH-AngeloNeural | fil-PH-BlessicaNeural |
| `af` | Afrikaans | af-ZA-WillemNeural | af-ZA-AdriNeural |

For any other language or accent, pick a voice and give its full name; the language is read from it:

```bash
mimo voices es        # every Spanish voice: Spain, Mexico, Argentina, Colombia ...
mimo voices pt-PT
```

```json
{"voice": "es-MX-DaliaNeural"}
```

## Fonts

`mimo fonts` shows the font used for each writing system. Mimo prefers a handwriting font for Latin text
(Chalkboard SE on macOS, Comic Sans on Windows, else the free Comic Neue) and the system font of each other script.
When one is missing:

```bash
mimo fonts install arabic      # or: latin, cyrillic, greek, hebrew, devanagari, bengali, thai, han, japanese, korean
mimo fonts install all
```

The free Noto and Comic Neue fonts (SIL Open Font License) are downloaded into `fonts/`.

To use your own font for Latin text, put three files in `fonts/`: `custom-Light.ttf`, `custom-Regular.ttf` and
`custom-Bold.ttf`.

## Arabic, Hebrew, Hindi, Bengali, Thai

These scripts need text shaping (joined letters, right-to-left order). Pillow does it with two small libraries,
FriBiDi and Raqm. `mimo check` warns you when they are missing.

| system | install |
|---|---|
| macOS | `brew install fribidi` (Mimo finds it by itself) |
| Ubuntu, Debian | `sudo apt install libfribidi0 libraqm0` |
| Fedora | `sudo dnf install fribidi libraqm` |
| Windows | download `fribidi-0.dll` (for example from the MSYS2 `mingw-w64-x86_64-fribidi` package) and put it next to `python.exe` in `.venv\Scripts` |

## Writing for another language

- Anchor actions to words of *that* language: `"at": "dinero"`, not `"money"`.
- A word repeated before a scene starts needs its number: `"Un#2"` is the second "un".
- Spanish and French punctuation (`¿ ¡ « »`, the space before `? !`) are kept with their word in captions.
- Chinese and Japanese have no spaces: captions break at punctuation and between the words the voice reports.
- Text in the picture (`text`, `box`, `bubble`) is drawn with the font of its own script, so you can mix languages.
