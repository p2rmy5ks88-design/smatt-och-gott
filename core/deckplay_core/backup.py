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


def create_backup(layout: Layout, reason: str = "manual", keep: int = KEEP,
                  extras: dict[str, Path] | None = None) -> Path | None:
    """extras: emulator save folders outside ~/DeckPlay, e.g. RPCS3's savedata."""
    sources = [(layout.root / d, d) for d in BACKED_UP if (layout.root / d).is_dir()]
    sources += [(p, f"extra/{name}") for name, p in (extras or {}).items() if p.is_dir()]
    if not any(any(p.rglob("*")) for p, _ in sources):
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
        for src, arcname in sources:
            tar.add(src, arcname=arcname)
    tmp.replace(dest)
    for old in list_backups(layout)[:-keep]:
        old.unlink()
    return dest


def _safe_members(tar: tarfile.TarFile, extras: dict[str, Path]):
    for m in tar.getmembers():
        p = PurePosixPath(m.name)
        if p.is_absolute() or ".." in p.parts:
            raise ValueError(f"unsafe path in backup: {m.name}")
        ok_extra = p.parts[0] == "extra" and (len(p.parts) == 1 or p.parts[1] in extras)
        if p.parts[0] not in BACKED_UP and not ok_extra:
            raise ValueError(f"unsafe path in backup: {m.name}")
        if not (m.isfile() or m.isdir()):
            raise ValueError(f"unexpected entry in backup: {m.name}")
        yield m


def _target(layout: Layout, name: str, extras: dict[str, Path]) -> Path | None:
    parts = PurePosixPath(name).parts
    if parts[0] != "extra":
        return layout.root.joinpath(*parts)
    if len(parts) == 1:
        return None
    return extras[parts[1]].joinpath(*parts[2:])


def restore_backup(layout: Layout, backup: Path,
                   extras: dict[str, Path] | None = None) -> Path | None:
    """Replace saves/states (and emulator save folders) with the backup's contents.
    Returns the safety backup taken first."""
    backup = Path(backup)
    extras = extras or {}
    with tarfile.open(backup, "r:gz") as tar:
        members = list(_safe_members(tar, extras))  # validate before touching files
        safety = create_backup(layout, "before-restore", keep=KEEP + 1, extras=extras)
        in_backup = {PurePosixPath(m.name).parts[1] for m in members
                     if m.name.startswith("extra/") and len(PurePosixPath(m.name).parts) > 1}
        targets = [layout.root / d for d in BACKED_UP] + [extras[n] for n in in_backup]
        for target in targets:
            if target.is_dir():
                for p in sorted(target.rglob("*"), reverse=True):
                    p.unlink() if p.is_file() or p.is_symlink() else p.rmdir()
        for m in members:
            dest = _target(layout, m.name, extras)
            if dest is None:
                continue
            if m.isdir():
                dest.mkdir(parents=True, exist_ok=True)
            else:
                dest.parent.mkdir(parents=True, exist_ok=True)
                with tar.extractfile(m) as src, open(dest, "wb") as out:
                    out.write(src.read())
    return safety


def backup_if_new_version(layout: Layout, version: str,
                          extras: dict[str, Path] | None = None) -> Path | None:
    """Call at startup. Backs up once per new DeckPlay version."""
    marker = layout.root / VERSION_FILE
    previous = marker.read_text().strip() if marker.exists() else None
    result = None
    if previous is not None and previous != version:
        result = create_backup(layout, f"update-{previous}-to-{version}", extras=extras)
    layout.root.mkdir(parents=True, exist_ok=True)
    marker.write_text(version)
    return result
