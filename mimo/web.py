"""Mimo Studio in the browser, for people who use a chat assistant instead of a coding agent.

``mimo studio`` starts a small web server on this computer only (127.0.0.1) and opens it. The page
walks through the whole loop: write a prompt for ChatGPT, Gemini, Claude or any assistant, paste its
answer, fix what the validator finds, look at the contact sheet and render the video.

It uses only the standard library. The page itself is ``studio.html``, next to this file.
"""

from __future__ import annotations

import json
import mimetypes
import re
import threading
import time
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from mimo import __version__, characters, guide, importer, languages, schema, themes
from mimo.mcp_server import Studio, ToolError

PAGE = Path(__file__).with_name("studio.html")
SERVED = {".jpg", ".jpeg", ".png", ".mp4", ".webm", ".json"}
CHAT_APPS = {
    "ChatGPT": "https://chatgpt.com/",
    "Gemini": "https://gemini.google.com/app",
    "Claude": "https://claude.ai/new",
    "Mistral": "https://chat.mistral.ai/chat",
    "Copilot": "https://copilot.microsoft.com/",
    "DeepSeek": "https://chat.deepseek.com/",
}


class Jobs:
    """Renders running in the background, one per project at a time."""

    def __init__(self):
        self.lock = threading.Lock()
        self.jobs: dict[str, dict] = {}

    def start(self, studio: Studio, project: str, theme: str | None) -> str:
        with self.lock:
            for job_id, job in self.jobs.items():
                if job["project"] == project and job["state"] == "running":
                    return job_id
            job_id = uuid.uuid4().hex[:12]
            job = {"project": project, "state": "running", "done": 0, "total": 0, "message": "", "started": time.time()}
            self.jobs[job_id] = job

        def progress(done, total):
            job["done"], job["total"] = done, total

        def run():
            try:
                film = studio.film(project, theme)
                job["message"] = "drawing"
                out = film.render(quiet=True, on_progress=progress)
                job.update(state="done", video=_file_url(studio, out), message=f"{film.duration:.1f} s")
            except (ToolError, SystemExit) as exc:
                job.update(state="error", message=str(exc))
            except Exception as exc:  # noqa: BLE001 - shown to the user instead of lost in a thread
                job.update(state="error", message=f"{type(exc).__name__}: {exc}")

        threading.Thread(target=run, daemon=True).start()
        return job_id

    def get(self, job_id: str) -> dict | None:
        return self.jobs.get(job_id)


def _file_url(studio: Studio, path: Path) -> str:
    """The URL under which the page can load a file of a project or an example."""
    path = Path(path).resolve()
    for kind, folder in (("projects", studio.projects), ("examples", studio.examples)):
        try:
            rel = path.relative_to(folder.resolve())
        except ValueError:
            continue
        return f"/files/{kind}/{rel.as_posix()}?v={int(path.stat().st_mtime)}"
    raise ToolError(f"{path} is outside the projects")


def _issues(issues) -> list[dict]:
    return [{"level": i.level, "where": i.where, "message": i.message} for i in issues]


class Handler(BaseHTTPRequestHandler):
    server_version = f"MimoStudio/{__version__}"
    studio: Studio
    jobs: Jobs
    port: int

    # ----------------------------------------------------------------- plumbing

    def log_message(self, fmt, *args):  # keep the terminal quiet
        pass

    def _host_ok(self) -> bool:
        """Refuse requests that do not come from our own page (DNS rebinding, other sites)."""
        host = (self.headers.get("Host") or "").split(":")[0]
        if host not in ("127.0.0.1", "localhost"):
            return False
        origin = self.headers.get("Origin")
        return origin is None or origin in (f"http://127.0.0.1:{self.port}", f"http://localhost:{self.port}")

    def _send(self, status: int, body: bytes, kind: str, extra: dict | None = None):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, data, status: int = 200):
        self._send(status, json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def _error(self, message: str, status: int = 400):
        self._json({"error": message}, status)

    def _body(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if length > 5_000_000:
            raise ToolError("request too large")
        data = json.loads(self.rfile.read(length) or b"{}")
        if not isinstance(data, dict):
            raise ToolError("expected a JSON object")
        return data

    # ----------------------------------------------------------------- routes

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        if not self._host_ok():
            return self._error("forbidden", 403)
        url = urlparse(self.path)
        query = {k: v[0] for k, v in parse_qs(url.query).items()}
        try:
            if url.path == "/":
                html = PAGE.read_text(encoding="utf-8").replace("{{version}}", __version__)
                self._send(200, html.encode("utf-8"), "text/html; charset=utf-8",
                           {"Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline';"
                            " script-src 'self' 'unsafe-inline'; img-src 'self' data:; media-src 'self'"})  # fmt: skip
            elif url.path == "/api/info":
                self._json(self.info())
            elif url.path == "/api/scene":
                path = self.studio.scene_path(query.get("project", ""))
                self._json({"text": path.read_text(encoding="utf-8"), "example": "examples" in path.parts})
            elif url.path == "/api/job":
                job = self.jobs.get(query.get("id", ""))
                self._json(job) if job else self._error("unknown job", 404)
            elif url.path.startswith("/files/"):
                self.file(unquote(url.path[len("/files/") :]))
            else:
                self._error("not found", 404)
        except ToolError as exc:
            self._error(str(exc))

    def do_POST(self):
        if not self._host_ok():
            return self._error("forbidden", 403)
        routes = {
            "/api/prompt": self.prompt,
            "/api/import": self.import_answer,
            "/api/save": self.save,
            "/api/check": self.check,
            "/api/preview": self.preview,
            "/api/render": self.render,
        }
        route = routes.get(urlparse(self.path).path)
        if route is None:
            return self._error("not found", 404)
        try:
            self._json(route(self._body()))
        except (ToolError, json.JSONDecodeError) as exc:
            self._error(str(exc))

    # ----------------------------------------------------------------- API

    def info(self) -> dict:
        projects = []
        for path in self.studio._scene_files():
            try:
                title = json.loads(path.read_text(encoding="utf-8")).get("title", "")
            except (OSError, json.JSONDecodeError):
                title = ""
            kind = "example" if path.parent.parent == self.studio.examples else "project"
            projects.append({"name": path.parent.name, "title": title, "kind": kind})
        cast = []
        for name in characters.builtin_names():
            try:
                cast.append({"name": name, "description": characters.find(name).description})
            except characters.CharacterError:
                continue
        return {
            "version": __version__,
            "projects": projects,
            "themes": list(themes.THEMES),
            "characters": cast,
            "languages": [{"code": c, "name": lang.name} for c, lang in languages.LANGUAGES.items()],
            "chat_apps": CHAT_APPS,
        }

    def prompt(self, body: dict) -> dict:
        seconds = body.get("seconds")
        text = guide.prompt(
            body.get("topic") or None,
            body.get("language") or None,
            body.get("theme") or None,
            int(seconds) if seconds else None,
            body.get("cast") or None,
        )
        return {"prompt": text}

    def import_answer(self, body: dict) -> dict:
        try:
            spec = importer.extract_json(body.get("text", ""))
        except importer.SceneTextError as exc:
            raise ToolError(str(exc)) from None
        name = body.get("name") or None
        path = importer.save_project(spec, name, force=bool(name), projects_dir=self.studio.projects)
        return self._report(path)

    def save(self, body: dict) -> dict:
        path = self.studio.scene_path(body.get("project", ""), must_exist=False)
        if path.parent.parent == self.studio.examples:
            raise ToolError("this is a bundled example: import it under another name to change it")
        try:
            spec = json.loads(body.get("text", ""))
        except json.JSONDecodeError as exc:
            raise ToolError(f"invalid JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}") from None
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(schema.dump(schema.normalize(spec)), encoding="utf-8")
        return self._report(path)

    def _report(self, path: Path) -> dict:
        spec = json.loads(path.read_text(encoding="utf-8"))
        issues = schema.validate(spec, path.parent)
        has_errors = any(i.level == "error" for i in issues)
        return {
            "project": path.parent.name,
            "text": path.read_text(encoding="utf-8"),
            "issues": _issues(issues),
            "fix_message": guide.errors_message(issues) if has_errors else "",
        }

    def check(self, body: dict) -> dict:
        project = body.get("project", "")
        path = self.studio.scene_path(project)
        issues = schema.validate(json.loads(path.read_text(encoding="utf-8")), path.parent)
        if any(i.level == "error" for i in issues):
            return {"ok": False, "issues": _issues(issues), "fix_message": guide.errors_message(issues)}
        try:
            film = self.studio.film(project)
        except ToolError as exc:
            message = str(exc)
            fix = (
                "Mimo Studio found these errors in the scene file. Fix them and send the whole JSON again:\n" + message
            )
            return {"ok": False, "issues": [{"level": "error", "where": "", "message": message}], "fix_message": fix}
        scenes = [{"start": round(s.start, 2), "decor": s.spec.get("decor")} for s in film.scenes]
        return {"ok": True, "duration": round(film.duration, 2), "voice": film.voice, "scenes": scenes,
                "issues": _issues(film.warnings)}  # fmt: skip

    def preview(self, body: dict) -> dict:
        film = self.studio.film(body.get("project", ""), body.get("theme") or None)
        out = film.dir / "review" / f"sheet-{film.theme.name}.jpg"
        out.parent.mkdir(parents=True, exist_ok=True)
        film.sheet(out, step=float(body.get("step") or 1.0))
        return {"image": _file_url(self.studio, out), "duration": round(film.duration, 2)}

    def render(self, body: dict) -> dict:
        project = body.get("project", "")
        self.studio.scene_path(project)  # fail early on a bad name
        return {"job": self.jobs.start(self.studio, project, body.get("theme") or None)}

    # ----------------------------------------------------------------- files

    def file(self, rel: str):
        kind, _, rest = rel.partition("/")
        folder = {"projects": self.studio.projects, "examples": self.studio.examples}.get(kind)
        if folder is None or not re.fullmatch(r"[\w .\-/]+", rest) or ".." in rest.split("/"):
            return self._error("not found", 404)
        path = (folder / rest).resolve()
        if folder.resolve() not in path.parents or path.suffix.lower() not in SERVED or not path.is_file():
            return self._error("not found", 404)
        kind = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        size = path.stat().st_size
        match = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range") or "")
        if match and (match.group(1) or match.group(2)):
            if match.group(1):
                start = int(match.group(1))
                end = min(int(match.group(2) or size - 1), size - 1)
            else:  # the last N bytes
                start, end = max(0, size - int(match.group(2))), size - 1
            if start > end:
                return self._send(416, b"", kind, {"Content-Range": f"bytes */{size}"})
            with path.open("rb") as f:
                f.seek(start)
                data = f.read(end - start + 1)
            return self._send(
                206, data, kind, {"Content-Range": f"bytes {start}-{end}/{size}", "Accept-Ranges": "bytes"}
            )
        self._send(200, path.read_bytes(), kind, {"Accept-Ranges": "bytes"})


def make_server(port: int = 8765, studio: Studio | None = None) -> ThreadingHTTPServer:
    """A studio server on 127.0.0.1 (``port`` 0 picks a free port)."""
    studio = studio or Studio()
    studio.projects.mkdir(parents=True, exist_ok=True)
    handler = type("StudioHandler", (Handler,), {"studio": studio, "jobs": Jobs(), "port": port})
    httpd = ThreadingHTTPServer(("127.0.0.1", port), handler)
    handler.port = httpd.server_address[1]
    return httpd


def serve(port: int = 8765, open_browser: bool = True, studio: Studio | None = None):
    """Run the studio until Ctrl-C."""
    try:
        httpd = make_server(port, studio)
    except OSError as exc:
        raise SystemExit(f"Port {port} is busy ({exc.strerror}): try  mimo studio --port {port + 1}") from None
    url = f"http://127.0.0.1:{httpd.server_address[1]}/"
    print(f"Mimo Studio is open at {url}  (Ctrl-C to stop)")
    if open_browser:
        threading.Timer(0.5, webbrowser.open, (url,)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        httpd.server_close()
