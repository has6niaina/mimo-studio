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
  "speaker": "mimo",
  "transition": "fade",
  "characters": {},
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
| `theme` | `cinema`, `stroll`, `chalk`, `ink`, `pop` or `cave` | `config.json` |
| `output` | file name of the video | folder name + `.mp4` |
| `music` | `{"mood": "suspense"}` (or `calm`, `happy`, `epic`: made by Mimo), or `{"file": "music.mp3"}` relative to the scene file, looped and faded out; `volume` is optional | none |
| `captions` | `y` (baseline), `size`, `highlight` (colour the spoken word), `enabled`, `max_width` (pixels per line) | as shown |
| `end_silence` | seconds kept after the last word | `0.4` |
| `transition_sound` | sound played at every scene change | none |
| `character` | who plays the actors that have no `character` of their own | `config.json` (`zak`) |
| `speaker` | the actor whose mouth moves with the narration (lip sync) | none |
| `transition` | default transition between scenes (see [Scene transitions](#scene-transitions)) | `"cut"` |
| `characters` | characters written inside the scene file (see [characters.md](characters.md)) | none |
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

## Dialogue

Instead of `text`, a scene file can have a `dialogue`: who says what, in order. Every actor speaks with the voice of
its character, and only its mouth moves; `narrator` is the voice of the file (`voice`).

```json
"dialogue": [
  {"who": "nana", "text": "Dinner is ready!"},
  {"who": "narrator", "text": "Nobody moved."}
]
```

Anchors work as usual: they look for the word in all the lines.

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
| `cinema` | painted sets with light, fog and film grain |
| `stroll` | flat drawn places that scroll past while the characters walk |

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

In the `cinema` theme, a scene can have a `backdrop`: a sentence in English that describes an empty place, painted by
a free online service and kept in `backdrops/`, or the file name of your own picture. Without it, or offline, the
`decor` is used in the dark.

### The stroll theme

The characters walk on the spot and the place moves: the far layers slowly, the near ones faster. A scene can have:

| key | values | meaning |
|---|---|---|
| `decor` | `street`, `station`, `forest`, `seaside`, `hall` | the place; a tram, a train or a boat passes by |
| `travel` | `walk`, `run`, `still` | how the characters move; by default they walk, unless an action needs their legs |
| `light` | `cool`, `warm`, `night` | the colours; the next scenes keep them |
| `shot` | `wide`, `close` | `close` shows the first actor and what it holds, in front of a plain background |

```json
{"at": "sun", "who": "fx", "do": "light", "light": "warm"}
```

changes the light on a word, like a wash of watercolour. When two scenes follow each other in the same place, the walk
goes on where it was. Poses keep the face and the arms; the legs walk. What stands on the floor (an object lower than
y = 1100) moves away with it. The poses `phone` and `phone_worried` and the effect `alerts` (notifications that pop up
around a hand) work in every theme.

Every theme accepts every decor and draws the closest one it has. Other themes ignore `backdrop`, `travel`, `light` and
`shot`, so one file renders in every theme: `mimo render my-video --theme chalk` writes
`my-video-chalk.mp4`. The old codes `a1`, `b1`, `a2`, `a3` still work.

## Actors

```json
"actors": {"mimo": {"x": 380, "facing": 1, "pose": "neutral", "size": 150, "ground": 1250, "hidden": false}}
```

`character` picks who plays the actor: `zak`, `lina`, `max`, `nana`, `noa` ..., or your own (see
**[characters.md](characters.md)**); without it, the default character plays the actor. `facing` is `1` (right) or `-1`
(left). Actors are alive on their own: they breathe, blink every few seconds, and the
`speaker` moves its mouth with the voice. `"idle": false` stops the breathing, `"blink": false` the blinking, and
`"speaks": true` / `false` overrides lip sync for one actor.

Poses (`mimo poses`):

`neutral`, `happy`, `sad`, `tired`, `shrug`, `think`, `point`, `point_up`, `victory`, `push`, `carry`,
`hands_on_hips`, `facepalm`, `surprised`, `scared`, `panic`, `crouch`, `sit`, `leap`, `hello`, `angry`, `laugh`, `cry`,
`present`, `arms_crossed`, `kneel`.

A custom pose starts from one of them and changes joint angles (radians):

```json
{"base": "sad", "a1": 1.2, "e1": 0.4, "mouth": 0.5, "eyes": "wide"}
```

`a1`/`a2` shoulders, `e1`/`e2` elbows, `h1`/`h2` hips, `k1`/`k2` knees (1 = near side, 2 = far side), `lean`,
`look` (−1 down … 1 up), `mouth` (−1 sad … 1 big smile), `open` (0 closed … 1 wide open), `brow` (−1 angry …
1 worried), `turn` (head turned, −1 … 1), `tears` (0 … 1), `eyes` (`dot`, `wide`, `closed`), `squash`,
`hand1` and `hand2` (`relaxed`, `open`, `point`, `fist`, for characters with fingers).

| `do` | parameters |
|---|---|
| `walk`, `run` | `to` (x) or `path` (name of a `chart`, `mountain` or `line` object), `reverse`, `duration`, `speed`, `backwards`, `smooth`, `ground` |
| `pose` | `pose`, `duration`, `hold` (go back to the previous pose after n seconds) |
| `hop`, `jump` | `to` x or [x, ground], `height`, `duration` |
| `reach` | `target` [x, y] or an object name, `arm` 1 or 2, `hold` |
| `wave`, `talk`, `shake` | `duration`, `strength` (shake) |
| `face` | `facing` 1 or -1 |
| `look` | `value` (−1 down … 1 up) |
| `emote` | `emote` (see below), `duration`: a symbol pops up above the head |
| `nod`, `headshake` | `count`, `duration` |
| `dance` | `duration`, `speed` |
| `celebrate` | a victory jump with confetti, `height` |
| `fall` | `direction` (`back` or `forward`), `duration`; lands with dust |
| `get_up` | stands up again after a `fall` |
| `bow` | `duration` |
| `show`, `hide` | |

Emotes: `!`, `?`, `heart`, `idea`, `sweat`, `anger`, `zzz`, `music`, `dizzy`.

Every timed action accepts `"ease"`: `smooth` (default), `linear`, `in`, `out`, `back` (overshoots), `elastic`
(springs) or `bounce` (bounces at the end).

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

Colours: `ink` (main line colour of the theme), `dim`, `accent`, `red`, `green`, `blue`.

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
| `follow` | `path` (a `chart`, `mountain` or `line` object), `duration` or `speed`, `reverse`: travels along it |
| `pulse` | `count`, `strength`: beats bigger and back |
| `spin` | `turns` |
| `wiggle` | `strength` (degrees) |
| `float` | `strength`, `speed` (seconds per cycle): drifts up and down until the scene ends |
| `bounce` | `count`, `height` |
| `show`, `hide` | |

## Effects

Particle bursts use the reserved name `fx`:

```json
{"at": "free", "who": "fx", "do": "confetti", "actor": "mimo"}
{"at": "rich", "who": "fx", "do": "money", "x": 540, "y": 600, "count": 30, "duration": 2}
```

Kinds: `confetti`, `sparkles`, `dust`, `hearts`, `coins`, `money`, `dizzy`. With `actor` they start above the actor's
head, otherwise at `x`, `y`. Landings after `hop`, `jump` and `fall` raise dust automatically, and `celebrate` throws
confetti.

## Scene transitions

```json
{"start": "Later", "transition": "circle", ...}
{"start": "Later", "transition": {"type": "slide", "duration": 0.6}, ...}
```

`cut` (default), `fade`, `wipe`, `slide`, `zoom`, `circle`. A top-level `"transition"` sets the default for every
scene; the default duration is 0.45 s.

## Camera

In a scene: `"camera": {"zoom": 1.25, "center": [430, 1000]}`. As an action:

```json
{"at": "money", "who": "camera", "do": "zoom", "zoom": 1.1, "center": [600, 920], "duration": 0.6}
{"at": "crash", "who": "camera", "do": "shake", "strength": 14}
{"at": "go", "who": "camera", "do": "follow", "target": "mimo", "zoom": 1.3, "offset": [0, 0], "blend": 0.6}
{"at": "wow", "who": "camera", "do": "punch", "strength": 0.12}
```

`follow` keeps the actor in frame until the scene ends (or for `duration`); `punch` is a quick zoom bump.

## Sound effects

`pop`, `drop`, `hop`, `jump`, `vanish`, `count`, `shake`, `celebrate`, `fall`, the `!`, `?`, `idea` and `heart`
emotes, and the `confetti`, `sparkles`, `coins` and `hearts` effects play a sound automatically. Any action can set its own:

```json
{"at": "win", "who": "star", "do": "pop", "sound": "confirmation_002.ogg", "volume": 0.5, "sound_at": 0}
```

`sound_at` is 0 for the start of the action and 1 for its end; `"sound": "none"` mutes an automatic sound. Files are
looked up in the project folder, then in `sounds/` (100 free Kenney interface sounds).

## Older files

Files written for Mimo Studio 0.1, with French keys (`texte`, `acteurs`, `fait`, `debut`...) and French names
(`content`, `piece`, `montagne`...), still render. `mimo upgrade my-video` rewrites one with English keys and keeps a
`.bak` copy.
