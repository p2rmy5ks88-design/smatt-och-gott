"""Cover art from SteamGridDB (free account + API key, set by the user).

Covers are saved as ~/DeckPlay/artwork/<system>/<rom file stem>.png|.jpg and shown by
the launcher. Steam sync copies them into Steam's grid folder so the Steam library
shows the same art. Games that already have a cover are skipped.
"""

from __future__ import annotations

import json
import urllib.parse
import urllib.request
from pathlib import Path

from .library import Game, list_games
from .paths import Layout

API = "https://www.steamgriddb.com/api/v2"
IMAGE_HOSTS = (".steamgriddb.com",)
MAX_IMAGE = 15 * 1024 * 1024
USER_AGENT = "DeckPlay/0.1.0"


class ArtworkError(Exception):
    pass


def art_dir(layout: Layout) -> Path:
    return layout.root / "artwork"


def art_stem(g: dict) -> str:
    """File name for a game's cover: the ROM's name, or the game folder's name for PS3."""
    path = Path(g["path"])
    if g["system"] == "ps3":
        for parent in path.parents:
            if parent.parent.name == "ps3":
                return parent.name
    return path.stem


def cover_path(layout: Layout, game: Game | dict) -> Path | None:
    g = game if isinstance(game, dict) else game.__dict__
    stem = art_stem(g)
    for ext in (".png", ".jpg"):
        p = art_dir(layout) / g["system"] / (stem + ext)
        if p.is_file():
            return p
    return None


def _get_json(url: str, key: str, opener) -> dict:
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {key}",
                                               "User-Agent": USER_AGENT})
    try:
        with opener(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            raise ArtworkError("SteamGridDB didn't accept the API key") from e
        raise ArtworkError(f"SteamGridDB error {e.code}") from e
    except (OSError, ValueError) as e:
        raise ArtworkError(f"Couldn't reach SteamGridDB: {e}") from e


def find_cover_url(title: str, key: str, opener=urllib.request.urlopen) -> str | None:
    term = urllib.parse.quote(title, safe="")
    found = _get_json(f"{API}/search/autocomplete/{term}", key, opener).get("data") or []
    if not found:
        return None
    grids = _get_json(f"{API}/grids/game/{found[0]['id']}?dimensions=600x900&types=static",
                      key, opener).get("data") or []
    return grids[0]["url"] if grids else None


def download(url: str, dest: Path, opener=urllib.request.urlopen) -> Path:
    host = urllib.parse.urlparse(url).hostname or ""
    if not host.endswith(IMAGE_HOSTS) or not url.startswith("https://"):
        raise ArtworkError(f"unexpected image address {host}")
    ext = ".jpg" if url.lower().endswith((".jpg", ".jpeg")) else ".png"
    dest = dest.with_suffix(ext)
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with opener(req, timeout=60) as resp:
        data = resp.read(MAX_IMAGE + 1)
    if len(data) > MAX_IMAGE:
        raise ArtworkError("image too large")
    if not (data.startswith(b"\x89PNG") or data.startswith(b"\xff\xd8")):
        raise ArtworkError("not a PNG or JPEG image")
    tmp = dest.with_name(dest.name + ".part")
    tmp.write_bytes(data)
    tmp.replace(dest)
    return dest


def fetch_missing(layout: Layout, key: str, opener=urllib.request.urlopen, limit: int = 500) -> dict:
    got, missing, failed = 0, [], []
    for g in list_games(layout)[:limit]:
        if cover_path(layout, g):
            continue
        try:
            url = find_cover_url(g.title, key, opener)
            if not url:
                missing.append(g.title)
                continue
            download(url, art_dir(layout) / g.system / art_stem(g.__dict__), opener)
            got += 1
        except ArtworkError as e:
            if "API key" in str(e):
                return {"ok": False, "error": str(e)}
            failed.append(f"{g.title}: {e}")
    return {"ok": True, "downloaded": got, "not_found": missing[:50], "failed": failed[:20]}
