"""Bring a scene file written by any chat assistant into Mimo Studio.

Chat assistants wrap JSON in prose and code fences, and sometimes add comments or trailing commas.
:func:`extract_json` finds the scene file in such an answer and repairs those small mistakes;
:func:`save_project` writes it to ``projects/<name>/scene.json``.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

from mimo import schema
from mimo.paths import PROJECTS_DIR

_FENCE = re.compile(r"```(?:json|JSON|jsonc)?\s*\n(.*?)```", re.S)


class SceneTextError(ValueError):
    """No usable scene file in the text."""


def _objects(text: str):
    """Every top-level ``{...}`` block of ``text``, in order (braces inside strings are ignored)."""
    depth, start, in_string, escaped = 0, None, False, False
    for i, c in enumerate(text):
        if in_string:
            if escaped:
                escaped = False
            elif c == "\\":
                escaped = True
            elif c == '"':
                in_string = False
        elif c == '"':
            in_string = True
        elif c == "{":
            if depth == 0:
                start = i
            depth += 1
        elif c == "}" and depth:
            depth -= 1
            if depth == 0:
                yield text[start : i + 1]


def _repair(text: str) -> str:
    """Remove comments and trailing commas, the usual mistakes of hand- or AI-written JSON."""
    out, i, in_string = [], 0, False
    while i < len(text):
        c = text[i]
        if in_string:
            out.append(c)
            if c == "\\" and i + 1 < len(text):
                out.append(text[i + 1])
                i += 1
            elif c == '"':
                in_string = False
        elif c == '"':
            in_string = True
            out.append(c)
        elif text.startswith("//", i):
            while i < len(text) and text[i] != "\n":
                i += 1
            continue
        elif text.startswith("/*", i):
            end = text.find("*/", i + 2)
            i = len(text) if end < 0 else end + 2
            continue
        else:
            out.append(c)
        i += 1
    return re.sub(r",(\s*[}\]])", r"\1", "".join(out))


def extract_json(text: str) -> dict:
    """The scene file contained in ``text``: a bare JSON object, or one inside an assistant's answer."""
    text = text.replace("\ufeff", "")
    candidates = [m.group(1) for m in _FENCE.finditer(text)] + list(_objects(text))
    best_error = None
    for candidate in sorted(candidates, key=len, reverse=True):
        for attempt in (candidate, _repair(candidate)):
            try:
                data = json.loads(attempt)
            except json.JSONDecodeError as exc:
                best_error = best_error or exc
                continue
            if isinstance(data, dict) and ("scenes" in data or "text" in data or "scènes" in data or "texte" in data):
                return data
    if best_error:
        raise SceneTextError(
            f"the JSON is not valid: line {best_error.lineno}, column {best_error.colno}: {best_error.msg}"
        )
    raise SceneTextError('no scene file found: expected a JSON object with "text" and "scenes"')


def slug(text: str, default: str = "my-video") -> str:
    """A safe folder name: ``"Save 1 coin a day!"`` -> ``"save-1-coin-a-day"``."""
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")[:48].strip("-")
    return text or default


def project_name_ok(name: str) -> bool:
    return bool(re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", name or ""))


def save_project(spec: dict, name: str | None = None, force: bool = False, projects_dir: Path = PROJECTS_DIR) -> Path:
    """Write ``spec`` to ``projects/<name>/scene.json`` and return that path.

    Without ``name`` the title gives one. An existing project is kept: a numbered name is used,
    unless ``force`` is set.
    """
    base = slug(name or spec.get("title") or spec.get("titre") or "")
    if not project_name_ok(base):
        raise SceneTextError(f"invalid project name {name!r}")
    folder = projects_dir / base
    n = 2
    while (folder / "scene.json").exists() and not force:
        folder = projects_dir / f"{base}-{n}"
        n += 1
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "scene.json"
    path.write_text(schema.dump(schema.normalize(spec)), encoding="utf-8")
    return path


# ----------------------------------------------------------------------------- clipboard


def _run(cmd, text=None):
    try:
        done = subprocess.run(cmd, input=text, capture_output=True, text=True, encoding="utf-8", timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout if done.returncode == 0 else None


def read_clipboard() -> str | None:
    if sys.platform == "darwin":
        return _run(["pbpaste"])
    if sys.platform == "win32":
        return _run(["powershell", "-NoProfile", "-Command", "Get-Clipboard -Raw"])
    return _run(["wl-paste"]) or _run(["xclip", "-selection", "clipboard", "-o"]) or _run(["xsel", "-b", "-o"])


def write_clipboard(text: str) -> bool:
    if sys.platform == "darwin":
        commands = [["pbcopy"]]
    elif sys.platform == "win32":
        commands = [["clip"]]
    else:
        commands = [["wl-copy"], ["xclip", "-selection", "clipboard"], ["xsel", "-b", "-i"]]
    return any(_run(cmd, text) is not None for cmd in commands)
