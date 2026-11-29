"""Download PS3 / PS Vita firmware straight from Sony's update servers onto this device.

Nothing is mirrored: the file comes from Sony, only when the user agrees, and is checked
before it's installed:
  1. every request (including redirects) must stay on a Sony host (*.playstation.net);
  2. a known fingerprint is a full match; otherwise the file must have a valid PUP header
     for the right console, and must not be older than the newest version we know.
"""

from __future__ import annotations

import json
import re
import urllib.request
from importlib import resources
from pathlib import Path
from urllib.parse import urlparse

from .firmware import FirmwareDB, FirmwareResult
from .paths import Layout
from .pup import read_pup

MAX_SIZE = 512 * 1024 * 1024
CHUNK = 1024 * 1024


class DownloadError(Exception):
    pass


def load_sources() -> dict:
    text = resources.files("deckplay_core").joinpath("data/known_firmware.json").read_text()
    return json.loads(text)["sony_sources"]


def _version_tuple(v: str | None) -> tuple[int, ...]:
    return tuple(int(x) for x in re.findall(r"\d+", v or ""))


def _check_host(url: str, suffix: str) -> None:
    host = urlparse(url).hostname or ""
    if not (host == suffix.lstrip(".") or host.endswith(suffix)):
        raise DownloadError(f"refusing to download from {host or url}: not a Sony server")


def parse_ps3_update_list(text: str) -> str:
    """Sony's ps3-updatelist.txt has `...;CDN=<url>;...` entries. Return the first one."""
    m = re.search(r"CDN=(https?://[^;\s]+)", text)
    if not m:
        raise DownloadError("Sony's PS3 update list didn't contain a download link")
    return m.group(1)


def fetch(url: str, dest: Path, allowed_suffix: str, opener=urllib.request.urlopen,
          progress=None) -> Path:
    _check_host(url, allowed_suffix)
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    with opener(url, timeout=60) as resp:
        _check_host(resp.geturl(), allowed_suffix)  # redirects must stay on Sony too
        total = int(resp.headers.get("Content-Length") or 0)
        if total > MAX_SIZE:
            raise DownloadError("file is larger than any console firmware")
        done = 0
        with open(part, "wb") as out:
            while chunk := resp.read(CHUNK):
                done += len(chunk)
                if done > MAX_SIZE:
                    raise DownloadError("file is larger than any console firmware")
                out.write(chunk)
                if progress:
                    progress(done, total)
    part.replace(dest)
    return dest


def fetch_text(url: str, allowed_suffix: str, opener=urllib.request.urlopen) -> str:
    _check_host(url, allowed_suffix)
    with opener(url, timeout=30) as resp:
        _check_host(resp.geturl(), allowed_suffix)
        return resp.read(1024 * 1024).decode("utf-8", "replace")


def download_firmware(target: str, layout: Layout, opener=urllib.request.urlopen,
                      db: FirmwareDB | None = None, sources: dict | None = None,
                      progress=None) -> FirmwareResult:
    sources = sources or load_sources()
    if target not in sources or target.startswith("_") or target == "allowed_host_suffix":
        raise DownloadError(f"unknown firmware '{target}'. Choose: "
                            + ", ".join(k for k in sources if k[0] != "_" and k != "allowed_host_suffix"))
    src = sources[target]
    suffix = sources["allowed_host_suffix"]
    url = src.get("url") or parse_ps3_update_list(fetch_text(src["update_list"], suffix, opener))
    staging = layout.root / ".downloads" / src["file"]
    fetch(url, staging, suffix, opener, progress)

    db = db or FirmwareDB.load()
    result = db.check(staging)
    if not result.ok:
        info = read_pup(staging)
        too_old = src.get("min_version") and \
            _version_tuple(info.version) < _version_tuple(src["min_version"])
        if info.platform != src["platform"] or too_old:
            staging.unlink(missing_ok=True)
            raise DownloadError(f"the downloaded file isn't valid {src['platform']} firmware "
                                f"(found {info.platform} {info.version}); nothing was installed")
        system = src.get("system", src["platform"])
        entry = {"system": system, "file": src["file"], "version": info.version,
                 "emulator": "rpcs3" if system == "ps3" else "vita3k"}
        result = FirmwareResult(staging, "verified", system, info.version, entry, method="header")
    dest = db.install(result, layout)
    staging.unlink(missing_ok=True)
    return FirmwareResult(dest, "verified", result.system, result.version, result.entry,
                          method=result.method)
