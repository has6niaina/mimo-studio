"""The ``mimo`` command line.

    mimo new my-video --language es     create projects/my-video/scene.json
    mimo check projects/my-video        validate the scene file and its word anchors
    mimo sheet projects/my-video        contact sheet (one picture per second)
    mimo frame projects/my-video 12.5   a single frame
    mimo render projects/my-video       the final MP4
    mimo characters                     the cast you can use
    mimo character sheet lina           a character in every pose and move
    mimo prompt "topic" --copy          a prompt for ChatGPT, Gemini or any assistant
    mimo import --clipboard             save the assistant's answer as a project
    mimo mcp --config claude-desktop    connect an AI app to Mimo Studio
    mimo studio                         the same in your browser

Run ``mimo --help`` or ``mimo <command> --help`` for every option.
"""

from __future__ import annotations

import argparse
import inspect
import os
import shutil
import sys
import time
from pathlib import Path

from mimo import __version__

# Apps for which `mimo mcp --config` prints a configuration (kept here so the parser loads fast).
MCP_APPS = ("claude-desktop", "claude-code", "gemini", "codex", "cursor", "vscode", "windsurf", "lmstudio")

# Homebrew installs FriBiDi where macOS does not look for libraries by default. Pillow needs it to
# draw Arabic, Hebrew and Indic text, and the path must be set before the process starts.
_BREW_LIBS = ("/opt/homebrew/lib", "/usr/local/lib")


def _enable_text_shaping_on_macos():
    if sys.platform != "darwin" or os.environ.get("MIMO_REEXEC"):
        return
    libs = [d for d in _BREW_LIBS if Path(d, "libfribidi.dylib").exists()]
    current = os.environ.get("DYLD_FALLBACK_LIBRARY_PATH", "")
    if not libs or all(d in current.split(":") for d in libs):
        return
    env = dict(os.environ, MIMO_REEXEC="1")
    env["DYLD_FALLBACK_LIBRARY_PATH"] = ":".join([*libs, current or "/usr/local/lib:/usr/lib"])
    os.execve(sys.executable, [sys.executable, "-m", "mimo", *sys.argv[1:]], env)


def _scene_file(target: str) -> Path:
    """Accept a scene file, a project folder, or a project name inside ``projects/``."""
    from mimo.paths import PROJECTS_DIR

    path = Path(target)
    for candidate in (path, path / "scene.json", PROJECTS_DIR / target / "scene.json"):
        if candidate.is_file():
            return candidate
    raise SystemExit(f"No scene file found at {target!r} (give a scene.json, its folder or a project name)")


def _film(args):
    from mimo.film import Film

    painter = "none" if args.command == "part" else "free"  # the parts share the pictures made before them
    film = Film(_scene_file(args.scene), theme=getattr(args, "theme", None), painter=painter)
    for warning in film.warnings:
        print(warning, file=sys.stderr)
    return film


# ----------------------------------------------------------------------------- commands


def cmd_render(args):
    started = time.time()
    film = _film(args)
    print(f"Rendering {film.duration:.1f} s, theme {film.theme.name}, voice {film.voice}", file=sys.stderr)
    out = film.render(quiet=args.quiet)
    print(f"Done in {time.time() - started:.0f} s: {out}")


def cmd_frame(args):
    film = _film(args)
    out = Path(args.output) if args.output else film.dir / "review" / f"frame-{args.time:.2f}.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    film.still(args.time, out)
    print(out)


def cmd_sheet(args):
    film = _film(args)
    out = Path(args.output) if args.output else film.dir / "review" / f"sheet-{film.theme.name}.jpg"
    out.parent.mkdir(parents=True, exist_ok=True)
    film.sheet(out, step=args.step)
    print(out)


def cmd_check(args):
    from mimo import schema
    from mimo.film import load_spec

    path = _scene_file(args.scene)
    spec = load_spec(path)
    issues = schema.validate(spec, path.parent, args.theme)
    for issue in issues:
        print(issue)
    errors = sum(1 for i in issues if i.level == "error")
    if errors:
        raise SystemExit(f"\n{path}: {errors} error(s). Nothing was rendered.")
    if args.no_voice:
        print(f"{path}: structure OK")
        return
    film = _film(args)
    print(f"{path}: OK. {film.duration:.1f} s, language {film.language.code}, voice {film.voice}")
    for i, scene in enumerate(film.scenes):
        decor = f", decor {scene.spec['decor']}" if scene.spec.get("decor") else ""
        print(f"  scene {i}: starts at {scene.start:5.2f} s, {len(scene.actions)} actions{decor}")
    print(f"  {len(film.cues)} caption lines, {len(film.all_sfx())} sound effects")


def cmd_new(args):
    from mimo import characters, languages, schema
    from mimo.paths import PROJECTS_DIR

    folder = PROJECTS_DIR / args.name
    if (folder / "scene.json").exists():
        raise SystemExit(f"{folder / 'scene.json'} already exists")
    lang = languages.get(args.language)
    sample = {
        "en": "Hello! This is my first video. Watch the coin!",
        "fr": "Bonjour ! Voici ma première vidéo. Regarde la pièce !",
        "es": "¡Hola! Este es mi primer vídeo. ¡Mira la moneda!",
    }.get(lang.code, "Hello! This is my first video. Watch the coin!")
    hello, watch, coin = {
        "fr": ("Bonjour", "Regarde", "pièce"),
        "es": ("Hola", "Mira", "moneda"),
    }.get(lang.code, ("Hello", "Watch", "coin"))
    hero = characters.default_name()
    spec = {
        "title": args.name,
        "language": lang.code,
        "theme": args.theme,
        "text": sample,
        "speaker": hero,
        "scenes": [
            {
                "start": 0,
                "decor": "city" if args.theme == "pop" else None,
                "actors": {hero: {"character": hero, "x": 300}},
                "objects": {"coin": {"type": "coin", "x": 720, "y": 900}},
                "actions": [
                    {"at": hello, "who": hero, "do": "wave"},
                    {"at": watch, "who": hero, "do": "walk", "to": 480},
                    {"at": coin, "who": "coin", "do": "drop"},
                    {"at": f"end:{coin}", "who": hero, "do": "pose", "pose": "surprised"},
                ],
            }
        ],
    }
    if spec["scenes"][0]["decor"] is None:
        del spec["scenes"][0]["decor"]
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "scene.json").write_text(schema.dump(spec), encoding="utf-8")
    print(f"Created {folder / 'scene.json'}\nNext:  mimo sheet {args.name}   then   mimo render {args.name}")


def cmd_upgrade(args):
    from mimo import schema
    from mimo.film import load_spec

    path = _scene_file(args.scene)
    spec = load_spec(path)
    backup = path.with_suffix(".json.bak")
    shutil.copyfile(path, backup)
    path.write_text(schema.dump(spec), encoding="utf-8")
    print(f"{path} now uses English keys (old file kept as {backup.name})")


def cmd_voices(args):
    from mimo import voice

    for v in voice.list_voices(args.prefix or ""):
        print(f"{v['ShortName']:38} {v['Gender']:7} {v['Locale']}")


def cmd_languages(_args):
    from mimo import languages

    print(f"{'code':5} {'language':11} {'male voice':28} {'female voice':28} decimal  currency")
    for lang in languages.LANGUAGES.values():
        sep = "," if lang.decimal_comma else "."
        print(f"{lang.code:5} {lang.name:11} {lang.male:28} {lang.female:28} {sep:8} {lang.currency}")
    print('\nAny other Edge TTS voice works too: set "voice" in the scene file (see: mimo voices <code>).')


def cmd_fonts(args):
    from mimo import fonts

    if args.action == "install":
        scripts = args.scripts or ["latin"]
        if scripts == ["all"]:
            scripts = sorted(fonts.DOWNLOADS)
        for script in scripts:
            for path in fonts.install(script):
                print(f"installed {path.name}")
    for script, path in fonts.report():
        print(f"{script:11} {path}")
    if not fonts.shaping_available():
        print("\nArabic, Hebrew and Indic scripts need the FriBiDi library: see docs/languages.md")


def cmd_themes(_args):
    from mimo import themes

    for name, theme in themes.THEMES.items():
        old = [k for k, v in themes.ALIASES.items() if v == name]
        decors = f"  decors: {', '.join(theme.decors)}" if theme.decors else ""
        print(f"{name:6} (old code {old[0]}){decors}")


def cmd_poses(_args):
    from mimo import poses

    print(", ".join(poses.NAMES))


def cmd_objects(_args):
    from mimo import props

    for kind, builder in sorted(props.BUILDERS.items()):
        params = [
            f"{p.name}={p.default!r}"
            for p in inspect.signature(builder).parameters.values()
            if p.kind == p.POSITIONAL_OR_KEYWORD and p.name != "t"
        ]
        print(f"{kind:9} {', '.join(params)}")


def _project_dir(args):
    if not getattr(args, "project", None):
        return None
    return _scene_file(args.project).parent


def cmd_characters(args):
    from mimo import characters

    project = _project_dir(args)
    folders = [characters.CHARACTERS_DIR] + ([project / "characters"] if project else [])
    for folder in folders:
        for path in sorted(folder.glob("*/character.json")):
            try:
                c = characters.load_file(path)
                kind = "images" if c.images else "drawn"
                print(f"{path.parent.name:12} {kind:7} {c.description}")
            except characters.CharacterError as exc:
                print(f"{path.parent.name:12} ERROR   {exc}")
    print('\nUse one in a scene: "actors": {"lina": {"character": "lina", "x": 300}}')


def cmd_character(args):
    import json

    from mimo import characters, themes

    project = _project_dir(args)
    if args.action == "new":
        folder = (project / "characters" if project else characters.CHARACTERS_DIR) / args.name
        if (folder / "character.json").exists():
            raise SystemExit(f"{folder / 'character.json'} already exists")
        if args.base:
            characters.find(args.base, project_dir=project)  # fails early on a typo
        spec = {
            "name": args.name.replace("-", " ").title(),
            "description": "Describe your character in one sentence.",
            "base": args.base or "lina",
            "hair": {"style": "short", "color": "#3a2a20"},
            "top": {"style": "tshirt", "color": "#4a90d9"},
        }
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "character.json").write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8")
        print(f"Created {folder / 'character.json'}")
        print(f"Next:  edit it (see docs/characters.md), then  mimo character sheet {args.name}")
        return
    try:
        character = characters.find(args.name, project_dir=project)
    except characters.CharacterError as exc:
        raise SystemExit(str(exc)) from None
    if args.action == "check":
        kind = f"{len(character.images)} image parts" if character.images else "drawn"
        print(f"{args.name}: OK ({kind}, size {character.size:g})")
        return
    theme = themes.get(args.theme)
    out = Path(args.output) if args.output else character.folder / "review" / f"sheet-{theme.name}.jpg"
    characters.sheet(character, theme, out)
    print(out)


def cmd_guide(_args):
    from mimo import guide

    print(f"{guide.WORKFLOW}\n\n{guide.RULES}\n\n{guide.reference()}")


def cmd_prompt(args):
    from mimo import guide, importer

    text = guide.prompt(args.topic, args.language, args.theme, args.seconds, args.cast)
    if args.copy:
        if importer.write_clipboard(text):
            print("The prompt is in your clipboard: paste it into ChatGPT, Gemini, Claude or any assistant.")
            print("Then copy its whole answer and run:  mimo import --clipboard")
            return
        print("Could not reach the clipboard; here is the prompt:\n", file=sys.stderr)
    print(text)


def cmd_import(args):
    from mimo import guide, importer, schema

    if args.clipboard:
        text = importer.read_clipboard()
        if text is None:
            raise SystemExit("Could not read the clipboard: save the answer to a file and run  mimo import answer.txt")
    elif args.file and args.file != "-":
        text = Path(args.file).read_text(encoding="utf-8")
    else:
        if sys.stdin.isatty():
            print("Paste the assistant's answer, then press Ctrl-D (Ctrl-Z then Enter on Windows):", file=sys.stderr)
        text = sys.stdin.read()
    try:
        spec = importer.extract_json(text)
        path = importer.save_project(spec, args.name, force=args.force)
    except importer.SceneTextError as exc:
        raise SystemExit(f"Nothing imported: {exc}") from None
    print(f"Saved {path}")
    issues = schema.validate(schema.normalize(spec), path.parent)
    for issue in issues:
        print(issue)
    if any(i.level == "error" for i in issues):
        message = guide.errors_message(issues)
        copied = args.clipboard and importer.write_clipboard(message)
        where = "It is in your clipboard" if copied else "Send this to the assistant"
        print(f"\n{where}, then import its new answer with --force --name {path.parent.name}:\n\n{message}")
        raise SystemExit(1)
    print(f"Next:  mimo sheet {path.parent.name}   then   mimo render {path.parent.name}")


def cmd_schema(args):
    import json

    from mimo import guide

    text = json.dumps(guide.json_schema(), indent=2, ensure_ascii=False) + "\n"
    if args.output:
        Path(args.output).write_text(text, encoding="utf-8")
        print(args.output)
    else:
        print(text, end="")


def cmd_mcp(args):
    from mimo import mcp_server

    if args.config:
        print(mcp_server.config_snippet(args.config))
        return
    if sys.stdin.isatty():
        print("This is an MCP server: an AI app starts it, it is not used by hand.", file=sys.stderr)
        print("To register it in an app:  mimo mcp --config claude-desktop  (or gemini, cursor ...)", file=sys.stderr)
    mcp_server.serve()


def cmd_part(args):
    """One stretch of a video, for the parallel renderer; prints how many frames are done."""
    from mimo import encode

    film = _film(args)

    def progress(done, total):
        if done % 10 == 0 or done == total:
            print(done, flush=True)

    encode.render(args.output, args.first, args.last, film.frame, film.theme.bg_color, progress)


def cmd_studio(args):
    from mimo import web

    web.serve(args.port, open_browser=not args.no_browser, online=args.online)


# ----------------------------------------------------------------------------- parser


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mimo", description="Free stick-figure explainer videos, rendered locally.", epilog=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )  # fmt: skip
    parser.add_argument("--version", action="version", version=f"mimo-studio {__version__}")
    sub = parser.add_subparsers(dest="command", required=True, metavar="command")

    def add(name, func, help_text):
        p = sub.add_parser(name, help=help_text, description=help_text)
        p.set_defaults(func=func)
        return p

    def scene_arg(p, theme=True):
        p.add_argument("scene", help="scene.json, its folder, or a project name in projects/")
        if theme:
            p.add_argument("--theme", help="render with another theme (chalk, ink, pop, cave, cinema, stroll)")

    p = add("render", cmd_render, "render the final MP4")
    scene_arg(p)
    p.add_argument("-q", "--quiet", action="store_true", help="no progress bar")

    p = add("part", cmd_part, "draw some frames of a video (used by render)")
    scene_arg(p)
    p.add_argument("first", type=int)
    p.add_argument("last", type=int)
    p.add_argument("output")

    p = add("frame", cmd_frame, "save one frame as PNG")
    scene_arg(p)
    p.add_argument("time", type=float, help="time in seconds")
    p.add_argument("-o", "--output", help="output file")

    p = add("sheet", cmd_sheet, "save a contact sheet of the whole video")
    scene_arg(p)
    p.add_argument("--step", type=float, default=1.0, help="seconds between pictures (default 1)")
    p.add_argument("-o", "--output", help="output file")

    p = add("check", cmd_check, "validate a scene file (and its word anchors)")
    scene_arg(p)
    p.add_argument("--no-voice", action="store_true", help="check the structure only, without the voice")

    p = add("new", cmd_new, "create a new project from a template")
    p.add_argument("name", help="folder name inside projects/")
    p.add_argument("--language", default=None, help="language code (en, fr, es ...)")
    p.add_argument("--theme", default="pop", help="chalk, ink, pop, cave, cinema or stroll (default pop)")

    p = add("upgrade", cmd_upgrade, "rewrite an older French-key scene file with English keys")
    scene_arg(p, theme=False)

    p = add("voices", cmd_voices, "list Edge TTS voices")
    p.add_argument("prefix", nargs="?", help="language or locale, for example es or pt-BR")

    add("languages", cmd_languages, "languages with default voices and number rules")

    p = add("fonts", cmd_fonts, "show the font used for each script, or download free fonts")
    p.add_argument("action", nargs="?", choices=["report", "install"], default="report")
    p.add_argument("scripts", nargs="*", help="scripts to install (latin, arabic, han ...) or 'all'")

    p = add("characters", cmd_characters, "list the characters you can use")
    p.add_argument("--project", help="also list the characters of this project")

    p = add("character", cmd_character, "create, check or preview a character")
    p.add_argument("action", choices=["new", "sheet", "check"], help="new: create; sheet: picture of every move")
    p.add_argument("name", help="character name (folder in characters/)")
    p.add_argument("--base", help="new: start from this character (default lina; 'mimo' follows the theme)")
    p.add_argument("--theme", default="pop", help="sheet: theme to draw in (default pop)")
    p.add_argument("--project", help="use the characters/ folder of this project")
    p.add_argument("-o", "--output", help="sheet: output file")

    add("guide", cmd_guide, "print the directing rules and the whole vocabulary, for AI assistants")

    p = add("prompt", cmd_prompt, "a prompt to paste into ChatGPT, Gemini, Claude or any chat assistant")
    p.add_argument("topic", nargs="?", help="what the video is about")
    p.add_argument("--language", help="video language (en, fr, es ...)")
    p.add_argument("--theme", help="chalk, ink, pop or cave")
    p.add_argument("--seconds", type=int, help="target length")
    p.add_argument("--cast", help='characters to use, for example "lina and max"')
    p.add_argument("--copy", action="store_true", help="copy the prompt to the clipboard")

    p = add("import", cmd_import, "save a scene file from an assistant's answer into projects/")
    p.add_argument("file", nargs="?", help="a file with the answer (default: standard input)")
    p.add_argument("--clipboard", action="store_true", help="read the answer from the clipboard")
    p.add_argument("--name", help="project name (default: from the title)")
    p.add_argument("--force", action="store_true", help="replace the project if it exists")

    p = add("schema", cmd_schema, "print the JSON Schema of the scene file")
    p.add_argument("-o", "--output", help="write it to a file")

    p = add("mcp", cmd_mcp, "run the MCP server for AI apps (Claude, Gemini CLI, Cursor, VS Code ...)")
    p.add_argument("--config", choices=MCP_APPS, help="print the configuration for an app instead")

    p = add("studio", cmd_studio, "open Mimo Studio in your browser (for ChatGPT, Gemini and other chat assistants)")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--no-browser", action="store_true", help="do not open the browser")
    p.add_argument("--online", action="store_true", help="accept other devices through a tunnel, with an access code")

    add("themes", cmd_themes, "list themes and decors")
    add("poses", cmd_poses, "list figure poses")
    add("objects", cmd_objects, "list object types and their parameters")
    return parser


def main(argv=None):
    if argv is None:
        _enable_text_shaping_on_macos()
    args = _parser().parse_args(argv)
    if args.command == "new" and args.language is None:
        from mimo.paths import config

        args.language = config().get("language", "en")
    try:
        args.func(args)
    except KeyboardInterrupt:
        raise SystemExit("\nStopped.") from None
    except BrokenPipeError:
        pass


if __name__ == "__main__":
    main()
