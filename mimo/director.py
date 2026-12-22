"""The chat: turns a conversation into videos.

:class:`Director` keeps the conversations in ``projects/.chats/``. For every message it asks the chosen AI
(:mod:`mimo.brains`), which either asks the user something or writes a scene file; the file is mended
(:mod:`mimo.repair`), then voice, sets, drawing and sound follow. The page polls :meth:`Director.chat`.
"""

from __future__ import annotations

import json
import re
import shutil
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from mimo import (
    backdrops,
    brains,
    casting,
    characters,
    guide,
    importer,
    languages,
    painters,
    repair,
    schema,
    stroll,
    themes,
    uploads,
)  # fmt: skip
from mimo.film import Film, narration

PERSONA = """\
You are the director of Mimo Studio: you turn what the user says into a short vertical stick-figure video.
Talk like a friendly professional, in the user's language, in one or two short sentences without technical words
(never mention JSON, scene files, anchors or keys).

Answer with ONE JSON object and nothing else, in one of these two shapes:
{"ask": "one short question", "options": ["answer", "answer", "answer"]}
{"say": "one or two sentences about the video you made", "scene": { the complete scene file }}

When to ask: only if you really cannot guess what the video is about (for example "make me a video" without a
subject). One question at a time, with 2 to 4 options that answer it. If the user gave a subject, a story, a joke
or a script, do not ask: choose what is missing yourself and make the video. Never ask about length, style,
characters or voice: they are chosen in the page and given below.

When the user asks for a change, send the whole scene file again with that change and keep the rest.
If the user gave the exact words to say, use them as the narration without rewriting them.

What makes a good video
- The narration is what people hear: natural spoken sentences, a hook in the first one, a real ending (a punchline,
  a twist or a lesson). No emoji, no stage directions, no titles in it.
- 3 to 6 scenes; a new scene when the place, the time or the idea changes. Every scene has at least one actor who
  does something, and 3 to 7 actions anchored to words of that scene.
- The pose and the emotion match the words: scared when it is scary, sad when it is sad.
- Two characters who talk look at each other (facing 1 on the left, -1 on the right).
- Few objects, and only when the narration names them.
- As soon as somebody talks, write "dialogue" (who says what) instead of "text": every character has its own voice.
  Keep "narrator" for what nobody in the picture says, and prefer characters who talk to a narrator who tells."""

# What the AI imitates most: characters who talk to each other, each line with its own reaction.
TALKING = {
    "title": "The diet",
    "language": "en",
    "theme": "cinema",
    "music": {"mood": "happy"},
    "dialogue": [
        {"who": "teo", "text": "Doctor, your diet does not work at all!"},
        {"who": "clara", "text": "Strange. Did you eat one salad every day, as I said?"},
        {"who": "teo", "text": "Of course! One salad after every pizza."},
        {"who": "clara", "text": "After every pizza? How many pizzas a day?"},
        {"who": "teo", "text": "Only four. I am very serious about salads."},
        {"who": "clara", "text": "Then I have good news. You are now the healthiest pizza in town."},
    ],
    "scenes": [
        {
            "start": 0,
            "backdrop": "a bright doctor's office with a large window",
            "actors": {
                "teo": {"character": "teo", "x": 300, "facing": 1},
                "clara": {"character": "clara", "x": 780, "facing": -1},
            },
            "actions": [
                {"at": "Doctor", "who": "teo", "do": "pose", "pose": "angry"},
                {"at": "Strange", "who": "clara", "do": "pose", "pose": "think"},
                {"at": "course", "who": "teo", "do": "pose", "pose": "victory"},
            ],
        },
        {
            "start": "After",
            "backdrop": "a bright doctor's office with a large window",
            "camera": {"zoom": 1.15},
            "actors": {
                "teo": {"character": "teo", "x": 300, "facing": 1},
                "clara": {"character": "clara", "x": 780, "facing": -1},
            },
            "actions": [
                {"at": "After", "who": "clara", "do": "pose", "pose": "shock"},
                {"at": "four", "who": "teo", "do": "pose", "pose": "present"},
                {"at": "news", "who": "clara", "do": "pose", "pose": "point"},
                {"at": "healthiest", "who": "teo", "do": "pose", "pose": "despair"},
            ],
        },
    ],
}

# The same for the stroll theme: the place scrolls, one close shot, and the light turns with the story.
WALKING_TALK = [
    {"who": "narrator", "text": "One notification. Then ten."},
    {"who": "zak", "text": "It must be urgent. It is always urgent!"},
    {"who": "narrator", "text": "So he walks, and he sees nothing."},
    {"who": "maya", "text": "Zak! Look up, the sun is out."},
    {"who": "zak", "text": "Oh. How long has it been there?"},
]
WALKING = {
    "title": "Look up",
    "language": "en",
    "theme": "stroll",
    "music": {"mood": "calm"},
    "text": " ".join(line["text"] for line in WALKING_TALK),
    "scenes": [
        {
            "start": 0,
            "decor": "street",
            "travel": "walk",
            "light": "cool",
            "actors": {"zak": {"character": "zak", "x": 480, "pose": "phone"}},
            "objects": {"phone": {"type": "phone", "scale": 0.42, "angle": 14}},
            "actions": [
                {"at": 0, "who": "phone", "do": "attach", "actor": "zak", "limb": "hand1", "offset": [14, -26]},
                {"at": "notification", "who": "fx", "do": "alerts", "actor": "zak", "count": 2, "duration": 2},
                {"at": "ten", "who": "fx", "do": "alerts", "actor": "zak", "count": 9, "duration": 3},
                {"at": "urgent", "who": "zak", "do": "pose", "pose": "phone_worried"},
            ],
        },
        {
            "start": "So",
            "decor": "street",
            "travel": "walk",
            "shot": "close",
            "actors": {"zak": {"character": "zak", "x": 480, "pose": "phone_worried"}},
            "objects": {"phone": {"type": "phone", "scale": 0.42, "angle": 14}},
            "actions": [
                {"at": "So", "who": "phone", "do": "attach", "actor": "zak", "limb": "hand1", "offset": [14, -26]},
                {"at": "walks", "who": "fx", "do": "alerts", "actor": "zak", "count": 9, "duration": 3},
            ],
        },
        {
            "start": "Zak",
            "decor": "street",
            "travel": "still",
            "actors": {
                "maya": {"character": "maya", "x": 300, "facing": 1},
                "zak": {"character": "zak", "x": 760, "facing": -1},
            },
            "actions": [
                {"at": "Zak", "who": "maya", "do": "wave"},
                {"at": "sun", "who": "fx", "do": "light", "light": "warm"},
                {"at": "sun", "who": "maya", "do": "pose", "pose": "point_up"},
                {"at": "Oh", "who": "zak", "do": "pose", "pose": "surprised"},
            ],
        },
    ],
}

MAX_LOG = 12
MAX_PICTURES = 8


class Stopped(Exception):
    """The user pressed stop."""


def system_prompt(prefs: dict) -> str:
    seconds = int(prefs.get("seconds") or 30)
    theme = prefs.get("theme") or "cinema"
    cast = [c for c in prefs.get("cast") or [] if c in characters.builtin_names()]
    words = round(seconds * 2.4)
    nobody, pictures = bool(prefs.get("nobody")), prefs.get("pictures") or []
    if nobody:
        who = (
            '- No characters: a video made of pictures only, with a narrator. Leave "actors" empty in every scene, use'
            ' 4 to 6 scenes, and make each "backdrop" start with "Illustration of" and describe what the picture shows:'
            " subject, place, light. Repeat the look of a recurring person in every description. Actions are only for"
            ' objects such as "text".'
        )
    elif cast:
        who = "- Characters, use all of them and nobody else: " + "; ".join(map(_describe, cast)) + "."
    else:
        names = [c for c in characters.builtin_names() if not c.startswith(uploads.MINE)]
        who = "- Characters: choose the ones that suit the story: " + "; ".join(map(_describe, names)) + "."
    chosen = [
        "Chosen by the user for this video",
        f'- "theme": "{theme}".',
        f"- Length: about {seconds} seconds, so a narration of about {words} words"
        " (count them; it must not be much shorter).",
        who,
        '- Language of the narration: the user\'s own language, unless they ask for another. Always write "language".',
    ]
    if prefs.get("voice") in ("male", "female"):
        chosen.append('- One narrator reads everything: write "text", not "dialogue".')
    if pictures:
        chosen.append(
            f"- The user gave {len(pictures)} picture(s): {', '.join(pictures)}. They are the sets of the video: use"
            ' each one, in this order, by writing its file name as the "backdrop" of a scene. Tell a story that fits'
            " what they show. If you cannot see them, follow what the user says about them."
        )
    elif theme == "cinema":
        chosen.append(
            '- Every scene needs its "backdrop" sentence in English, and "music": {"mood": ...}. Use 1 to 3'
            " different places in the whole video: scenes in the same place repeat exactly the same sentence."
        )
    elif theme == "stroll":
        chosen.append(
            f'- Every scene needs its "decor" ({", ".join(stroll.SETS)}) and its "travel" ("walk" in most scenes). Give'
            ' the first scene a "light", and change it once with a "light" effect on the word where the story turns.'
            ' One short scene in the middle can be a "shot": "close". Write "music": {"mood": ...}. No "backdrop".'
        )
    narrated = nobody or prefs.get("voice") in ("male", "female")
    example = json.dumps(_example(theme, narrated), ensure_ascii=False)
    return "\n\n".join(
        [
            PERSONA,
            "\n".join(chosen),
            guide.RULES,
            guide.reference(),
            f"Example of a scene file (write your own story, never this one):\n{example}",
        ]
    )


def _example(theme: str, narrated: bool) -> dict:
    if theme == "stroll":
        # "dialogue" takes the place of "text", before the scenes: the AIs copy the order of the example.
        return WALKING if narrated else {
            ("dialogue" if key == "text" else key): (WALKING_TALK if key == "text" else value)
            for key, value in WALKING.items()
        }  # fmt: skip
    return guide.EXAMPLE if narrated else dict(TALKING, theme=theme)


def _describe(name: str) -> str:
    """'nana (old female: A wise grandmother ...)', for the AI."""
    character = characters.find(name)
    voice = casting.profile_of(character)
    return f"{name} ({voice['age']} {voice['gender']}: {character.description.rstrip('.')})"


def weak_points(spec: dict, prefs: dict) -> list[str]:
    """What makes a first draft dull although it works: too short, or characters who never talk to each other."""
    found = []
    goal, words = round(int(prefs.get("seconds") or 30) * 2.4), len(str(spec.get("text") or "").split())
    if words < goal * 0.65:
        found.append(f"it has {words} words for about {goal}: develop the story, do not just add adjectives")
    together = max((len(scene.get("actors") or {}) for scene in spec["scenes"]), default=0)
    talking = {line["who"] for line in spec.get("dialogue") or []} - {"narrator"}
    if prefs.get("voice") not in ("male", "female") and together > 1 and len(talking) < 2:
        found.append('the characters do not talk to each other: write a "dialogue" where at least two of them speak in'
                     ' the first person, with short replies')  # fmt: skip
    return found


def parse(answer: str) -> dict:
    """{"ask", "options"} or {"say", "scene"} from whatever the AI wrote."""
    text = answer.replace("\ufeff", "")
    blocks = [m.group(1) for m in importer._FENCE.finditer(text)] + list(importer._objects(text))
    for block in sorted(blocks, key=len, reverse=True):
        for attempt in (block, importer._repair(block)):
            try:
                data = json.loads(attempt)
            except ValueError:
                continue
            if not isinstance(data, dict):
                continue
            if isinstance(data.get("scene"), dict) and data["scene"].get("scenes"):
                return {"say": str(data.get("say") or ""), "scene": data["scene"]}
            if isinstance(data.get("scenes"), list) and (data.get("text") or data.get("dialogue")):
                return {"say": str(data.get("say") or ""), "scene": data}
            if data.get("ask"):
                options = data.get("options") if isinstance(data.get("options"), list) else []
                return {"ask": str(data["ask"]), "options": [str(o)[:80] for o in options[:4]]}
            if data.get("say"):
                return {"ask": str(data["say"]), "options": []}
    if blocks and '"scenes"' in text or text.count("{") > 3:
        return {"broken": True}
    return {"ask": text.strip()[:1500], "options": []}


class Director:
    def __init__(self, projects: Path, ask=brains.ask, pick=brains.pick, painter=backdrops.paint):
        self.projects = Path(projects)
        self.folder = self.projects / ".chats"
        self.uploads = self.projects / ".uploads"
        self.ask, self.pick, self.painter = ask, pick, painter
        self.lock = threading.RLock()
        self.kitchen = threading.Semaphore(1)  # one video at a time keeps the computer usable
        self.chats: dict[str, dict] = {}
        self.busy: dict[str, dict] = {}

    # ------------------------------------------------------------------ conversations

    def _path(self, chat_id: str) -> Path:
        if not re.fullmatch(r"[0-9a-f]{12}", chat_id or ""):
            raise ValueError("unknown conversation")
        return self.folder / f"{chat_id}.json"

    def _load(self, chat_id: str) -> dict:
        with self.lock:
            if chat_id not in self.chats:
                try:
                    self.chats[chat_id] = json.loads(self._path(chat_id).read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    raise ValueError("unknown conversation") from None
            return self.chats[chat_id]

    def _save(self, chat: dict) -> None:
        with self.lock:
            self.folder.mkdir(parents=True, exist_ok=True)
            chat["updated"] = time.time()
            path = self._path(chat["id"])
            draft = path.with_suffix(".part")
            draft.write_text(json.dumps(chat, ensure_ascii=False), encoding="utf-8")
            draft.replace(path)

    def chat(self, chat_id: str) -> dict:
        """What the page shows: the messages, and what is going on."""
        with self.lock:
            chat = self._load(chat_id)
            busy = self.busy.get(chat_id)
            shown = {k: chat[k] for k in ("id", "title", "messages")}
            return dict(shown, prefs=chat.get("prefs", {}), busy=dict(busy, stop=None) if busy else None)

    def list(self) -> list[dict]:
        out = []
        for path in self.folder.glob("*.json"):
            try:
                chat = self._load(path.stem)
            except ValueError:
                continue
            video = next((m["video"] for m in reversed(chat["messages"]) if m.get("video")), None)
            out.append({"id": chat["id"], "title": chat["title"], "updated": chat["updated"], "video": video,
                        "busy": chat["id"] in self.busy})  # fmt: skip
        return sorted(out, key=lambda c: -c["updated"])

    def forget(self, chat_id: str) -> None:
        """Remove a conversation; its videos stay in ``projects/``."""
        with self.lock:
            if chat_id in self.busy:
                raise ValueError("this conversation is making a video: stop it first")
            self._path(chat_id).unlink(missing_ok=True)
            self.chats.pop(chat_id, None)

    def send(self, chat_id: str | None, text: str, prefs: dict, pictures: list | None = None) -> str:
        """Add the user's message and start working on it; returns the conversation's id."""
        text = (text or "").strip()[:12000]
        if not text:
            raise ValueError("write something first")
        with self.lock:
            if chat_id:
                chat = self._load(chat_id)
            else:
                chat = {"id": uuid.uuid4().hex[:12], "title": text[:60], "messages": [], "log": []}
                self.chats[chat["id"]] = chat
            if chat["id"] in self.busy:
                raise ValueError("one moment: the previous message is not finished")
            chat["prefs"] = prefs
            pictures = [p for p in pictures or [] if re.fullmatch(r"[0-9a-f]{16}\.jpg", str(p))][:MAX_PICTURES]
            if pictures:
                chat["pictures"] = ((chat.get("pictures") or []) + pictures)[-MAX_PICTURES:]
            chat["messages"].append({"role": "user", "text": text, **({"pictures": pictures} if pictures else {})})
            chat["log"].append({"role": "user", "content": text})
            self.busy[chat["id"]] = {"step": "thinking", "since": time.time(), "stop": threading.Event()}
            self._save(chat)
        threading.Thread(target=self._work, args=(chat,), daemon=True).start()
        return chat["id"]

    def stop(self, chat_id: str) -> None:
        busy = self.busy.get(chat_id)
        if busy:
            busy["stop"].set()

    # ------------------------------------------------------------------ the work

    def _step(self, chat: dict, step: str, **detail) -> None:
        with self.lock:
            busy = self.busy[chat["id"]]
            if busy["stop"].is_set():
                raise Stopped
            since = busy["since"] if busy["step"] == step else time.time()
            self.busy[chat["id"]] = {"step": step, "since": since, "stop": busy["stop"], **detail}

    def _work(self, chat: dict) -> None:
        reply: dict = {"role": "assistant"}
        try:
            reply.update(self._answer(chat))
        except Stopped:
            reply.update(text="", stopped=True)
        except brains.BrainError as exc:
            reply.update(text="", error=str(exc))
        except (Exception, SystemExit) as exc:  # noqa: BLE001 - shown to the user, never lost in a thread
            reply.update(text="", error=f"{type(exc).__name__}: {exc}" if not isinstance(exc, SystemExit) else str(exc))
        with self.lock:
            if reply.get("error") or reply.get("stopped"):  # the same request can be sent again
                while chat["log"] and chat["log"][-1]["role"] == "user" and len(chat["log"]) > 1:
                    if chat["log"][-2]["role"] != "user":
                        break
                    chat["log"].pop(-2)
            chat["messages"].append(reply)
            self._save(chat)
            self.busy.pop(chat["id"], None)

    def _history(self, chat: dict) -> list[dict]:
        """The conversation for the AI: only the latest scene file is kept whole."""
        log, seen, out = chat["log"][-MAX_LOG:], False, []
        for message in reversed(log):
            if message["role"] == "assistant" and '"scenes"' in message["content"]:
                if seen:
                    message = dict(message, content='{"say": "(an earlier version of the video)"}')
                seen = True
            out.append(message)
        out.reverse()
        while out and out[0]["role"] != "user":
            out.pop(0)
        paths = [self.uploads / p for p in chat.get("pictures") or []]
        if out and paths:  # the AIs that can see look at the pictures
            out[-1] = dict(out[-1], pictures=[str(p) for p in paths if p.is_file()])
        return out

    def _answer(self, chat: dict) -> dict:
        given = {f"picture{i}.jpg": name for i, name in enumerate(chat.get("pictures") or [], 1)}
        prefs = {**(chat.get("prefs") or {}), "pictures": list(given)}
        if given or prefs.get("nobody"):
            prefs["theme"] = "cinema"  # the one that shows pictures
        brain = self.pick(prefs.get("brain") or None)
        system, history = system_prompt(prefs), self._history(chat)

        def wait(seconds):
            self._step(chat, "waiting", seconds=seconds, until=time.time() + seconds, brain=brain)

        first = not any(m["role"] == "assistant" and '"scenes"' in m["content"] for m in chat["log"])
        spec, reply, problems, draft = None, {}, [], None
        for _ in range(3):
            self._step(chat, "writing" if problems else "thinking", brain=brain)
            try:
                answer = self.ask(brain, system, history, wait)
            except brains.BrainError:
                if not draft:
                    raise
                (spec, reply), problems = draft, []  # the first draft is better than nothing
                break
            self._step(chat, "thinking", brain=brain)
            reply = parse(answer)
            if reply.get("ask") and not draft:
                chat["log"].append({"role": "assistant", "content": json.dumps(reply, ensure_ascii=False)})
                return {"text": reply["ask"], "options": reply["options"], "brain": brain}
            if reply.get("scene"):
                spec = repair.structure(
                    reply["scene"], prefs.get("cast"), prefs.get("theme") or "cinema",
                    pictures=list(given), nobody=bool(prefs.get("nobody")),
                )  # fmt: skip
                problems = [str(i) for i in schema.validate(spec, self.projects) if i.level == "error"]
                if not spec["scenes"]:
                    problems.append("there is no scene")
                if not problems:
                    weak = weak_points(spec, prefs) if first and not draft else []
                    if not weak:
                        break
                    draft = spec, reply
                    history = [*history, {"role": "assistant", "content": answer}, {"role": "user", "content":
                               "A good start, but " + "; and ".join(weak) + ". Send the complete JSON object again."
                               " If I gave you the exact words to say, keep them as they are."}]  # fmt: skip
                    continue
                if draft:
                    break
            else:
                problems = ["the JSON is not valid"]
            fix = "Not usable yet. Fix this and send the complete JSON object again:\n" + "\n".join(problems[:12])
            history = [*history, {"role": "assistant", "content": answer}, {"role": "user", "content": fix}]
        if draft and (problems or not reply.get("scene")):
            (spec, reply), problems = draft, []
        if problems or not spec:
            raise brains.BrainError(
                "The AI did not manage to write this video. Say it another way, or pick another AI."
            )
        made = self._produce(chat, spec, prefs)
        kept = json.dumps({"say": reply["say"], "scene": made.pop("spec")}, ensure_ascii=False)
        chat["log"].append({"role": "assistant", "content": kept})
        return {"text": reply["say"], "brain": brain, **made}

    def _produce(self, chat: dict, spec: dict, prefs: dict) -> dict:
        self._step(chat, "queue")
        while not self.kitchen.acquire(timeout=0.5):
            self._step(chat, "queue")
        try:
            return self._make(chat, spec, prefs)
        finally:
            self.kitchen.release()

    def _make(self, chat: dict, spec: dict, prefs: dict) -> dict:
        self._step(chat, "voice")
        spec.pop("voice", None)
        lang = languages.get(spec.get("language") or "en")
        if not lang.male:
            spec["language"], lang = "en", languages.get("en")
        spec["voice"] = lang.storyteller(prefs.get("voice") == "female")
        if prefs.get("voice") in ("male", "female"):
            spec.pop("dialogue", None)
        elif not spec.get("dialogue") and spec.get("speaker"):  # the actor who tells has a voice of its own
            spec["dialogue"] = [{"who": spec["speaker"], "text": spec["text"]}]
        # Every version of the video of this conversation is kept, in one project.
        version = 1 + sum(1 for m in chat["messages"] if m.get("video"))
        if chat.get("project"):
            folder = self.projects / chat["project"]
            folder.mkdir(parents=True, exist_ok=True)
            if (folder / "scene.json").exists():
                shutil.copyfile(folder / "scene.json", folder / f"scene-v{version - 1}.json")
        else:
            folder = importer.save_project(spec, projects_dir=self.projects).parent
            chat["project"] = folder.name
        for i, name in enumerate(chat.get("pictures") or [], 1):
            shutil.copyfile(self.uploads / name, folder / f"picture{i}.jpg")
        # The sets are painted while the voice is recorded.
        places = backdrops.wanted(spec) if spec["theme"] == "cinema" else []
        painter = ThreadPoolExecutor(1)
        service = painters.pick(prefs.get("painter"))
        paintings = [painter.submit(self.painter, place, folder, service) for place in places]
        try:
            return self._film(chat, spec, folder, version, paintings)
        finally:
            for job in paintings:
                job.cancel()
            painter.shutdown(wait=False)

    def _film(self, chat: dict, spec: dict, folder: Path, version: int, paintings: list) -> dict:
        cast = characters.cast_of(characters.with_default(spec), folder)
        lines = casting.lines_of(spec, cast, spec["voice"])
        words, duration = narration(folder, spec["text"], spec["voice"], spec.get("rate", "+0%"), lines)
        repair.anchors(spec, words, duration)
        spec["output"] = f"{folder.name}{f'-v{version}' if version > 1 else ''}.mp4"
        path = folder / "scene.json"
        path.write_text(schema.dump(spec), encoding="utf-8")
        while not all(job.done() for job in paintings):
            self._step(chat, "painting", done=sum(job.done() for job in paintings), total=len(paintings))
            time.sleep(0.2)
        missing = sum(job.result() is None for job in paintings)
        self._step(chat, "drawing", done=0, total=0)
        film = Film(path, painter="none")
        out = film.render(quiet=True, on_progress=lambda done, total: self._step(
            chat, "sound" if done >= total else "drawing", done=done, total=total))  # fmt: skip
        poster = out.with_suffix(".jpg")
        film.still(min(film.duration * 0.45, film.duration - 0.5), poster)
        return {
            "project": folder.name, "video": out.name, "poster": poster.name, "seconds": round(film.duration, 1),
            "missing_pictures": missing, "narration": spec["text"], "spec": spec,
        }  # fmt: skip


def looks() -> list[str]:
    """The themes, the one the chat uses by default first."""
    first = ["cinema", "stroll"]
    return first + [name for name in themes.THEMES if name not in first]
