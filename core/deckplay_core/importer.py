"""Import games from a USB stick, SD card or any folder into ~/DeckPlay/roms/<system>/.

The console is decided by file type (".sfc" -> SNES). Types several consoles share
(".chd", ".bin") are listed as skipped so the user can place them by hand. PS3 games are
folders (with PS3_GAME/ or USRDIR/) and are copied whole. Nothing is ever overwritten.
"""

from __future__ import annotations

import shutil
from dataclasses import dataclass, field
from pathlib import Path

from .launch import Launcher
from .paths import Layout


@dataclass
class ImportReport:
    copied: list[tuple[str, str]] = field(default_factory=list)   # (system, name)
    already_there: int = 0
    skipped_ambiguous: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        per_system: dict[str, int] = {}
        for system, _ in self.copied:
            per_system[system] = per_system.get(system, 0) + 1
        return {"ok": True, "copied": len(self.copied), "per_system": per_system,
                "already_there": self.already_there,
                "skipped_ambiguous": self.skipped_ambiguous[:50]}


def extension_map(launcher: Launcher) -> tuple[dict[str, str], set[str]]:
    owners: dict[str, set[str]] = {}
    for system, cfg in launcher.systems.items():
        if not cfg.get("packaged") or system == "ps3":
            continue
        for ext in cfg["extensions"]:
            if ext:
                owners.setdefault(ext.lower(), set()).add(system)
    unique = {e: next(iter(s)) for e, s in owners.items() if len(s) == 1}
    shared = {e for e, s in owners.items() if len(s) > 1}
    return unique, shared


def _ps3_root(folder: Path) -> bool:
    return (folder / "PS3_GAME" / "USRDIR" / "EBOOT.BIN").is_file() or \
        (folder / "USRDIR" / "EBOOT.BIN").is_file()


def import_games(source: str | Path, layout: Layout, launcher: Launcher | None = None) -> ImportReport:
    source = Path(source)
    launcher = launcher or Launcher.load(layout)
    unique, shared = extension_map(launcher)
    report = ImportReport()
    skip_inside: list[Path] = []

    for path in sorted(source.rglob("*")):
        if any(path.is_relative_to(p) for p in skip_inside):
            continue
        if path.is_symlink():
            continue
        if path.is_dir():
            if _ps3_root(path):
                dest = layout.roms / "ps3" / path.name
                skip_inside.append(path)
                if dest.exists():
                    report.already_there += 1
                else:
                    shutil.copytree(path, dest)
                    report.copied.append(("ps3", path.name))
            continue
        ext = path.suffix.lower()
        system = unique.get(ext)
        if system is None:
            if ext in shared:
                report.skipped_ambiguous.append(str(path.relative_to(source)))
            continue
        dest = layout.roms / system / path.name
        if dest.exists():
            report.already_there += 1
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        part = dest.with_name(dest.name + ".part")
        shutil.copyfile(path, part)
        part.replace(dest)
        report.copied.append((system, path.name))
        # The track files a .cue sheet names belong next to it
        if ext == ".cue":
            for name in cue_files(path):
                track = path.parent / name
                tdest = dest.parent / name
                if track.is_file() and not tdest.exists():
                    shutil.copyfile(track, tdest)
    return report


def cue_files(cue: Path) -> list[str]:
    """File names a .cue sheet refers to (FILE "x.bin" BINARY). Names only, never paths."""
    names = []
    for line in cue.read_text(errors="replace").splitlines():
        line = line.strip()
        if line.upper().startswith("FILE "):
            rest = line[5:].strip()
            name = rest[1:rest.index('"', 1)] if rest.startswith('"') and '"' in rest[1:] \
                else rest.rsplit(" ", 1)[0]
            name = Path(name).name
            if name and name not in names:
                names.append(name)
    return names
