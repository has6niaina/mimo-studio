"""Painted sets made with the user's own Higgsfield credits, through the official command line.

Never used unless the user turns it on in the studio, which shows the price first.
"""

from __future__ import annotations

import json
import re
import subprocess
import urllib.request

from mimo import brains

MODEL = "nano_banana_2"
OPTIONS = ["--aspect_ratio", "9:16"]


def _run(*args, timeout: float = 60):
    path = brains.program("higgsfield")
    if not path:
        raise RuntimeError("Higgsfield is not installed")
    try:
        done = brains.run([path, *args, "--json"], timeout)
    except subprocess.TimeoutExpired:
        raise RuntimeError("Higgsfield took too long") from None
    if done.returncode:
        raise RuntimeError((done.stderr or done.stdout).strip()[-300:] or "Higgsfield failed")
    try:
        return json.loads(done.stdout)
    except ValueError:
        return done.stdout


def _find(data, names) -> float | None:
    """The first number stored under one of ``names``, at any depth."""
    if isinstance(data, dict):
        for name in names:
            if isinstance(data.get(name), (int, float)) and not isinstance(data.get(name), bool):
                return float(data[name])
    for child in data.values() if isinstance(data, dict) else data if isinstance(data, list) else []:
        found = _find(child, names)
        if found is not None:
            return found
    return None


def status() -> dict:
    """{installed, ready, credits, price}: ``price`` is for one picture."""
    out = {"installed": bool(brains.program("higgsfield")), "ready": False, "credits": None, "price": None}
    if not out["installed"]:
        return out
    try:
        try:
            _run("workspace", "status", timeout=20)
        except RuntimeError:  # just signed in: use the first workspace
            found = re.search(r'"(?:workspace_)?id":\s*"([^"]+)"', json.dumps(_run("workspace", "list", timeout=20)))
            if found:
                _run("workspace", "set", found.group(1), timeout=20)
        out["credits"] = _find(_run("account", "status", timeout=20), ("credits", "balance", "total_credits"))
        out["ready"] = True
        cost = _run("generate", "cost", MODEL, "--prompt", "a quiet street", *OPTIONS, timeout=20)
        out["price"] = _find(cost, ("credits", "cost", "total", "credits_exact"))
    except (RuntimeError, OSError):
        pass
    return out


def picture(prompt: str) -> bytes:
    """One picture; spends credits."""
    data = _run("generate", "create", MODEL, "--prompt", prompt, *OPTIONS, "--wait", timeout=300)
    text = data if isinstance(data, str) else json.dumps(data)
    urls = re.findall(r"https://[^\s\"'\\]+?\.(?:png|jpe?g|webp)[^\s\"'\\]*", text)
    if not urls:
        raise RuntimeError("Higgsfield sent no picture")
    with urllib.request.urlopen(urls[0], timeout=90) as response:
        return response.read(40_000_000)
