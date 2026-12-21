"""Painted sets for the ``cinema`` theme, from a short description.

``"backdrop": "an abandoned train station at night, moonlight through broken windows"`` becomes a
picture in ``projects/<name>/backdrops/``. A file name (``"backdrop": "station.jpg"``) uses your own
picture instead. Descriptions are sent to the picture service; nothing else is.

Services: ``free`` (Pollinations, no account; small pictures with its logo in a corner) or
``higgsfield`` (the official command line, spends the user's own credits, never picked by itself).
A picture that cannot be made is replaced by the built-in decor, so a video never fails for that.
"""

from __future__ import annotations

import hashlib
import io
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from PIL import Image

STYLE = (
    "cinematic painted animation background, volumetric light, atmospheric depth, rich detail, "
    "wide empty floor in the lower third, eye level, no people, no characters, no text"
)
FREE_URL = "https://image.pollinations.ai/prompt/"
IMAGE_FILE = re.compile(r"^[\w\-. /]+\.(jpe?g|png|webp)$", re.I)


def target(description: str, folder) -> Path:
    """Where the picture for ``description`` is, or will be."""
    folder = Path(folder)
    if IMAGE_FILE.match(description):
        return folder / description
    digest = hashlib.sha256(description.strip().encode("utf-8")).hexdigest()[:12]
    return folder / "backdrops" / f"{digest}.jpg"


def _free(description: str) -> bytes:
    prompt = urllib.parse.quote(f"{description.strip()}, {STYLE}"[:900], safe="")
    seed = int(hashlib.sha256(description.encode("utf-8")).hexdigest()[:6], 16)
    url = f"{FREE_URL}{prompt}?width=1080&height=1920&seed={seed}"
    request = urllib.request.Request(url, headers={"User-Agent": "MimoStudio"})
    with urllib.request.urlopen(request, timeout=75) as response:
        return response.read(20_000_000)


def _higgsfield(description: str) -> bytes:
    from mimo import higgsfield

    return higgsfield.picture(f"{description.strip()}, {STYLE}")


SERVICES = {"free": _free, "higgsfield": _higgsfield}


def paint(description: str, folder, service: str = "free", tries: int = 4) -> Path | None:
    """The picture for ``description``, made once and kept; None when the service cannot be reached.

    The free service paints one picture every 45 seconds per network and says how long to wait: that is respected.
    """
    path = target(description, folder)
    if path.exists():
        return path
    if IMAGE_FILE.match(description) or service == "none":
        return None
    for attempt in range(tries):
        try:
            image = Image.open(io.BytesIO(SERVICES[service](description))).convert("RGB")
        except (OSError, ValueError, RuntimeError) as exc:
            busy = isinstance(exc, urllib.error.HTTPError) and exc.code in (402, 429, 500, 502, 503)
            if attempt + 1 == tries or not busy:
                return None
            time.sleep(_pause(exc))
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        draft = path.with_suffix(".part")
        image.save(draft, "JPEG", quality=94)
        draft.replace(path)
        return path
    return None


def _pause(exc: urllib.error.HTTPError) -> float:
    """How long the service asks to wait, in seconds."""
    try:
        found = re.search(r"[Rr]etry after (\d+)", exc.read(2000).decode("utf-8", "replace"))
    except (OSError, AttributeError):
        found = None
    return min(60.0, int(found.group(1)) + 1.0) if found else 15.0


def wanted(spec: dict) -> list[str]:
    """The descriptions a scene file asks for, each one once."""
    found = [s.get("backdrop") for s in spec.get("scenes") or [] if isinstance(s, dict)]
    return list(dict.fromkeys(d for d in found if isinstance(d, str) and d.strip()))
