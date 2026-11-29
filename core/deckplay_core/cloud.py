"""Cloud saves with rclone (bundled). One remote named "deckplay".

Sync copies both ways and the newer copy of each file wins. A backup is always taken
first, so any surprise can be undone with `restore`. Saves from DeckPlay's folder and
emulator save folders outside it (PS3) are included.
"""

from __future__ import annotations

import json
import os
import subprocess
import time
from pathlib import Path

from .backup import create_backup
from .paths import Layout

REMOTE = "deckplay"
REMOTE_ROOT = "DeckPlay"
STATE = ".cloud.json"
PROVIDERS = {
    # key: (rclone type, extra key=value options, label)
    "gdrive": ("drive", ["scope=drive.file"], "Google Drive"),
    "dropbox": ("dropbox", [], "Dropbox"),
    "folder": ("alias", [], "A folder (network drive, SD card...)"),
}


def _rclone() -> str:
    return os.environ.get("DECKPLAY_RCLONE", "rclone")


def _run(args: list[str], run=subprocess.run, timeout: int = 1800) -> tuple[int, str]:
    try:
        p = run([_rclone(), *args], capture_output=True, text=True, timeout=timeout, check=False)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except subprocess.TimeoutExpired:
        return -1, "timed out"
    except OSError as e:
        return -2, str(e)


def status(layout: Layout, run=subprocess.run) -> dict:
    code, out = _run(["listremotes"], run, timeout=60)
    connected = code == 0 and f"{REMOTE}:" in out.split()
    state = {}
    try:
        state = json.loads((layout.root / STATE).read_text())
    except (OSError, ValueError):
        pass
    return {"ok": code == 0, "connected": connected, "provider": state.get("provider"),
            "last_sync": state.get("last_sync"),
            "providers": {k: v[2] for k, v in PROVIDERS.items()},
            **({} if code == 0 else {"error": out[-300:]})}


def connect(layout: Layout, provider: str, folder: str | None = None, run=subprocess.run) -> dict:
    """For Google Drive / Dropbox rclone opens the browser to sign in and waits."""
    if provider not in PROVIDERS:
        return {"ok": False, "error": f"Choose one of: {', '.join(PROVIDERS)}"}
    kind, options, label = PROVIDERS[provider]
    if provider == "folder":
        if not folder or not Path(folder).is_dir():
            return {"ok": False, "error": "Pick an existing folder"}
        options = [f"remote={folder}"]
    code, out = _run(["config", "create", REMOTE, kind, *options], run, timeout=900)
    if code != 0:
        return {"ok": False, "error": f"Couldn't connect to {label}: {out[-300:]}"}
    _save_state(layout, {"provider": provider})
    return {"ok": True, "provider": provider}


def disconnect(layout: Layout, run=subprocess.run) -> dict:
    code, out = _run(["config", "delete", REMOTE], run, timeout=60)
    (layout.root / STATE).unlink(missing_ok=True)
    return {"ok": code == 0, **({} if code == 0 else {"error": out[-300:]})}


def _save_state(layout: Layout, values: dict) -> None:
    path = layout.root / STATE
    state = {}
    try:
        state = json.loads(path.read_text())
    except (OSError, ValueError):
        pass
    state.update(values)
    layout.root.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state))


def sync(layout: Layout, extras: dict[str, Path] | None = None, run=subprocess.run) -> dict:
    if not status(layout, run)["connected"]:
        return {"ok": False, "error": "Connect a cloud account first"}
    backup = create_backup(layout, "before-cloud-sync", extras=extras)
    pairs = [(layout.saves, "saves"), (layout.states, "states")]
    pairs += [(p, f"extra/{name}") for name, p in (extras or {}).items()]
    flags = ["--update", "--exclude", "*.part", "--exclude", "*.tmp", "--create-empty-src-dirs"]
    for local, name in pairs:
        local.mkdir(parents=True, exist_ok=True)
        remote = f"{REMOTE}:{REMOTE_ROOT}/{name}"
        code, out = _run(["mkdir", remote], run, timeout=120)  # empty folders aren't created by copy
        if code != 0:
            return {"ok": False, "error": f"Couldn't reach the cloud folder: {out[-300:]}",
                    "backup": str(backup) if backup else None}
        for src, dst in ((str(local), remote), (remote, str(local))):
            code, out = _run(["copy", src, dst, *flags], run)
            if code != 0:
                return {"ok": False, "error": f"Sync stopped ({name}): {out[-300:]}",
                        "backup": str(backup) if backup else None}
    when = time.time()
    _save_state(layout, {"last_sync": when})
    return {"ok": True, "last_sync": when, "backup": str(backup) if backup else None}
