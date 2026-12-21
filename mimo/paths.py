"""Well-known locations inside a Mimo Studio checkout."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FONTS_DIR = ROOT / "fonts"
SOUNDS_DIR = ROOT / "sounds"
PROJECTS_DIR = ROOT / "projects"
CONFIG_FILE = ROOT / "config.json"


def config() -> dict:
    """Studio-wide defaults from ``config.json`` (``theme``, ``language`` and ``character``)."""
    if CONFIG_FILE.exists():
        data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        # Older checkouts used "style" for the theme.
        if "style" in data and "theme" not in data:
            data["theme"] = data.pop("style")
        return data
    return {}
