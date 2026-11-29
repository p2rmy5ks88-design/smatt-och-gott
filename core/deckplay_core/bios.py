"""Find the user's own BIOS dumps anywhere in a folder, recognise them by hash and put
them where the emulators look. File names don't matter: "my ps1 bios (1).bin" still works.
"""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path

from .hashing import hash_file
from .paths import Layout

MAX_BIOS_SIZE = 64 * 1024 * 1024  # skip big files (games, firmware) to keep scans fast


@dataclass
class ScanReport:
    found: dict[str, list[tuple[Path, dict]]] = field(default_factory=dict)  # system -> matches
    missing_required: list[dict] = field(default_factory=list)
    scanned: int = 0

    def as_dict(self) -> dict:
        return {
            "scanned": self.scanned,
            "found": {s: [{"source": str(p), "file": e["file"], "region": e["region"]}
                          for p, e in m] for s, m in self.found.items()},
            "missing_required": [{"system": e["system"], "file": e["file"]}
                                 for e in self.missing_required],
        }


class BiosDB:
    def __init__(self, entries: list[dict]):
        self.entries = entries
        self._by_md5 = {e["md5"].lower(): e for e in entries}

    @classmethod
    def load(cls, path: str | Path | None = None) -> "BiosDB":
        if path is None:
            text = resources.files("deckplay_core").joinpath("data/known_bios.json").read_text()
        else:
            text = Path(path).read_text()
        return cls(json.loads(text)["bios"])

    def identify(self, path: str | Path) -> dict | None:
        return self._by_md5.get(hash_file(path, ("md5",))["md5"])

    def scan(self, folder: str | Path, layout: Layout | None = None) -> ScanReport:
        report = ScanReport()
        seen: set[str] = set()
        for path in sorted(Path(folder).rglob("*")):
            if not path.is_file() or path.is_symlink():
                continue
            if path.stat().st_size > MAX_BIOS_SIZE:
                continue
            report.scanned += 1
            entry = self.identify(path)
            if entry and entry["md5"] not in seen:
                seen.add(entry["md5"])
                report.found.setdefault(entry["system"], []).append((path, entry))

        installed = set()
        if layout is not None:
            installed = {e["md5"] for e in self.entries if (layout.bios / e["file"]).is_file()}
        # A system is covered when any one of its BIOS files is present (any region works).
        have = seen | installed
        covered = {e["system"] for e in self.entries if e["md5"] in have}
        report.missing_required = [e for e in self.entries
                                   if e["required"] and e["system"] not in covered]
        return report

    @staticmethod
    def install(report: ScanReport, layout: Layout) -> list[Path]:
        """Copy every recognised file into bios/ under its canonical name. Never overwrites."""
        layout.bios.mkdir(parents=True, exist_ok=True)
        copied = []
        for matches in report.found.values():
            for src, entry in matches:
                dest = layout.bios / entry["file"]
                if not dest.exists():
                    shutil.copyfile(src, dest)
                    copied.append(dest)
        return copied
