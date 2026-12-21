"""A Model Context Protocol (MCP) server: lets any MCP-capable AI app direct Mimo Studio.

Claude Desktop, Claude Code, Gemini CLI, Codex CLI, Cursor, VS Code, Windsurf, LM Studio and others
start it as ``mimo mcp`` and talk to it over standard input and output (JSON-RPC 2.0, one message
per line). The assistant gets the same guide as everyone else (``mimo_guide``), writes a scene file,
checks it, looks at previews and renders the video, all on this computer.

Only the standard library is used, so it runs on the Python version Mimo Studio supports.
``mimo mcp --config <app>`` prints the configuration snippet for an app.
"""

from __future__ import annotations

import base64
import contextlib
import io
import json
import os
import sys
import traceback
from pathlib import Path

from PIL import Image

from mimo import __version__

PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")

INSTRUCTIONS = """\
Mimo Studio makes vertical stick-figure explainer videos (TikTok, Reels, Shorts) from a scene file.
Call mimo_guide first: it has the workflow, the directing rules and the whole vocabulary.
Then: write the script and a storyboard, show them to the user, save_scene, check_scene, preview (look at the
picture and fix what is wrong), and render. Everything runs on the user's computer."""


def _project_schema(extra: dict | None = None, required=("project",)) -> dict:
    props = {"project": {"type": "string", "description": "Project name: lower case letters, digits and dashes."}}
    props.update(extra or {})
    return {"type": "object", "properties": props, "required": list(required)}


TOOLS = [
    {
        "name": "mimo_guide",
        "title": "Mimo Studio guide",
        "description": "The workflow, the directing rules, the whole scene-file vocabulary (poses, actions, objects, "
        "characters, decors, languages) and a valid example. Read it before writing a scene file.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "list_projects",
        "title": "List projects",
        "description": "The user's projects and the bundled examples, with their titles.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "read_scene",
        "title": "Read a scene file",
        "description": "The scene file of a project or an example, as JSON.",
        "inputSchema": _project_schema(),
    },
    {
        "name": "save_scene",
        "title": "Save a scene file",
        "description": "Save a scene file as projects/<project>/scene.json (replacing it) and return the structural "
        "errors, with suggestions. Fix every error and save again.",
        "inputSchema": _project_schema(
            {"scene": {"type": ["object", "string"], "description": "The whole scene file (an object or JSON text)."}},
            ("project", "scene"),
        ),
    },
    {
        "name": "check_scene",
        "title": "Check a scene file",
        "description": "Validate a project and resolve every word anchor against the generated voice (needs the "
        "internet the first time, for the free Edge voice). Returns the errors, or the duration and the scene starts.",
        "inputSchema": _project_schema(),
    },
    {
        "name": "preview",
        "title": "Contact sheet",
        "description": "A picture with one frame every `step` seconds. Look at it: overlaps, cut-off text, empty "
        "moments, actions too early or late.",
        "inputSchema": _project_schema({"step": {"type": "number", "default": 1.0}, "theme": {"type": "string"}}),
    },
    {
        "name": "frame",
        "title": "One frame",
        "description": "The frame at `time` seconds, to check a detail.",
        "inputSchema": _project_schema({"time": {"type": "number"}, "theme": {"type": "string"}}, ("project", "time")),
    },
    {
        "name": "render",
        "title": "Render the video",
        "description": "Render the final MP4 (about 3 seconds of work per second of video). Returns its path.",
        "inputSchema": _project_schema({"theme": {"type": "string", "description": "Another theme (optional)."}}),
    },
    {
        "name": "list_characters",
        "title": "List characters",
        "description": 'The characters an actor can play ("character": name), built-in and the user\'s own.',
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "save_character",
        "title": "Create or change a character",
        "description": "Save characters/<name>/character.json (format: see the guide or docs/characters.md), for "
        'example {"base": "lina", "hair": {"style": "bun", "color": "#333333"}}.',
        "inputSchema": {
            "type": "object",
            "properties": {"name": {"type": "string"}, "character": {"type": "object"}},
            "required": ["name", "character"],
        },
    },
    {
        "name": "character_sheet",
        "title": "Character sheet",
        "description": "A picture of a character in every pose and move, to check it.",
        "inputSchema": {
            "type": "object",
            "properties": {"name": {"type": "string"}, "theme": {"type": "string", "default": "pop"}},
            "required": ["name"],
        },
    },
]


class ToolError(Exception):
    """A problem to report to the assistant (not a crash)."""


def _text(text: str) -> dict:
    return {"type": "text", "text": text}


def _image(path: Path, max_width: int = 1400) -> dict:
    img = Image.open(path).convert("RGB")
    if img.width > max_width:
        img = img.resize((max_width, round(img.height * max_width / img.width)), Image.LANCZOS)
    buffer = io.BytesIO()
    img.save(buffer, "JPEG", quality=85)
    return {"type": "image", "data": base64.b64encode(buffer.getvalue()).decode("ascii"), "mimeType": "image/jpeg"}


class Studio:
    """The tools, working in one Mimo Studio checkout."""

    def __init__(self, projects_dir: Path | None = None):
        from mimo import paths

        self.projects = Path(projects_dir or paths.PROJECTS_DIR)
        self.examples = paths.ROOT / "examples"

    # ----------------------------------------------------------------- helpers

    def scene_path(self, name: str, must_exist: bool = True) -> Path:
        from mimo import importer

        if not importer.project_name_ok(str(name)):
            raise ToolError(f"invalid project name {name!r}: use lower case letters, digits and dashes")
        for folder in (self.projects, self.examples):
            path = folder / name / "scene.json"
            if path.is_file():
                return path
        if must_exist:
            known = ", ".join(sorted(p.parent.name for p in self._scene_files()))
            raise ToolError(f"no project {name!r}. Projects and examples: {known}")
        return self.projects / name / "scene.json"

    def _scene_files(self):
        for folder in (self.projects, self.examples):
            yield from sorted(folder.glob("*/scene.json"))

    def film(self, name: str, theme=None):
        from mimo.film import Film

        try:
            return Film(self.scene_path(name), theme=theme)
        except SystemExit as exc:
            raise ToolError(str(exc)) from None

    # ----------------------------------------------------------------- tools

    def mimo_guide(self):
        from mimo import guide, schema

        example = schema.dump(guide.EXAMPLE)
        text = f"{guide.WORKFLOW}\n\n{guide.RULES}\n\n{guide.reference()}\n\nA valid example:\n{example}"
        return [_text(text)]

    def list_projects(self):
        lines = []
        for path in self._scene_files():
            try:
                title = json.loads(path.read_text(encoding="utf-8")).get("title", "")
            except (OSError, json.JSONDecodeError):
                title = "(unreadable)"
            kind = "example" if path.parent.parent == self.examples else "project"
            lines.append(f"{path.parent.name} ({kind}): {title}")
        return [_text("\n".join(lines) or "No projects yet.")]

    def read_scene(self, project):
        return [_text(self.scene_path(project).read_text(encoding="utf-8"))]

    def save_scene(self, project, scene):
        from mimo import importer, schema

        if isinstance(scene, str):
            try:
                scene = importer.extract_json(scene)
            except importer.SceneTextError as exc:
                raise ToolError(str(exc)) from None
        if not isinstance(scene, dict):
            raise ToolError("scene must be a JSON object")
        path = self.scene_path(project, must_exist=False)
        if path.parent.parent == self.examples:
            raise ToolError(f"{project!r} is a bundled example: save under another project name")
        path.parent.mkdir(parents=True, exist_ok=True)
        spec = schema.normalize(scene)
        path.write_text(schema.dump(spec), encoding="utf-8")
        issues = schema.validate(spec, path.parent)
        report = "\n".join(str(i) for i in issues) or "No structural errors. Next: check_scene."
        return [_text(f"Saved {path}\n{report}")]

    def check_scene(self, project):
        from mimo import schema

        path = self.scene_path(project)
        issues = schema.validate(json.loads(path.read_text(encoding="utf-8")), path.parent)
        if any(i.level == "error" for i in issues):
            return [_text("\n".join(str(i) for i in issues))]
        film = self.film(project)
        lines = [f"OK: {film.duration:.1f} s, language {film.language.code}, voice {film.voice}"]
        for i, scene in enumerate(film.scenes):
            decor = f", decor {scene.spec['decor']}" if scene.spec.get("decor") else ""
            lines.append(f"scene {i}: starts at {scene.start:.2f} s, {len(scene.actions)} actions{decor}")
        lines += [str(i) for i in issues] + film.warnings
        return [_text("\n".join(lines))]

    def preview(self, project, step=1.0, theme=None):
        film = self.film(project, theme)
        out = film.dir / "review" / f"sheet-{film.theme.name}.jpg"
        out.parent.mkdir(parents=True, exist_ok=True)
        film.sheet(out, step=max(0.25, float(step)))
        return [_text(f"{out} ({film.duration:.1f} s, one picture every {step} s)"), _image(out)]

    def frame(self, project, time, theme=None):
        film = self.film(project, theme)
        out = film.dir / "review" / f"frame-{float(time):.2f}.png"
        out.parent.mkdir(parents=True, exist_ok=True)
        film.still(float(time), out)
        return [_text(str(out)), _image(out, max_width=540)]

    def render(self, project, theme=None, progress=None):
        film = self.film(project, theme)
        out = film.render(quiet=True, on_progress=progress)
        return [_text(f"Rendered {out} ({film.duration:.1f} s, 1080 x 1920). Tell the user where it is.")]

    def list_characters(self):
        from mimo import characters

        lines = []
        for folder in (characters.CHARACTERS_DIR,):
            for path in sorted(folder.glob("*/character.json")):
                try:
                    c = characters.load_file(path)
                    kind = "pictures" if c.images else "drawn"
                    lines.append(f"{path.parent.name} ({kind}): {c.description}")
                except characters.CharacterError as exc:
                    lines.append(f"{path.parent.name}: ERROR {exc}")
        return [_text("\n".join(lines))]

    def save_character(self, name, character):
        from mimo import characters, importer

        if not importer.project_name_ok(str(name)):
            raise ToolError(f"invalid character name {name!r}: use lower case letters, digits and dashes")
        folder = characters.CHARACTERS_DIR / name
        try:
            characters.Character(name, character, folder)  # validate before writing
        except characters.CharacterError as exc:
            raise ToolError(str(exc)) from None
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "character.json").write_text(json.dumps(character, indent=2, ensure_ascii=False) + "\n", "utf-8")
        return [_text(f"Saved {folder / 'character.json'}. Check it with character_sheet.")]

    def character_sheet(self, name, theme="pop"):
        from mimo import characters, themes

        try:
            character = characters.find(name)
        except characters.CharacterError as exc:
            raise ToolError(str(exc)) from None
        out = character.folder / "review" / f"sheet-{theme}.jpg"
        characters.sheet(character, themes.get(theme), out)
        return [_text(str(out)), _image(out)]


# ----------------------------------------------------------------------------- JSON-RPC over stdio


class Server:
    def __init__(self, studio: Studio, write):
        self.studio, self.write = studio, write

    def send(self, message: dict):
        self.write(json.dumps(message, ensure_ascii=False) + "\n")

    def handle(self, message: dict):
        method, mid = message.get("method"), message.get("id")
        if method is None or mid is None:
            return  # a notification or a response: nothing to answer
        try:
            result = self.dispatch(method, message.get("params") or {})
        except KeyError:
            self.send({"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"unknown method {method}"}})
            return
        except Exception as exc:  # a bug: report it instead of dying
            traceback.print_exc(file=sys.stderr)
            self.send({"jsonrpc": "2.0", "id": mid, "error": {"code": -32603, "message": str(exc)}})
            return
        self.send({"jsonrpc": "2.0", "id": mid, "result": result})

    def dispatch(self, method: str, params: dict) -> dict:
        if method == "initialize":
            wanted = params.get("protocolVersion")
            return {
                "protocolVersion": wanted if wanted in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0],
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "mimo-studio", "title": "Mimo Studio", "version": __version__},
                "instructions": INSTRUCTIONS,
            }
        if method == "ping":
            return {}
        if method == "tools/list":
            return {"tools": TOOLS}
        if method == "tools/call":
            return self.call(params)
        raise KeyError(method)

    def call(self, params: dict) -> dict:
        name, args = params.get("name"), dict(params.get("arguments") or {})
        tool = getattr(self.studio, name, None) if name in {t["name"] for t in TOOLS} else None
        if tool is None:
            return {"content": [_text(f"unknown tool {name!r}")], "isError": True}
        token = (params.get("_meta") or {}).get("progressToken")
        if name == "render" and token is not None:

            def progress(done, total):
                if done % 30 == 0 or done == total:
                    self.send({"jsonrpc": "2.0", "method": "notifications/progress",
                               "params": {"progressToken": token, "progress": done, "total": total}})  # fmt: skip

            args["progress"] = progress
        try:
            return {"content": tool(**args), "isError": False}
        except ToolError as exc:
            return {"content": [_text(str(exc))], "isError": True}
        except TypeError as exc:
            return {"content": [_text(f"wrong arguments for {name}: {exc}")], "isError": True}


def serve(stdin=None, stdout=None, studio: Studio | None = None):
    """Run the server until standard input closes."""
    if stdout is None:
        # Keep the real standard output for protocol messages only: everything else that writes to it
        # (prints, ffmpeg, libraries) goes to standard error instead.
        protocol = os.fdopen(os.dup(sys.stdout.fileno()), "w", encoding="utf-8", buffering=1)
        os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
        sys.stdout = sys.stderr
    else:
        protocol = stdout
    stdin = stdin or io.TextIOWrapper(sys.stdin.buffer, encoding="utf-8")

    def write(text):
        protocol.write(text)
        protocol.flush()

    server = Server(studio or Studio(), write)
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            server.send({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}})
            continue
        with contextlib.redirect_stdout(sys.stderr):
            for item in message if isinstance(message, list) else [message]:
                server.handle(item)


# ----------------------------------------------------------------------------- client configuration


def config_snippet(app: str) -> str:
    """How to register the server in ``app``, with this computer's paths."""
    import shlex

    exe = Path(sys.executable).with_name("mimo.exe" if os.name == "nt" else "mimo")
    command = str(exe) if exe.exists() else sys.executable
    args = ["mcp"] if exe.exists() else ["-m", "mimo", "mcp"]
    entry = {"command": command, "args": args}
    servers = json.dumps({"mimo-studio": entry}, indent=2)
    if app == "claude-code":
        quoted = f'"{command}"' if os.name == "nt" else shlex.quote(command)
        return f"claude mcp add --scope user mimo-studio -- {quoted} {' '.join(args)}"
    if app == "codex":
        return f"[mcp_servers.mimo-studio]\ncommand = {json.dumps(command)}\nargs = {json.dumps(args)}\n"
    if app == "vscode":
        return json.dumps({"servers": {"mimo-studio": {"type": "stdio", **entry}}}, indent=2)
    where = {
        "claude-desktop": "Claude Desktop: Settings > Developer > Edit Config (claude_desktop_config.json)",
        "gemini": "Gemini CLI: ~/.gemini/settings.json",
        "cursor": "Cursor: ~/.cursor/mcp.json",
        "windsurf": "Windsurf: ~/.codeium/windsurf/mcp_config.json",
        "lmstudio": "LM Studio: Program > Install > Edit mcp.json",
    }.get(app, "your app's MCP configuration")
    return f"// {where}\n" + json.dumps({"mcpServers": json.loads(servers)}, indent=2)
