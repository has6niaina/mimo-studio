---
name: mimo-studio
description: Makes vertical 9:16 stick-figure explainer videos for TikTok, Reels and Shorts, free and local, with Mimo Studio - neural voice in 25+ languages (English, Spanish, French, Portuguese, Arabic, Hindi, Chinese ...), word-by-word captions, sound effects, 6 themes (cinema with painted sets, stroll with scrolling places, pop colour with decors, chalk, ink, cave) and a cast of characters, including your own drawn or picture characters. Use when someone asks for a stick-figure, stickman or "Mimo" video, or a short explainer video, about a topic, a text or a script.
---

# Mimo Studio

Mimo turns a `scene.json` into a 1080 × 1920 MP4 at 30 fps and about −16 LUFS. Everything runs locally: drawing in
Python (Pillow), voice from Edge TTS, encoding with ffmpeg.

Run commands from this skill's folder (the one containing this file). If `.venv` is missing, run
`python3 install.py` first.

```bash
.venv/bin/mimo check  projects/<topic>          # validate, resolve every word anchor
.venv/bin/mimo sheet  projects/<topic>          # contact sheet -> projects/<topic>/review/sheet-<theme>.jpg
.venv/bin/mimo frame  projects/<topic> 4.2      # one frame
.venv/bin/mimo render projects/<topic>          # final video
```

On Windows the command is `.venv\Scripts\mimo`. On macOS, add `/opt/homebrew/bin` to `PATH` if ffmpeg is not found.

Run `.venv/bin/mimo guide` once before writing a scene file: it lists every pose, action, object, character, decor
and effect, generated from the code. Full format reference: [docs/scene-format.md](docs/scene-format.md). Languages and voices:
[docs/languages.md](docs/languages.md). Examples: [examples/](examples/) (the same video in English, French and
Spanish, and a 41-second French video with one decor per scene).

## Making a video

1. **Frame it.** Topic, length (30 to 45 s by default), theme (from `config.json` otherwise) and video language. Talk
   to the user in their own language; make the video in the language they ask for, else the language they write in.
2. **Script.** Short spoken sentences. A strong hook in the first 3 seconds, one idea per sentence, an ending that
   calls to action. About 2.5 words per second (fewer for Chinese or Japanese characters).
3. **Storyboard.** For each scene: the word that starts it, its decor (pop theme), what Mimo does, which objects
   appear and on which word. Every spoken idea should be visible.
4. **Approval.** Show the script and storyboard and wait for a yes before rendering.
5. **Write `projects/<topic>/scene.json`** with English keys, starting from an example. Set `"language"`. Anchor every
   action to a spoken word (`"at": "word"`) in the video's language: that is what keeps picture and voice in sync.
6. **Check.** Run `mimo check` and fix every error (they include "did you mean" suggestions).
7. **Contact sheet.** Run `mimo sheet`, open the image and really look at it: overlapping objects, text cut off or
   hidden behind Mimo, actions too early or late, an empty screen for too long. Fix and repeat. Use `mimo frame` for
   a precise doubt.
8. **Render**, then verify:
   - `ffprobe`: 1080 × 1920, h264 + aac;
   - `ffmpeg -i video.mp4 -af ebur128 -f null -`: about −16 LUFS;
   - a contact sheet of the encoded file (`fps=2,scale=120:-1,tile=...`), opened and looked at.
9. **Deliver** the video, and offer a `publication.md` (titles, description, hashtags, pinned comment) in the video's
   language.

## Staging rules

- Keep captions readable: nothing important below y = 1450 (TikTok buttons).
- No more than 2 or 3 new objects at once; remove what is no longer needed (`vanish`, `erase`).
- A character who arrives walks in from the edge of the screen instead of popping up.
- Text on an object must fit on it (reduce `size` rather than overflow).
- In the pop theme, change decor when the idea changes; `studio` (plain background) suits charts and numbers.
- Write "x" rather than "×", and draw an `arrow` object rather than typing "→": handwriting fonts lack these signs.
- Arabic, Hebrew and Indic scripts need FriBiDi; `mimo check` warns when it is missing.
- Set `"speaker"` to the narrating actor so its mouth follows the voice (or `"speaks": true` on the actor who is
  quoted in a scene).
- Cast the story: `mimo characters` lists who can play (`zak`, `mimo`, `rubi`, `teo`, `lina`, `max`, `clara`,
  `nana`, `noa` ...). Give each role a `"character"` and keep the same character for the same person in every scene.
- When the user describes or brings their own character, create it (`mimo character new <name> --base lina`), fill
  `character.json` from [docs/characters.md](docs/characters.md), and check `mimo character sheet <name>` before
  using it. Pictures they provide go next to `character.json` under `images`; read each picture first.
- Make Mimo act what is said: an `emote` (`idea`, `?`, `!`, `heart`) on the key word, `celebrate` for a win, `fall`
  then `get_up` for a setback, `dance` for joy, `nod` or `headshake` for yes and no.
- Use effects sparingly, for the moments that matter: one `fx` burst, a camera `punch` or a `transition` per scene
  at most. `examples/showcase-en` shows them all.

## Honesty

- Tell the user what you checked: you see still frames; you did not watch the video at real speed or hear the sound.
- Edge TTS is free but goes through an unofficial Microsoft service: mention it for a monetised channel.
- Never publish a video on the user's behalf.
