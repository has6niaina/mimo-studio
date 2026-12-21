"""The AI that writes the videos in the chat studio, whichever the user has.

* ``free``: Pollinations, no account and no key. Slow (about one answer per 45 seconds) and not guaranteed.
* ``claude``: the user's Claude plan, through the official and unmodified Claude Code program. Signing in happens
  on Anthropic's own page, opened by that program. Mimo never sees a password, a token or an e-mail address.
* ``gemini``: Google's free API tier, with the user's key from AI Studio.
* ``ollama``: a model running on this computer.
* ``openai``: any OpenAI-compatible service, with the user's key.

Keys are kept in the user's own settings folder, readable by them only, never in the project folder.
"""

from __future__ import annotations

import base64
import io
import json
import os
import random
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from PIL import Image

from mimo.paths import ROOT

TOOLS_DIR = ROOT / ".tools"
PACKAGES = {"claude": "@anthropic-ai/claude-code", "higgsfield": "@higgsfield/cli"}
SETTINGS = Path(os.environ.get("MIMO_SETTINGS") or Path.home() / ".config" / "mimo-studio" / "settings.json")
KEY_NAMES = {"free": "POLLINATIONS_API_KEY", "gemini": "GEMINI_API_KEY", "openai": "OPENAI_API_KEY",
             "cloudflare": "CLOUDFLARE_API_TOKEN"}  # fmt: skip
OLLAMA = "http://127.0.0.1:11434"
LOCAL_MODEL = "gemma4:12b-it-qat"  # 7.2 GB, multilingual, runs on 16 GB of memory
_lock = threading.Lock()


class BrainError(RuntimeError):
    """The AI could not answer; the message is shown to the user."""


# ----------------------------------------------------------------------------- settings


def settings() -> dict:
    try:
        return json.loads(SETTINGS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_settings(**changes) -> None:
    """Change some settings; an empty value forgets one."""
    with _lock:
        data = {k: v for k, v in {**settings(), **changes}.items() if v not in (None, "")}
        SETTINGS.parent.mkdir(parents=True, exist_ok=True)
        draft = SETTINGS.with_suffix(".part")
        fd = os.open(draft, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=1)
        draft.replace(SETTINGS)


def key(name: str) -> str:
    return settings().get(f"{name}_key") or os.environ.get(KEY_NAMES.get(name, ""), "")


# ----------------------------------------------------------------------------- official programs


def program(name: str) -> str | None:
    """Where the ``claude`` or ``higgsfield`` program is: installed by the studio, or by the user."""
    suffix = ".cmd" if sys.platform == "win32" else ""
    own = TOOLS_DIR / "node_modules" / ".bin" / (name + suffix)
    if own.exists():
        return str(own)
    places = [Path.home() / ".local" / "bin", Path("/opt/homebrew/bin"), Path("/usr/local/bin")]
    return shutil.which(name) or next((str(p / name) for p in places if (p / name).exists()), None)


def clean_env() -> dict:
    """The environment without what another Claude session may have put in it: the program uses its own sign-in."""
    env = dict(os.environ)
    if env.get("CLAUDECODE") or env.get("CLAUDE_CODE_ENTRYPOINT"):
        for name in list(env):
            if name.startswith(("CLAUDE", "ANTHROPIC_")):
                del env[name]
    if os.pathsep.join(["/opt/homebrew/bin", "/usr/local/bin"]) not in env.get("PATH", "") and os.name == "posix":
        env["PATH"] = os.pathsep.join([env.get("PATH", ""), "/opt/homebrew/bin", "/usr/local/bin"])
    return env


def run(cmd: list, timeout: float, text: str | None = None) -> subprocess.CompletedProcess:
    stdin = {"input": text} if text is not None else {"stdin": subprocess.DEVNULL}
    return subprocess.run(
        cmd, capture_output=True, text=True, encoding="utf-8", timeout=timeout, env=clean_env(), cwd=str(ROOT), **stdin
    )


def install(name: str) -> None:
    """Install an official program inside the studio's own folder, with npm."""
    npm = shutil.which("npm", path=clean_env()["PATH"])
    if not npm:
        raise BrainError("Node.js is needed to install it: get it free at https://nodejs.org, then try again.")
    done = run([npm, "install", "--prefix", str(TOOLS_DIR), "--no-fund", "--no-audit", PACKAGES[name]], 600)
    if done.returncode or not program(name):
        raise BrainError(f"The installation failed: {(done.stderr or done.stdout).strip()[-300:]}")


_logins: dict = {}


def login(name: str) -> None:
    """Start the program's own sign-in, which opens the provider's page in the browser."""
    path = program(name)
    if not path:
        raise BrainError("Install it first.")
    old = _logins.get(name)
    if old and old.poll() is None:
        old.terminate()
    _logins[name] = subprocess.Popen(
        [path, "auth", "login"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        env=clean_env(), cwd=str(ROOT),
    )  # fmt: skip


_status: dict = {}


def claude_ready(fresh: bool = False) -> bool:
    """True when Claude Code is installed and signed in. Asks at most every 20 seconds."""
    at, value = _status.get("claude", (0.0, False))
    if not fresh and time.time() - at < 20:
        return value
    path, value = program("claude"), False
    if path:
        try:
            value = bool(json.loads(run([path, "auth", "status"], 20).stdout or "{}").get("loggedIn"))
        except (OSError, ValueError, subprocess.SubprocessError):
            value = False
    _status["claude"] = (time.time(), value)
    return value


# ----------------------------------------------------------------------------- asking


def _with_pictures(messages: list) -> list:
    """OpenAI's format for messages that carry ``pictures`` (paths of JPEG files)."""
    out = []
    for m in messages:
        content = m["content"]
        if m.get("pictures"):
            urls = [f"data:image/jpeg;base64,{_small(p)}" for p in m["pictures"]]
            content = [{"type": "text", "text": content}]
            content += [{"type": "image_url", "image_url": {"url": u}} for u in urls]
        out.append({"role": m["role"], "content": content})
    return out


def _small(path) -> str:
    """A picture small enough for an AI to look at, in base64."""
    image = Image.open(path).convert("RGB")
    image.thumbnail((768, 768))
    data = io.BytesIO()
    image.save(data, "JPEG", quality=80)
    return base64.b64encode(data.getvalue()).decode("ascii")


def _post(url: str, body: dict, headers: dict, timeout: float) -> dict:
    data = json.dumps(body).encode("utf-8")
    request = urllib.request.Request(
        url, data=data, headers={"Content-Type": "application/json", "User-Agent": "MimoStudio", **headers}
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)


def _chat(url: str, model: str, messages: list, token: str = "", timeout: float = 240, **more) -> str:
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    data = _post(url, {"model": model, "messages": _with_pictures(messages), **more}, headers, timeout)
    return data["choices"][0]["message"].get("content") or ""


def _ask_free(system: str, messages: list, wait) -> str:
    full = [{"role": "system", "content": system}, *messages]
    token = key("free")
    if token:  # the user's own free or paid key: no queue
        return _chat("https://gen.pollinations.ai/v1/chat/completions", "openai", full, token)
    names = ["openai", "openai-fast"]  # the same model: now and then the service forgets a name
    for _ in range(6):
        try:
            return _chat("https://text.pollinations.ai/openai", names[0], full, seed=random.randrange(10**6))
        except urllib.error.HTTPError as exc:
            detail = exc.read(2000).decode("utf-8", "replace")
            if exc.code == 400 and "invalid model" in detail.lower():
                names.reverse()
                time.sleep(1)
                continue
            if exc.code not in (402, 429, 502, 503):
                raise
            found = re.search(r"[Rr]etry after (\d+)", detail)
            seconds = min(90, int(found.group(1)) + 2 if found else 20)
            wait(seconds)
            time.sleep(seconds)
    raise BrainError("The free online AI is very busy. Try again later, or connect Claude, Gemini or the local AI.")


def _ask_claude(system: str, messages: list, wait) -> str:
    path = program("claude")
    if not path:
        raise BrainError("Claude Code is not installed.")
    talk = "\n\n".join(f"<{m['role']}>\n{m['content']}\n</{m['role']}>" for m in messages)
    cmd = [path, "-p", "--output-format", "json", "--system-prompt", system, "--tools", "", "--strict-mcp-config",
           "--setting-sources", "", "--no-session-persistence"]  # fmt: skip
    if settings().get("claude_model"):
        cmd += ["--model", settings()["claude_model"]]
    done = run(cmd, 420, f"The conversation so far. Write the next assistant message only.\n\n{talk}")
    try:
        data = json.loads(done.stdout)
    except ValueError:
        data = {"is_error": True, "result": (done.stderr or done.stdout).strip()[-300:]}
    if done.returncode or data.get("is_error"):
        _status.pop("claude", None)
        raise BrainError(f"Claude: {data.get('result') or 'no answer'}")
    return data.get("result") or ""


def _ask_gemini(system: str, messages: list, wait) -> str:
    url = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
    model = settings().get("gemini_model") or "gemini-flash-latest"
    return _chat(url, model, [{"role": "system", "content": system}, *messages], key("gemini"))


def ollama_models() -> list[str]:
    try:
        with urllib.request.urlopen(f"{OLLAMA}/api/tags", timeout=1.5) as response:
            return [m["name"] for m in json.load(response).get("models", [])]
    except (OSError, ValueError, KeyError):
        return []


def start_ollama() -> bool:
    """Start the local AI server if it is installed and not running."""
    path = shutil.which("ollama", path=clean_env().get("PATH"))
    if not path:
        return False
    with _lock:
        if _ollama_up():
            return True
        subprocess.Popen(
            [path, "serve"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            env=dict(clean_env(), OLLAMA_HOST="127.0.0.1:11434"), start_new_session=True,
        )  # fmt: skip
        for _ in range(40):
            if _ollama_up():
                return True
            time.sleep(0.25)
    return False


def _ollama_up() -> bool:
    try:
        urllib.request.urlopen(f"{OLLAMA}/api/version", timeout=1).close()
        return True
    except OSError:
        return False


def download_model(progress) -> None:
    """Download the local model; ``progress(done, total)`` in bytes."""
    if not start_ollama():
        raise BrainError("Install Ollama first: it is free, at https://ollama.com/download")
    data = json.dumps({"model": LOCAL_MODEL}).encode("utf-8")
    try:
        with urllib.request.urlopen(urllib.request.Request(f"{OLLAMA}/api/pull", data=data), timeout=600) as response:
            for line in response:
                event = json.loads(line)
                if event.get("error"):
                    raise BrainError(event["error"])
                if event.get("total"):
                    progress(event.get("completed", 0), event["total"])
    except (OSError, ValueError) as exc:
        raise BrainError(
            f"The download stopped ({type(exc).__name__}). Try again: it continues where it was."
        ) from None


def _ask_ollama(system: str, messages: list, wait) -> str:
    start_ollama()
    models = ollama_models()
    if not models:
        raise BrainError("Ollama is not running, or has no model yet.")
    looking = [{"role": m["role"], "content": m["content"],
                **({"images": [_small(p) for p in m["pictures"]]} if m.get("pictures") else {})}
               for m in messages]  # fmt: skip
    wish = settings().get("ollama_model")
    model = wish if wish in models else LOCAL_MODEL if LOCAL_MODEL in models else models[0]
    body = {"model": model, "stream": False, "think": False, "format": "json", "keep_alive": "10m",
            "options": {"num_ctx": 16384, "temperature": 0.8},
            "messages": [{"role": "system", "content": system}, *looking]}  # fmt: skip
    return _post(f"{OLLAMA}/api/chat", body, {}, 900)["message"]["content"]


def _ask_openai(system: str, messages: list, wait) -> str:
    base = (settings().get("openai_url") or "https://api.openai.com/v1").rstrip("/")
    model = settings().get("openai_model")
    if not model:
        raise BrainError("Choose a model name in the settings of this AI.")
    return _chat(f"{base}/chat/completions", model, [{"role": "system", "content": system}, *messages], key("openai"))


ASK = {"claude": _ask_claude, "gemini": _ask_gemini, "ollama": _ask_ollama, "openai": _ask_openai, "free": _ask_free}


def available() -> list[dict]:
    """Every AI, the best ready one first, with what is missing for the others."""
    installed = bool(program("claude"))
    models = ollama_models()
    return [
        {"id": "claude", "ready": installed and claude_ready(), "installed": installed},
        {"id": "gemini", "ready": bool(key("gemini")), "installed": True},
        {
            "id": "ollama",
            "ready": bool(models),
            "installed": bool(shutil.which("ollama", path=clean_env().get("PATH")) or models),
            "models": models,
        },
        {"id": "openai", "ready": bool(key("openai") and settings().get("openai_model")), "installed": True},
        {"id": "free", "ready": True, "installed": True},
    ]


def pick(wish: str | None = None) -> str:
    """The AI to use: the user's choice if it is ready, else the best ready one."""
    ready = [b["id"] for b in available() if b["ready"]]
    return wish if wish in ready else ready[0]


def ask(brain: str, system: str, messages: list, wait=lambda seconds: None) -> str:
    """The answer of ``brain``; ``wait(seconds)`` is called when a queue makes it wait."""
    try:
        answer = ASK[brain](system, messages, wait)
    except BrainError:
        raise
    except urllib.error.HTTPError as exc:
        if brain == "free":
            raise BrainError(
                f"The free online AI is out of order right now (error {exc.code})."
                " Connect Claude, Gemini or the local AI: it takes a minute."
            ) from None
        hint = " Check the key." if exc.code in (400, 401, 403) else ""
        raise BrainError(f"{brain}: error {exc.code}.{hint}") from None
    except subprocess.TimeoutExpired:
        raise BrainError(f"{brain} took too long to answer.") from None
    except (OSError, KeyError, IndexError, TypeError, ValueError) as exc:
        raise BrainError(f"{brain} cannot be reached ({type(exc).__name__}). Check the internet connection.") from None
    if not answer.strip():
        raise BrainError(f"{brain} sent an empty answer. Try again.")
    return answer
