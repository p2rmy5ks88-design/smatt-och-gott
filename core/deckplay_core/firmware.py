"""Check and install console firmware the user supplies (or downloads from Sony)."""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass
from importlib import resources
from pathlib import Path

from .hashing import hash_file
from .paths import Layout
from .pup import read_pup


@dataclass(frozen=True)
class FirmwareResult:
    path: Path
    status: str               # "verified", "unsupported", "unknown_version", "not_firmware"
    system: str | None
    version: str | None
    entry: dict | None
    method: str = "hash"      # "hash" = known fingerprint, "header" = Sony download, header-checked

    @property
    def ok(self) -> bool:
        return self.status == "verified"

    def as_dict(self) -> dict:
        return {"path": str(self.path), "status": self.status, "system": self.system,
                "version": self.version, "check": self.method}


class FirmwareDB:
    def __init__(self, entries: list[dict]):
        self.entries = entries
        self._by_sha = {e["sha256"].lower(): e for e in entries}
        self._sizes = {e["size"] for e in entries if e.get("size")}

    @classmethod
    def load(cls, path: str | Path | None = None) -> "FirmwareDB":
        if path is None:
            text = resources.files("deckplay_core").joinpath("data/known_firmware.json").read_text()
        else:
            text = Path(path).read_text()
        return cls(json.loads(text)["firmware"])

    def check(self, path: str | Path) -> FirmwareResult:
        path = Path(path)
        info = read_pup(path)
        if info.platform == "unknown":
            return FirmwareResult(path, "not_firmware", None, None, None)
        # Only hash files whose size matches a known release: hashing 300 MB is slow on a Deck.
        if path.stat().st_size in self._sizes:
            sha = hash_file(path, ("sha256",))["sha256"]
            entry = self._by_sha.get(sha)
            if entry and not entry.get("emulator"):
                return FirmwareResult(path, "unsupported", entry["system"], entry["version"], None)
            if entry:
                return FirmwareResult(path, "verified", entry["system"], entry["version"], entry)
        return FirmwareResult(path, "unknown_version", info.platform, info.version, None)

    @staticmethod
    def install_into_emulator(dest: Path, which=shutil.which, run=None) -> str:
        """Hand verified PS3 firmware to RPCS3 so users never open RPCS3's own menus."""
        import subprocess
        run = run or subprocess.run
        if which("rpcs3") is None:
            return "skipped: rpcs3 not found"
        proc = run(["rpcs3", "--installfw", str(dest)], check=False)
        return "ok" if proc.returncode == 0 else f"failed: rpcs3 exited {proc.returncode}"

    def install(self, result: FirmwareResult, layout: Layout) -> Path:
        """Copy verified firmware into the shared folder, named the way emulators expect."""
        if not result.ok or result.entry is None:
            raise ValueError(f"refusing to install unverified firmware: {result.path}")
        dest = layout.firmware / result.entry["system"] / result.entry["file"]
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(result.path, dest)
        return dest
