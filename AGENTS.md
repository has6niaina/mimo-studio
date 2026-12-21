# Mimo Studio: instructions for AI coding agents

This file is read by Codex, Cursor, GitHub Copilot, Jules, Aider, Windsurf, Zed and other agents. `GEMINI.md`
(Gemini CLI) and `CLAUDE.md` (Claude Code) point here; Claude Code also uses [SKILL.md](SKILL.md). Every agent gets
the same rules, so the videos come out the same whichever model directs them.

Mimo Studio turns a `scene.json` into a vertical stick-figure explainer video (1080 × 1920 MP4, 30 fps, about
−16 LUFS) on this computer: drawing in Python, a free neural voice, captions, sound effects and ffmpeg.

## Setup

If `.venv` is missing, run `python3 install.py` (Windows: `python install.py`). Then use the command from the
environment: `.venv/bin/mimo` (Windows: `.venv\Scripts\mimo`). On macOS, add `/opt/homebrew/bin` to `PATH` if ffmpeg
is not found. Making the voice needs the internet; everything else is offline.

## Making a video

Before writing a scene file, run **`mimo guide`**: it prints the workflow, the directing rules and the whole
vocabulary (poses, actions, objects, characters, decors, effects, languages), generated from the code. Use only
those names. Then:

1. **Frame it**: topic, length (30 to 45 s by default), theme, video language. Talk to the user in their own
   language; make the video in the language they ask for, else the language they write in.
2. **Script and storyboard**: show them and wait for the user's approval before rendering.
3. **Write `projects/<name>/scene.json`** with English keys, starting from an example in `examples/`. Anchor every
   action to a spoken word (`"at": "word"`).
4. **`mimo check <name>`** and fix every error (they include "did you mean" suggestions).
5. **`mimo sheet <name>`**, open `projects/<name>/review/sheet-<theme>.jpg` and really look at it: overlaps, text
   cut off or hidden, actions too early or late, an empty screen. Fix and repeat; `mimo frame <name> 4.2` for detail.
6. **`mimo render <name>`**, then check the file with `ffprobe` (1080 × 1920, h264 + aac).
7. **Deliver** the path of the MP4. Say what you checked: you saw still frames, you did not watch it at real speed
   or hear it.

Characters: `mimo characters` lists the cast; `mimo character new <name> --base lina`, edit
`characters/<name>/character.json` (see [docs/characters.md](docs/characters.md)), then `mimo character sheet
<name>` and look at it before using the character.

Full references: [docs/scene-format.md](docs/scene-format.md), [docs/characters.md](docs/characters.md),
[docs/languages.md](docs/languages.md) and the JSON Schema [docs/scene.schema.json](docs/scene.schema.json).

## Boundaries

- Never publish a video or post anything on the user's behalf.
- The voice uses Microsoft Edge's free text-to-speech service, which is not an official API: mention it for a
  monetised channel.
- Keep the user's projects in `projects/` (not tracked by git).

## Working on the code

- Python 3.9+, `from __future__ import annotations`; the engine is in `mimo/`.
- Format and lint with `ruff format . && ruff check .` (line length 120); test with `python -m pytest`.
- Code, comments, docs and commit messages in English; readable names and short docstrings.
- The chat studio: `mimo/director.py` (conversation), `mimo/brains.py` (AIs), `mimo/repair.py` (mends scene files),
  `mimo/backdrops.py` and `mimo/painters.py` (painted sets), `mimo/casting.py` (voices), `mimo/uploads.py` (the user's
  pictures), `mimo/capcut.py` (export), `mimo/access.py` (code for other devices), `mimo/chat.html` (page). It must
  never store a password, reuse another program's credentials, or spend the user's credits without an explicit choice.
- The vocabulary lives in the code (`mimo/poses.py`, `mimo/props.py`, `mimo/schema.py` ...): `mimo guide`, the MCP
  server, the web studio and `docs/scene.schema.json` are built from it. After changing it, run
  `mimo schema -o docs/scene.schema.json`.
