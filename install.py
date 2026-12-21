#!/usr/bin/env python3
"""Install Mimo Studio on macOS, Windows or Linux.

    python install.py            # or: python3 install.py
    python install.py --no-skill # do not link the Claude Code skill

What it does:
1. checks Python (3.9 or newer) and ffmpeg;
2. creates a virtual environment in .venv and installs the ``mimo`` command into it;
3. downloads a free handwriting font if your computer has none;
4. links this folder as a Claude Code skill (~/.claude/skills/mimo-studio).

Nothing is installed outside this folder, except the skill link.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV = ROOT / ".venv"
WINDOWS = os.name == "nt"
BIN = VENV / ("Scripts" if WINDOWS else "bin")
PYTHON = BIN / ("python.exe" if WINDOWS else "python")
MIMO = BIN / ("mimo.exe" if WINDOWS else "mimo")

FFMPEG_HINT = {
    "darwin": "brew install ffmpeg            (Homebrew: https://brew.sh)",
    "win32": "winget install --id Gyan.FFmpeg  (then open a new terminal)",
    "linux": "sudo apt install ffmpeg        (Fedora: sudo dnf install ffmpeg)",
}
SHAPING_HINT = {
    "darwin": "brew install fribidi",
    "win32": "see docs/languages.md",
    "linux": "sudo apt install libfribidi0 libraqm0",
}


def step(n: int, text: str):
    print(f"\n[{n}/4] {text}")


def platform_key() -> str:
    return "win32" if WINDOWS else ("darwin" if sys.platform == "darwin" else "linux")


def check_requirements():
    step(1, "Checking requirements")
    if sys.version_info < (3, 9):  # noqa: UP036 (this file must also run on old Python)
        sys.exit(f"Python 3.9 or newer is needed (this is {sys.version.split()[0]}).")
    print(f"  Python {sys.version.split()[0]}  OK")
    missing = [tool for tool in ("ffmpeg", "ffprobe") if not shutil.which(tool)]
    if missing:
        sys.exit(f"  {' and '.join(missing)} not found. Install it with:\n    {FFMPEG_HINT[platform_key()]}")
    print("  ffmpeg  OK")


def install_package():
    step(2, "Installing the mimo command in .venv")
    if not PYTHON.exists():
        venv.create(VENV, with_pip=True)
    pip = [str(PYTHON), "-m", "pip", "install", "--quiet", "--disable-pip-version-check"]
    subprocess.run([*pip, "--upgrade", "pip", "setuptools"], check=True)
    subprocess.run([*pip, "--editable", str(ROOT)], check=True)
    print(f"  installed: {MIMO}")


def install_fonts():
    step(3, "Fonts")
    probe = "from mimo import fonts; fonts.font(20)"
    found = subprocess.run([str(PYTHON), "-c", probe], capture_output=True, text=True).returncode == 0
    if found:
        print("  a handwriting font is already on this computer")
    else:
        subprocess.run([str(MIMO), "fonts", "install", "latin"], check=True)
    shaping = subprocess.run(
        [str(MIMO), "fonts"], capture_output=True, text=True, env=dict(os.environ, PYTHONIOENCODING="utf-8")
    )
    if "FriBiDi" in shaping.stdout:
        print(f"  optional, for Arabic, Hebrew and Hindi captions: {SHAPING_HINT[platform_key()]}")


def link_skill():
    step(4, "Claude Code skill")
    skills = Path.home() / ".claude" / "skills"
    dest = skills / "mimo-studio"
    skills.mkdir(parents=True, exist_ok=True)
    if dest.is_symlink() or (WINDOWS and dest.exists() and dest.resolve() == ROOT):
        dest.unlink() if dest.is_symlink() else os.rmdir(dest)
    elif dest.exists():
        print(f"  {dest} already exists and is not a link: left untouched")
        return
    try:
        dest.symlink_to(ROOT, target_is_directory=True)
    except OSError:
        if not WINDOWS:
            raise
        # Windows needs special rights for symlinks; a directory junction works without them.
        subprocess.run(["cmd", "/c", "mklink", "/J", str(dest), str(ROOT)], check=True, capture_output=True)
    print(f"  {dest} -> {ROOT}")


def main():
    parser = argparse.ArgumentParser(description="Install Mimo Studio.")
    parser.add_argument("--no-skill", action="store_true", help="do not link the Claude Code skill")
    args = parser.parse_args()
    check_requirements()
    install_package()
    install_fonts()
    if args.no_skill:
        print("\n[4/4] Claude Code skill: skipped")
    else:
        link_skill()
    activate = r".venv\Scripts\activate" if WINDOWS else "source .venv/bin/activate"
    print(
        "\nReady. Try it:\n"
        f"  {activate}\n"
        "  mimo render examples/one-percent-rule-en\n"
        '\nWith Claude Code, just ask: "make a Mimo video about the 50/30/20 budget rule".'
    )


if __name__ == "__main__":
    main()
