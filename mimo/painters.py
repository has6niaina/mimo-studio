"""The services that paint the sets, besides the free one without an account.

* ``cloudflare``: FLUX.2 on Workers AI, with the user's free Cloudflare account (10,000 "neurons" a day, about 60
  pictures; a free account is refused beyond that, never charged).
* ``gemini``: Nano Banana, with the user's Gemini key. Google charges for each picture.
* ``higgsfield``: the user's Higgsfield credits.

The paid ones are used only when the user turned them on in the studio, which shows the price.
"""

from __future__ import annotations

import base64
import json
import re
import urllib.request
import uuid

from mimo import brains

FLUX = "@cf/black-forest-labs/flux-2-klein-4b"
GEMINI = "gemini-nano-banana-3"
GEMINI_PRICE = 0.034  # dollars per picture
SIZE = (768, 1360)
PAID = ("gemini", "higgsfield")


def _open(url: str, data: bytes, headers: dict) -> dict:
    request = urllib.request.Request(url, data=data, headers={"User-Agent": "MimoStudio", **headers})
    with urllib.request.urlopen(request, timeout=120) as response:
        return json.loads(response.read(40_000_000))


def cloudflare(prompt: str) -> bytes:
    account, token = brains.settings().get("cloudflare_account", ""), brains.key("cloudflare")
    if not token or not re.fullmatch(r"[0-9a-f]{32}", account):
        raise RuntimeError("Cloudflare is not connected")
    mark = uuid.uuid4().hex
    fields = {"prompt": prompt[:2000], "width": SIZE[0], "height": SIZE[1]}
    parts = [f'--{mark}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n' for k, v in fields.items()]
    data = _open(
        f"https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/{FLUX}",
        ("".join(parts) + f"--{mark}--\r\n").encode("utf-8"),
        {"Authorization": f"Bearer {token}", "Content-Type": f"multipart/form-data; boundary={mark}"},
    )
    return base64.b64decode((data.get("result") or data)["image"])


def gemini(prompt: str) -> bytes:
    key = brains.key("gemini")
    if not key:
        raise RuntimeError("Gemini is not connected")
    body = {
        "model": GEMINI,
        "input": [{"type": "text", "text": prompt}],
        "response_format": {"type": "image", "mime_type": "image/jpeg", "aspect_ratio": "9:16", "image_size": "1K"},
    }
    data = _open(
        "https://generativelanguage.googleapis.com/v1beta/interactions",
        json.dumps(body).encode("utf-8"),
        {"x-goog-api-key": key, "Content-Type": "application/json", "Api-Revision": "2026-05-20"},
    )
    found = _largest(data)
    if not found:
        raise RuntimeError("Gemini sent no picture")
    return base64.b64decode(found)


def _largest(data) -> str:
    """The longest base64 ``data`` field, at any depth: the picture of the answer."""
    best = ""
    for key, value in data.items() if isinstance(data, dict) else enumerate(data) if isinstance(data, list) else []:
        found = value if key == "data" and isinstance(value, str) else _largest(value)
        best = max(best, found, key=len)
    return best


def higgsfield(prompt: str) -> bytes:
    from mimo import higgsfield as service

    return service.picture(prompt)


def pick(wish: str | None) -> str:
    """The painter to use: a paid one only if it is ``wish``, else the best free one that is ready."""
    if wish == "higgsfield" or (wish == "gemini" and brains.key("gemini")):
        return wish
    return "cloudflare" if wish != "free" and brains.key("cloudflare") else "free"


def available() -> list[dict]:
    """The painters except Higgsfield, whose status takes a few seconds (see :mod:`mimo.higgsfield`)."""
    return [
        {"id": "cloudflare", "ready": bool(brains.key("cloudflare"))},
        {"id": "gemini", "ready": bool(brains.key("gemini")), "price": GEMINI_PRICE},
        {"id": "free", "ready": True},
    ]
