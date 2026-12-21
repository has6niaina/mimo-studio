# Credits

The Mimo Studio code is under the MIT License (see `LICENSE`). The items below have their own licenses.

| item | author | license | where |
|---|---|---|---|
| Built-in characters, including the `whiskers` and `robo` pictures | Mimo Studio (drawn with code by `tools/make_sample_characters.py`) | MIT, like the code | `characters/` |
| "Interface Sounds" 1.0 sound effects | Kenney (kenney.nl) | CC0 1.0, public domain | `sounds/` (original license: `sounds/LICENSE-kenney.txt`) |
| Comic Neue font | Craig Rozynski and Hrant Papazian | SIL Open Font License 1.1 | downloaded into `fonts/` by `install.py` or `mimo fonts install latin` when needed; not in the repository |
| Noto Sans fonts | Google and contributors | SIL Open Font License 1.1 | downloaded into `fonts/` by `mimo fonts install <script>`; not in the repository |
| System fonts (Chalkboard SE, Comic Sans MS, Geeza Pro, Kohinoor ...) | Apple, Microsoft | system fonts | used where installed, never copied |
| Voices | Microsoft Edge TTS through the `edge-tts` package (LGPL-3.0) | free, unofficial service | installed by `pip` |
| Painted sets of the `cinema` theme | Pollinations (pollinations.ai), an online service | made on request, with its mark in the corner; see its terms | saved in `projects/<name>/backdrops/`; not in the repository |
| Claude Code, Higgsfield CLI | Anthropic (its own terms), Higgsfield (MIT) | optional | installed into `.tools/` when the user asks; not in the repository |
| Ollama and its models | their authors | their own licenses | optional, installed by the user |
| Music moods | Mimo Studio (synthesised by `mimo/music.py`) | MIT, like the code | `mimo/music.py` |
| Pillow, NumPy | their contributors | MIT-CMU (HPND), BSD | installed by `pip` |
| FFmpeg | the FFmpeg project | LGPL / GPL | installed separately |

Crediting Kenney is not required, but appreciated.
