# The scene file format

A video is a folder with one `scene.json` file. Mimo reads it, synthesises the narration, draws every frame and
writes an MP4 next to it (1080 × 1920, 30 fps, about −16 LUFS).

```bash
mimo check  projects/my-video   # finds mistakes, with "did you mean" suggestions
mimo sheet  projects/my-video   # one picture per second -> review/sheet-<theme>.jpg
mimo frame  projects/my-video 4.2
mimo render projects/my-video
```

The voice is only synthesised again when the text, voice or rate changes, so checks and sheets are fast.

## Overview

```json
{
  "title": "The 1% rule",
  "language": "en",
  "voice": "male",
  "rate": "+0%",
  "theme": "pop",
  "output": "one-percent-rule.mp4",
  "music": {"file": "music.mp3", "volume": 0.12},
  "captions": {"y": 1470, "size": 52, "highlight": true, "max_width": 940},
  "end_silence": 0.4,
  "scenes": [
    {"start": 0, "decor": "city", "ground": 1250, "camera": {}, "actors": {}, "objects": {}, "actions": []}
  ]
}
```

| key | meaning | default |
|---|---|---|
| `text` | the narration, read by the voice and shown as captions (required) | |
| `language` | `en`, `fr`, `es`, `pt`, `de`, `ar`, `hi`, `zh`, `ja` ... (see [languages.md](languages.md)) | from the voice, else `config.json` |
| `voice` | an Edge TTS voice (`"es-MX-JorgeNeural"`), or `"male"` / `"female"` for the language default | `"male"` |
| `rate` | speaking speed, `"+10%"` is faster | `"+0%"` |
| `theme` | `chalk`, `ink`, `pop` or `cave` | `config.json` |
| `output` | file name of the video | folder name + `.mp4` |
| `music` | optional background music, looped and faded out; path relative to the scene file | none |
| `captions` | `y` (baseline), `size`, `highlight` (colour the spoken word), `enabled`, `max_width` (pixels per line) | as shown |
| `end_silence` | seconds kept after the last word | `0.4` |
| `transition_sound` | sound played at every scene change | none |
| `title`, `notes` | free text for you; not used by the renderer | |

## Time anchors

`start` (scenes) and `at` (actions) say *when*. Use a spoken word, so picture and voice stay in sync whatever the
voice speed:

| anchor | when |
|---|---|
| `"money"` | the first "money" spoken in this scene |
| `"money#2"` | the second one |
| `"money+0.3"`, `"money-0.2"` | shifted by seconds |
| `"end:money"` | when that word finishes |
| `"end"` | the end of the narration |
| `2.5` | a number of seconds from the start of the video |

Matching ignores case, accents and punctuation; a part of a word also matches (`"thirty"` finds `"thirty-seven"`).
Scene starts are searched after the previous scene start, and actions after their scene start.

## Coordinates

The screen is 1080 × 1920; x goes right and y goes down. The ground is at y = 1250 unless the scene sets
`"ground"` (or `"ground": false` for no ground line). Keep important things above y = 1450: captions sit there and
TikTok, Reels and Shorts draw their buttons over the bottom of the screen.

## Themes and decors

| theme | look |
|---|---|
| `chalk` | white chalk figure on a black board, spoken word highlighted in yellow |
| `ink` | minimal black ink on white paper, red accent, big expressive head, quiet grey captions |
| `pop` | flat colour illustration; figure with a red beanie and a yellow T-shirt (default) |
| `cave` | textured cave wall, stalactites, animated campfire; caveman in a leopard tunic |

The `pop` theme has a decor per scene: `"decor": "office"`.

| decor | what you see |
|---|---|
| `mountains` (default) | sky with sun rays, mountains, grassy cliff |
| `city` | buildings with lit windows, pavement and road |
| `office` | beige wall, big window on the city, whiteboard, bookshelf, parquet floor |
| `bedroom` | pastel blue walls, poster, window, bed, rug |
| `beach` | sun, sea with waves, palm tree, sand |
| `night` | starry sky, moon, hills; lines turn light |
| `studio` | plain warm background, good for charts and numbers |

Other themes ignore `decor`, so one file renders in every theme: `mimo render my-video --theme chalk` writes
`my-video-chalk.mp4`. The old codes `a1`, `b1`, `a2`, `a3` still work.

## Actors

```json
"actors": {"mimo": {"x": 380, "facing": 1, "pose": "neutral", "size": 150, "ground": 1250, "hidden": false}}
```

`facing` is `1` (right) or `-1` (left). Poses (`mimo poses`):

`neutral`, `happy`, `sad`, `tired`, `shrug`, `think`, `point`, `point_up`, `victory`, `push`, `carry`,
`hands_on_hips`, `facepalm`, `surprised`, `scared`, `crouch`, `sit`, `leap`, `hello`.

A custom pose starts from one of them and changes joint angles (radians):

```json
{"base": "sad", "a1": 1.2, "e1": 0.4, "mouth": 0.5, "eyes": "wide"}
```

`a1`/`a2` shoulders, `e1`/`e2` elbows, `h1`/`h2` hips, `k1`/`k2` knees (1 = near side, 2 = far side), `lean`,
`look` (−1 down … 1 up), `mouth` (−1 sad … 1 big smile), `eyes` (`dot`, `wide`, `closed`), `squash`.

| `do` | parameters |
|---|---|
| `walk`, `run` | `to` (x) or `path` (name of a `chart`, `mountain` or `line` object), `reverse`, `duration`, `speed`, `backwards`, `smooth`, `ground` |
| `pose` | `pose`, `duration`, `hold` (go back to the previous pose after n seconds) |
| `hop`, `jump` | `to` [x, ground], `height`, `duration` |
| `reach` | `target` [x, y] or an object name, `arm` 1 or 2, `hold` |
| `wave`, `talk`, `shake` | `duration`, `strength` (shake) |
| `face` | `facing` 1 or -1 |
| `look` | `value` (−1 down … 1 up) |
| `show`, `hide` | |

## Objects

```json
"objects": {"chart": {"type": "chart", "x": 200, "y": 1250, "shape": "exp", "w": 620, "h": 560}}
```

Every object has `x`, `y`, and optionally `angle` (degrees), `scale` and `front` (`true` draws it in front of the
actors). Types and their own parameters (`mimo objects`):

| type | parameters |
|---|---|
| `text` | `text`, `size`, `color` |
| `box` | `w`, `h`, `text`, `size` |
| `bubble` | `text`, `size`, `color` (speech bubble) |
| `arrow` | `length`, `curve`, `color` |
| `circle` | `r`, `color` |
| `coin`, `banknote` | `r` / `w`, `symbol` (defaults to the language currency: $, €, ₹ ...) |
| `heart`, `star`, `check`, `cross` | `size` or `r`, `color` |
| `bulb` | `size`, `lit` |
| `cloud` | `w`, `color` |
| `clock` | `r`, `speed` (animated hands) |
| `flag` | `h`, `w`, `color` (animated) |
| `phone`, `door` | `w`, `h` |
| `mountain` | `w`, `h` (walkable path) |
| `stairs` | `steps`, `width`, `height` |
| `chart` | `w`, `h`, `shape` (`exp`, `decay`, `line`), `k`, `color` (walkable path) |
| `sun`, `tree`, `house`, `target`, `ground` | size: `r`, `h`, `w` |
| `battery` | `level` (0 … 1), `w` |
| `line` | `points` [[x, y], ...] relative to the object, `closed`, `thickness`, `color` (walkable path) |

Colours: `ink` (main line colour of the theme), `dim`, `accent`, `red`, `green`.

| `do` | parameters |
|---|---|
| `appear` | drawn stroke by stroke, `duration` |
| `pop` | appears with a bounce (sound) |
| `drop` | falls from above (sound), `height` |
| `move` | `to` [x, y], `arc` (pixels of curve), `angle` |
| `rotate`, `scale` | `angle` / `scale` |
| `shake` | `strength` |
| `vanish`, `erase` | shrink away / un-draw |
| `count` | `from`, `to`, `format` (`"x{:.0f}"`, `"{:.2f} %"`), `decimal_comma`: a number that counts |
| `text`, `color` | change the text / colour |
| `attach`, `detach` | `actor`, `limb` (`hand1`, `hand2`, `head`, `foot1` ...), `offset` [x, y]: the object follows the limb |
| `show`, `hide` | |

## Camera

In a scene: `"camera": {"zoom": 1.25, "center": [430, 1000]}`. As an action:

```json
{"at": "money", "who": "camera", "do": "zoom", "zoom": 1.1, "center": [600, 920], "duration": 0.6}
{"at": "crash", "who": "camera", "do": "shake", "strength": 14}
```

## Sound effects

`pop`, `drop`, `hop`, `jump`, `vanish`, `count` and `shake` play a sound automatically. Any action can set its own:

```json
{"at": "win", "who": "star", "do": "pop", "sound": "confirmation_002.ogg", "volume": 0.5, "sound_at": 0}
```

`sound_at` is 0 for the start of the action and 1 for its end; `"sound": "none"` mutes an automatic sound. Files are
looked up in the project folder, then in `sounds/` (100 free Kenney interface sounds).

## Older files

Files written for Mimo Studio 0.1, with French keys (`texte`, `acteurs`, `fait`, `debut`...) and French names
(`content`, `piece`, `montagne`...), still render. `mimo upgrade my-video` rewrites one with English keys and keeps a
`.bak` copy.
