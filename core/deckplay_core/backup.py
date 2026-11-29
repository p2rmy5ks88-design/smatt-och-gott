"""Backups of saves and save states, so an update can never cost anyone their progress.

A backup is taken automatically the first time a new DeckPlay version runs (before any
game starts on it), plus on demand. The newest 5 are kept. Restoring first backs up the
current state, so a restore can itself be undone.
"""

from __future__ import annotations

import tarfile
import time
from pathlib import Path, PurePosixPath

from .paths import Layout

KEEP = 5
BACKED_UP = ("saves", "states")
VERSION_FILE = ".deckplay-version"


def list_backups(layout: Layout) -> list[Path]:
    if not layout.backups.is_dir():
        return []
    return sorted(layout.backups.glob("deckplay-*.tar.gz"))


def create_backup(layout: Layout, reason: str = "manual", keep: int = KEEP) -> Path | None:
    sources = [layout.root / d for d in BACKED_UP if (layout.root / d).is_dir()]
    if not any(any(p.rglob("*")) for p in sources):
        return None  # nothing to protect yet
    layout.backups.mkdir(parents=True, exist_ok=True)
    now = time.time()
    stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(now)) + f"{int(now * 1e6) % 1_000_000:06d}"
    safe_reason = "".join(c if c.isalnum() else "-" for c in reason)[:30]
    dest = layout.backups / f"deckplay-{stamp}-{safe_reason}.tar.gz"
    n = 1
    while dest.exists():
        dest = layout.backups / f"deckplay-{stamp}-{safe_reason}-{n}.tar.gz"
        n += 1
    tmp = dest.with_name(dest.name + ".part")
    with tarfile.open(tmp, "w:gz") as tar:
        for src in sources:
            tar.add(src, arcname=src.name)
    tmp.replace(dest)
    for old in list_backups(layout)[:-keep]:
        old.unlink()
    return dest


def _safe_members(tar: tarfile.TarFile):
    for m in tar.getmembers():
        p = PurePosixPath(m.name)
        if p.is_absolute() or ".." in p.parts or p.parts[0] not in BACKED_UP:
            raise ValueError(f"unsafe path in backup: {m.name}")
        if not (m.isfile() or m.isdir()):
            raise ValueError(f"unexpected entry in backup: {m.name}")
        yield m


def restore_backup(layout: Layout, backup: Path) -> Path | None:
    """Replace saves/states with the backup's contents. Returns the safety backup."""
    backup = Path(backup)
    with tarfile.open(backup, "r:gz") as tar:
        members = list(_safe_members(tar))  # validate everything before touching files
        safety = create_backup(layout, "before-restore", keep=KEEP + 1)
        for d in BACKED_UP:
            target = layout.root / d
            if target.is_dir():
                for p in sorted(target.rglob("*"), reverse=True):
                    p.unlink() if p.is_file() or p.is_symlink() else p.rmdir()
        for m in members:
            dest = layout.root / m.name
            if m.isdir():
                dest.mkdir(parents=True, exist_ok=True)
            else:
                dest.parent.mkdir(parents=True, exist_ok=True)
                with tar.extractfile(m) as src, open(dest, "wb") as out:
                    out.write(src.read())
    return safety


def backup_if_new_version(layout: Layout, version: str) -> Path | None:
    """Call at startup. Backs up once per new DeckPlay version."""
    marker = layout.root / VERSION_FILE
    previous = marker.read_text().strip() if marker.exists() else None
    result = None
    if previous is not None and previous != version:
        result = create_backup(layout, f"update-{previous}-to-{version}")
    layout.root.mkdir(parents=True, exist_ok=True)
    marker.write_text(version)
    return result
