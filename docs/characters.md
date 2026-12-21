# Characters

A character changes how an actor **looks**, never how it **moves**. Every character shares the same skeleton, so
every pose, action, emote, effect and lip sync works with every character: the built-in ones, the ones you describe
in a few lines of JSON, and the ones you draw yourself as pictures.

![The built-in cast](images/characters.jpg)

## Use a character

Give an actor a `character`:

```json
"actors": {
  "lina": {"character": "lina", "x": 300},
  "boss": {"character": "max", "x": 780, "facing": -1}
}
```

An actor without a `character` is played by the default one, `zak`. To change it, set `"character"` at the top of
the scene file (for one video) or in `config.json` (for all of them). An actor's `size` overrides the character's height, which is
150 × the character's own `size` by default.

```bash
mimo characters                 # list the cast
mimo character sheet teo        # a picture of teo in every pose and move
```

## The built-in cast

Everybody is a doodle: a big round head, a small body, thin limbs that end in loops, and signs around the head that
show the emotion (bolts for anger, rays for joy, swirls for doubt ...).

| name | who | voice |
|---|---|---|
| `mimo`, `rubi`, `teo`, `violet` | round heads with a body coloured in yellow, red, teal or purple | young man, woman, man, girl |
| `zak` | black and white, messy hair; the default character | man |
| `lina` | a student with a braid | young woman |
| `kofi` | a runner with curly hair and brown skin | young man |
| `max`, `clara` | office people in a jacket, drawn with a thick pen | man, woman |
| `ines` | long straight hair and a plain dress | woman |
| `nana`, `tycoon` | a grandmother with a bun and glasses, an old man with a top hat and a mustache | old |
| `noa`, `maya` | little explorers with a backpack; wild curls, or a sun hat | child |

## Make your own

```bash
mimo character new zoe --base lina    # creates characters/zoe/character.json
mimo character sheet zoe              # characters/zoe/review/sheet-pop.jpg
mimo character sheet zoe --theme chalk
```

Edit `character.json`, run the sheet again, and look at it: every pose and move is there. Add `--project my-video` to
keep the character inside a project (`projects/my-video/characters/zoe/`) instead of Mimo Studio's `characters/`.

A complete example:

```json
{
  "name": "Zoe",
  "description": "A young chef with a cap.",
  "base": "lina",
  "size": 0.95,
  "body": {"head": 1.2, "torso": 0.85, "neck": 0.35, "arms": 1.0, "legs": 1.0, "shoulders": 0.18, "hips": 0.09},
  "skin": "#c98e62",
  "line": "#1c1c22",
  "hair": {"style": "long", "color": "#2b1d16"},
  "hat": {"style": "cap", "color": "#e0473a"},
  "top": {"style": "longsleeve", "color": "#ffffff"},
  "bottom": {"style": "skirt", "color": "#2f4f8f"},
  "shoes": "#3a2a20",
  "hands": "gloves",
  "face": {"shine": true, "lashes": true, "blush": "#f0a0a0", "glasses": "#333333", "earrings": "#f3c74a"},
  "accessories": {"tie": "#e0473a", "bow": "#ff7aa8"}
}
```

Every key is optional. Colours are `"#rrggbb"`, `"#rgb"` or `[r, g, b]`. `"none"` (or `null`) removes something the
base character has, for example `"hat": "none"`.

| key | values |
|---|---|
| `name`, `description` | shown by `mimo characters` and on the sheet |
| `base` | start from another character; `"mimo"` starts from the theme's Mimo and follows the theme |
| `size` | height compared with Mimo, 0.2 to 3 (default 1) |
| `body` | `head` (head size), `torso`, `neck`, `arms`, `legs` (lengths), `shoulders`, `hips` (half widths, 0 for a classic stick figure), `line` (line thickness), `hands` (size of hands with fingers), `feet` (shoe size); 1.0 is Mimo |
| `skin` | head and hand colour (default: the theme's) |
| `line` | outline colour (default: the theme's) |
| `hair` | `{"style", "color"}`; styles `short`, `long`, `ponytail`, `bun`, `afro`, `spiky`, `messy`, `curl`, `none` |
| `hat` | `{"style", "color"}`; styles `beanie`, `cap`, `tophat`, `crown`, `none` |
| `top` | `{"style", "color"}`; styles `tshirt`, `longsleeve`, `dress`, `suit`, `tunic`, `barrel` (a hollow body, in the skin colour unless it has its own), `none` |
| `bottom` | `{"style", "color"}`; styles `shorts`, `pants`, `skirt`, `none` |
| `shoes` | a colour, `"line"` for the outline colour, or `"none"` for bare feet |
| `hands` | `"fingers"` (four fingers and a thumb, open, pointing or closed depending on the pose), `"gloves"` (round hands) or `"dots"` |
| `style` | `"classic"` (default) or `"cartoon"`, see below |
| `shadow` | `true` for a flat shadow on the ground |
| `face` | `shine` (eye highlights), `brows`, `lashes` (true or false); `blush`, `glasses`, `beard`, `mustache`, `earrings`, `mouth` (colours; `"glasses": true` uses the line colour) |
| `accessories` | `tie`, `bow` (colours) |
| `images`, `image_face` | pictures, see below |

When the outline colour hardly shows on the skin (white chalk lines on a light face, say), the eyes and mouth are
drawn in a dark or light ink automatically, so faces stay readable in every theme.

### The cartoon style

![The cartoon style](images/zak.jpg)

`"style": "cartoon"` draws the character from the front, with curved arms and legs, dot eyes, high brows and a wide
mouth. It turns sideways to walk, run, push or sit. For example:

```json
{
  "style": "cartoon",
  "hands": "fingers",
  "hair": {"style": "messy", "color": "#a5522a"},
  "top": {"style": "barrel", "color": "#ffd34d"},
  "shoes": "#d8433c"
}
```

The cartoon face uses `brows`, `blush`, `glasses` and `mouth`; the other `face` keys are for the classic style. In a
scene, a custom pose can choose the hands of any character with fingers: `{"base": "happy", "hand1": "point"}`
(`relaxed`, `open`, `point` or `fist`; 1 is the near hand, 2 the far one).

### The doodle style

The built-in cast uses `"style": "doodle"`, `"hands": "loops"` and `"shoes": "none"`, with:

- `top`: `scribble` (a bell coloured in with quick strokes), `smock` (a plain bell), `tee` or `jacket`; white unless you
  give a `color`;
- `hair`: `curly`, `strands`, `braid`, `fringe` or `topknot` (or any other hair); `hat`: also `sunhat`;
- `face`: `oval_eyes`, `blush`, `glasses`, `lashes`, `mustache`; `accessories`: `tie`, `bow`, `backpack` (a colour).

The poses `angry`, `victory`, `think`, `panic`, `rage`, `despair`, `shock` and `love` add their sign by themselves.

### Inside a scene file

A character can also live in the scene file itself, under `"characters"`:

```json
"characters": {
  "chef": {"base": "max", "hat": {"style": "tophat", "color": "#ffffff"}, "top": {"style": "longsleeve", "color": "#ffffff"}}
},
"scenes": [{"actors": {"chef": {"character": "chef", "x": 540}}, ...}]
```

Names are looked up in this order: the scene file's `"characters"`, then `<project>/characters/<name>/`, then Mimo
Studio's `characters/<name>/`.

### Voice

`"voice": {"gender": "female", "age": "old"}` chooses how the character sounds in a `dialogue`. `gender` is `male` or
`female`; `age` is `child`, `young`, `adult` or `old`; add `"effect": "robot"` for a machine.

## Characters made of pictures

The shortest way is **Add mine** in the [chat studio](chat-studio.md). It uses one picture, `head` or `whole` (the
entire character, which then moves like a paper puppet). For arms and legs that bend, give one picture per part:


Put PNG files (with a transparent background) next to `character.json` and list them under `images`:

```json
"images": {
  "head": {"file": "head.png", "scale": 1.4},
  "head_blink": "head_blink.png",
  "head_talk": "head_talk.png",
  "head_happy": "head_happy.png",
  "head_sad": "head_sad.png",
  "head_surprised": "head_surprised.png",
  "torso": {"file": "torso.png", "overlap": 0.15},
  "upper_arm": "upper_arm.png", "forearm": "forearm.png", "hand": "hand.png",
  "thigh": "thigh.png", "shin": "shin.png", "foot": "foot.png"
}
```

Any part you leave out is drawn as usual, so you can start with a single `head.png` and add more later.

**Head pictures** face **right**, centred in the picture. The head is drawn `2 × head radius × scale` tall (`scale`
is 1.25 by default: raise it when your picture has ears, hair or empty margins). The picture used follows the
expression:

| picture | used when |
|---|---|
| `head_blink` | the eyes blink or are closed (blinking is automatic) |
| `head_surprised` | the eyes are wide (`surprised`, `scared`) |
| `head_talk` | the mouth is open: lip sync with the voice, `talk`, `laugh` |
| `head_sad` | the mouth turns down (`sad`, `cry`, `angry`) |
| `head_happy` | a big smile (`happy`, `victory`, `laugh`, `dance`) |
| `head` | everything else, and any missing picture |

Without `head_talk`, the head stretches a little in time with the voice. With `"image_face": "draw"`, Mimo draws its
animated eyes and mouth over your head picture: use it for a blank head.

**Body pictures** are drawn **upright**: the top edge goes on the first joint and the bottom edge on the second one.

| picture | from (top edge) | to (bottom edge) |
|---|---|---|
| `torso` | neck | hips |
| `upper_arm` | shoulder | elbow |
| `forearm` | elbow | wrist |
| `thigh` | hip | knee |
| `shin` | knee | ankle |
| `hand` | the wrist; the fingers point down | |
| `foot` | the ankle; the toes point right | |

Each part keeps its proportions and is stretched to the length of its bone, plus `overlap` (default 0.2: 10 % past
each joint) so that parts join without gaps. Rounded ends hide the joints best. Give `upper_arm` and `forearm`
together, and `thigh` and `shin` together. Parts on the far side are drawn slightly darker, and everything is
mirrored when the character faces left.

Draw the parts in any image editor, or cut them from an illustration you own.

## Checking a character

`mimo character check <name>` loads it and reports mistakes, with "did you mean" suggestions. `mimo check` does the
same for every character of a scene. `mimo character sheet <name>` is the real test: every pose, the walk, run,
jump, celebration, dance, fall, bow, nod, wave, talk, blink and emotes on one picture.
