"""Shared folder layout and storage detection.

Everything lives under one root (default ~/DeckPlay, or $DECKPLAY_HOME), so users
have a single place to drop games and BIOS files and a single place to back up.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

SYSTEMS = (
    "nes", "snes", "n64", "gb", "gbc", "gba", "nds", "3ds",
    "gc", "wii", "wiiu", "switch",
    "psx", "ps2", "psp", "psvita", "ps3",
    "genesis", "segacd", "saturn", "dreamcast",
    "xbox", "xbox360", "arcade", "dos",
)

TOP_LEVEL = ("roms", "bios", "firmware", "saves", "states", "screenshots", "backups")


@dataclass(frozen=True)
class Layout:
    root: Path

    @classmethod
    def default(cls) -> "Layout":
        env = os.environ.get("DECKPLAY_HOME")
        return cls(Path(env) if env else Path.home() / "DeckPlay")

    def __getattr__(self, name: str) -> Path:
        if name in TOP_LEVEL:
            return self.root / name
        raise AttributeError(name)

    def create(self) -> list[Path]:
        """Create every folder. Safe to run again; returns folders that were new."""
        created = []
        dirs = [self.root / d for d in TOP_LEVEL]
        dirs += [self.root / "roms" / s for s in SYSTEMS]
        for d in dirs:
            if not d.exists():
                d.mkdir(parents=True)
                created.append(d)
        return created


def find_removable_storage(media_root: str | Path = "/run/media") -> list[Path]:
    """Writable mounted SD cards / USB drives. SteamOS mounts them under /run/media."""
    root = Path(media_root)
    found: list[Path] = []
    try:
        if not root.is_dir():
            return []
        entries = sorted(root.iterdir())
    except OSError:
        return []
    # SteamOS: /run/media/<label> or /run/media/<user>/<label>. Anything unreadable
    # (other users' folders, half-mounted cards) is skipped, never an error.
    for entry in entries:
        try:
            candidates = [entry]
            if entry.is_dir() and not os.path.ismount(entry):
                candidates = sorted(p for p in entry.iterdir() if p.is_dir())
            for c in candidates:
                if c.is_dir() and os.access(c, os.W_OK):
                    found.append(c)
        except OSError:
            continue
    return found
