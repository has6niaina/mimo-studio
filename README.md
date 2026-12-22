# Mimo Studio

**[See it in action: has6niaina.github.io/mimo-studio](https://has6niaina.github.io/mimo-studio/)**

**Free stick-figure explainer videos for TikTok, Reels and Shorts, made on your own computer.**

You write a short script and a `scene.json` that says what happens on which word. Mimo draws the animation, reads
the text with a free neural voice, adds word-by-word captions and sound effects, and writes a vertical MP4
(1080 × 1920, 30 fps, loudness ready for phones). No account, no subscription, no upload.

![The same scene in five of the themes](docs/images/themes.jpg)

![The five places of the stroll theme, in three lights](docs/images/stroll.jpg)

- **Just chat**: `mimo studio` opens a chat in your browser. Pick your characters, tell your idea, get the video, ask
  for changes. Use your own Claude plan, Gemini, a local AI, or a free one without an account.
- **6 themes**: `cinema` (painted sets, light and fog), `stroll` (places that scroll past while they walk), `pop` (flat colour, 7 decors), `chalk` (black board), `ink`
  (minimal paper), `cave` (prehistoric).
- **25+ languages with default voices**, and every one of the 300+ Edge TTS voices: English, Spanish, French,
  Portuguese, German, Arabic, Hindi, Chinese, Japanese, Russian ... Captions follow each language's rules,
  including right-to-left scripts.
- **Expressive characters**: hand-drawn doodles with signs for each emotion, brows, cheeks, tears, an open mouth that follows the
  voice (lip sync), automatic blinking and breathing.
- **Rich animation**: 30 poses and custom ones; walk, run, jump, dance, celebrate, fall and get up, nod, bow, wave,
  reach for objects, carry them, walk along a chart or up a mountain; emotes (`!`, `?`, idea, heart, zzz ...) and
  easings (back, elastic, bounce ...).
- **27 animated objects** with effects (pulse, spin, wiggle, float, bounce, follow a path): charts, coins,
  counters, speech bubbles, clocks, flags, stairs ...
- **Your own characters**: a cast of 14 ready to use, characters described in a few lines of JSON (hair, hats,
  outfits, glasses, skin, proportions), or drawn by you as pictures, from a single head to a full cut-out puppet.
  Every pose and move works with every character.
- **Effects and camera**: confetti, sparkles, money, hearts, dust; camera zoom, shake, punch and follow; scene
  transitions (fade, wipe, slide, zoom, circle).
- **Synchronised to the voice**: every action is anchored to a spoken word, so timing stays right when the voice
  changes.
- **Works with any AI**: Claude, ChatGPT, Gemini, Mistral, DeepSeek or a local model writes the scene file, and
  Mimo Studio renders it the same way. It comes with a browser studio, an MCP server, instructions for coding
  agents, and the `mimo` command in any terminal.

![Lip sync, emotes, a fall, confetti and a dance from examples/showcase-en](docs/images/showcase.jpg)

![The same video in English, French and Spanish](docs/images/languages.jpg)

## Install

You need **Python 3.9 or newer**, **ffmpeg** and **git**.

### macOS

```bash
brew install python ffmpeg git          # Homebrew: https://brew.sh
git clone https://github.com/has6niaina/mimo-studio.git
cd mimo-studio
python3 install.py
```

### Windows

In PowerShell:

```powershell
winget install Python.Python.3.12 Gyan.FFmpeg Git.Git
# close and reopen PowerShell, then:
git clone https://github.com/has6niaina/mimo-studio.git
cd mimo-studio
python install.py
```

### Linux (Ubuntu, Debian)

```bash
sudo apt install python3 python3-venv ffmpeg git
git clone https://github.com/has6niaina/mimo-studio.git
cd mimo-studio
python3 install.py
```

`install.py` creates a private Python environment in `.venv`, installs the `mimo` command into it, downloads a free
handwriting font if needed, and links the folder as a Claude Code skill (`--no-skill` to skip that). Nothing else on
your computer is changed.

For Arabic, Hebrew, Hindi, Bengali or Thai captions, also install FriBiDi: see [docs/languages.md](docs/languages.md).

## Make your first video

The easy way is the chat:

```bash
.venv/bin/mimo studio            # Windows: .venv\Scripts\mimo studio
```

![The chat studio](docs/images/chat.jpg)

Choose the characters, write "a funny story about a doctor who is afraid of blood", and the video comes back in the
conversation. How to connect an AI, what is free and what leaves your computer:
**[docs/chat-studio.md](docs/chat-studio.md)**.

The rest of this page is for the command line. Activate the environment once per terminal:

```bash
source .venv/bin/activate        # Windows: .venv\Scripts\activate
```

Render an example:

```bash
mimo render examples/one-percent-rule-en
```

Start your own:

```bash
mimo new my-video --language es   # creates projects/my-video/scene.json
mimo check my-video               # finds mistakes before rendering
mimo sheet my-video               # one picture per second, to review quickly
mimo render my-video              # projects/my-video/my-video.mp4
```

A minimal `scene.json`:

```json
{
  "language": "en",
  "theme": "pop",
  "text": "Hello! This is my first video. Watch the coin!",
  "scenes": [
    {
      "start": 0,
      "decor": "city",
      "actors": {"mimo": {"x": 300}},
      "objects": {"coin": {"type": "coin", "x": 720, "y": 900}},
      "actions": [
        {"at": "Hello", "who": "mimo", "do": "wave"},
        {"at": "Watch", "who": "mimo", "do": "walk", "to": 480},
        {"at": "coin", "who": "coin", "do": "drop"},
        {"at": "end:coin", "who": "mimo", "do": "pose", "pose": "surprised"}
      ]
    }
  ]
}
```

The full reference is in **[docs/scene-format.md](docs/scene-format.md)**. Bigger examples:

| example | language | theme | length |
|---|---|---|---|
| [one-percent-rule-en](examples/one-percent-rule-en/scene.json) | English | chalk | 17 s |
| [one-percent-rule-fr](examples/one-percent-rule-fr/scene.json) | French | chalk | 21 s |
| [one-percent-rule-es](examples/one-percent-rule-es/scene.json) | Spanish | chalk | 22 s |
| [characters-en](examples/characters-en/scene.json) | English | pop: most of the cast | 22 s |
| [showcase-en](examples/showcase-en/scene.json) | English | pop: lip sync, emotes, dance, fall, effects, transitions | 20 s |
| [millionaire-before-30-fr](examples/millionaire-before-30-fr/scene.json) | French | pop, one decor per scene | 41 s |

## Your own characters

![The built-in cast](docs/images/characters.jpg)

```json
"actors": {"lina": {"character": "lina", "x": 300}, "teo": {"character": "teo", "x": 760, "facing": -1}}
```

```bash
mimo characters                       # the cast
mimo character new zoe --base lina    # characters/zoe/character.json: hair, outfit, colours, proportions
mimo character sheet zoe              # Zoe in every pose and move, on one picture
```

Characters can also be made of your own PNG pictures: a head for each expression (blink, talk, happy, sad,
surprised) and, if you like, every body part. See **[docs/characters.md](docs/characters.md)**.

## With any AI assistant

Ask, in any language:

> Make a Mimo video about the 50/30/20 budget rule, in Spanish, 40 seconds.

The assistant writes the script, a storyboard and the scene file. Mimo Studio checks it, shows a contact sheet and
renders it. Every assistant gets the same guide, generated from the code, and the same error messages.

- **Coding agents** (Claude Code, Codex CLI, Gemini CLI, Cursor, Copilot, Aider ...): open this folder and ask. They
  read [SKILL.md](SKILL.md), [AGENTS.md](AGENTS.md) or [GEMINI.md](GEMINI.md).
- **Apps with MCP** (Claude Desktop, Gemini CLI, Cursor, VS Code, LM Studio ...): `mimo mcp --config <app>` prints
  the configuration. The assistant can then save, check, preview and render by itself.
- **Any chat assistant** (ChatGPT, Gemini, Claude, Mistral, DeepSeek ...): *Expert mode* in `mimo studio`. It writes the prompt for you, takes the assistant's answer, shows its mistakes with a ready-made fix
  request, previews and renders.

![Mimo Studio in the browser](docs/images/studio.jpg)

Step by step: **[docs/ai-assistants.md](docs/ai-assistants.md)**.

## Commands

| command | what it does |
|---|---|
| `mimo render <project> [--theme pop]` | the final MP4 |
| `mimo sheet <project> [--step 0.5]` | contact sheet in `review/` |
| `mimo frame <project> <seconds>` | one PNG frame |
| `mimo check <project> [--no-voice]` | validates the file and every word anchor |
| `mimo new <name> [--language es] [--theme ink]` | a new project from a template |
| `mimo upgrade <project>` | rewrites an older French-key file with English keys |
| `mimo languages` / `mimo voices es` | languages and voices |
| `mimo themes` / `mimo poses` / `mimo objects` | what you can use in a scene |
| `mimo characters` | the characters you can use |
| `mimo character new\|sheet\|check <name>` | create a character, picture it in every move, check it |
| `mimo fonts [install arabic]` | fonts per script |
| `mimo studio` | the chat studio in your browser |
| `mimo prompt "<topic>" [--language fr] [--copy]` | a prompt for any chat assistant |
| `mimo import [file] [--clipboard]` | saves the assistant's answer as a project and lists its mistakes |
| `mimo mcp [--config <app>]` | the MCP server for AI apps, or its configuration |
| `mimo guide` / `mimo schema` | the rules and vocabulary for assistants / the JSON Schema of the scene file |

`<project>` is a `scene.json`, its folder, or a folder name inside `projects/`. Defaults (`theme`, `language`, `character`) are
in `config.json`.

## Project layout

```text
mimo/            the engine (Python package)
characters/      the built-in cast (character.json and pictures)
examples/        ready-to-render scene files
projects/        your videos (not tracked by git)
sounds/          100 free sound effects (Kenney, CC0)
fonts/           downloaded or custom fonts (not tracked)
docs/            scene format, characters, languages, AI assistants, JSON Schema
tests/           automated tests:  python -m pytest
SKILL.md         instructions for Claude Code
AGENTS.md        instructions for other coding agents (GEMINI.md and CLAUDE.md point to it)
tools/           scripts that draw the sample picture characters
install.py       installer for macOS, Windows and Linux
```

## Good to know

- The voice comes from Microsoft Edge's free text-to-speech service through the
  [edge-tts](https://github.com/rany2/edge-tts) package. It is not an official API and could change or stop. It needs
  an internet connection; everything else works offline.
- Rendering takes about 3 to 4 seconds of computer time per second of video.

## Development

```bash
pip install -e ".[dev]"
ruff format . && ruff check .
python -m pytest
```

## License

The code is under the [MIT License](LICENSE). Sounds, fonts and libraries have their own licenses, listed in
[CREDITS.md](CREDITS.md).
