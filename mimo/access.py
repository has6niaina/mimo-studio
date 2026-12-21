"""The access code that protects the studio when it is reached from outside this computer (``mimo studio --online``).

The studio itself only listens on 127.0.0.1. A tunnel, such as Cloudflare's, brings the requests of other devices to
it; those need the code first, and never get to the settings, the keys or the paid services.
"""

from __future__ import annotations

import hmac
import secrets
import threading
import time
from http.cookies import CookieError, SimpleCookie

COOKIE = "__Host-mimo"
LETTERS = "abcdefghjkmnpqrstuvwxyz23456789"  # without the ones that look alike
TRIES, PAUSE = 8, 60.0  # wrong codes allowed per minute, for everybody together
LASTS = 7 * 24 * 3600  # seconds a device stays signed in
FORWARDED = ("Cf-Connecting-Ip", "Cf-Ray", "X-Forwarded-For", "X-Forwarded-Host", "Forwarded")
# Only from this computer: settings, keys, and what opens windows on its screen.
LOCAL_ONLY = {"/api/connect", "/api/key", "/api/reveal", "/api/capcut", "/api/higgsfield"}

PAGE = """<!doctype html><html lang="en"><meta charset="utf-8"><title>Mimo Studio</title>
<meta name="viewport" content="width=device-width, initial-scale=1"><meta name="robots" content="noindex">
<style>body{{margin:0;min-height:100vh;display:grid;place-items:center;background:#17181c;color:#f4f4f6;
font:17px/1.5 system-ui,sans-serif}}form{{display:grid;gap:14px;width:min(320px,86vw)}}h1{{margin:0;font-size:26px}}
input,button{{font:inherit;padding:12px 14px;border-radius:12px;border:1px solid #3a3c44;background:#22242a;
color:inherit}}
button{{background:#ef8160;color:#17181c;font-weight:700;border:0}}p{{margin:0;color:#ff9d80;min-height:1.5em}}</style>
<form method="post" action="/login"><h1>Mimo Studio</h1><label for="code">Code</label>
<input id="code" name="code" type="password" autocomplete="current-password" required autofocus>
<button>OK</button><p>{message}</p></form></html>"""


class Access:
    """One code, and the devices that gave it."""

    def __init__(self, code: str | None = None):
        if code and len(code) < 16:
            raise ValueError("the access code needs at least 16 characters")
        self.code = (code or "").strip().lower() or "-".join(
            "".join(secrets.choice(LETTERS) for _ in range(5)) for _ in range(4)
        )
        self._devices: dict[str, float] = {}
        self._wrong: list[float] = []
        self._lock = threading.Lock()

    def enter(self, code: str) -> str | None:
        """The cookie for a device that gave the right code, else None."""
        now = time.time()
        with self._lock:
            self._wrong = [t for t in self._wrong if now - t < PAUSE]
            if len(self._wrong) >= TRIES:
                return None
            if not hmac.compare_digest(code.strip().lower().encode("utf-8"), self.code.encode("utf-8")):
                self._wrong.append(now)
                return None
            token = secrets.token_urlsafe(32)
            self._devices = {t: end for t, end in self._devices.items() if end > now}
            self._devices[token] = now + LASTS
        return f"{COOKIE}={token}; Path=/; Max-Age={LASTS}; HttpOnly; Secure; SameSite=Strict"

    def knows(self, cookies: str | None) -> bool:
        try:
            found = SimpleCookie(cookies or "").get(COOKIE)
        except CookieError:
            return False
        with self._lock:
            return bool(found) and self._devices.get(found.value, 0) > time.time()
