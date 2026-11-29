"""Turn "play this game" into the right emulator command, and check it can run first.

Problems are reported as plain messages (missing BIOS, missing firmware, emulator not
installed) instead of the emulator opening and failing with a cryptic error.
"""

from __future__ import annotations

import json
import re
import os
import shutil
import subprocess
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path

from .paths import Layout

DEFAULT_LIBRETRO = "/app/lib/libretro"
_HOST = re.compile(r"^[A-Za-z0-9.-]{1,253}(:[0-9]{1,5})?$")


@dataclass
class LaunchPlan:
    system: str
    command: list[str]
    problems: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.problems

    def as_dict(self) -> dict:
        return {"system": self.system, "command": self.command, "ok": self.ok,
                "problems": self.problems, "notes": self.notes}


class Launcher:
    def __init__(self, systems: dict, layout: Layout, which=shutil.which, host_installed=None):
        self.systems = systems
        self.layout = layout
        self.which = which
        self.host_installed = host_installed

    @classmethod
    def load(cls, layout: Layout, path: str | Path | None = None, **kw) -> "Launcher":
        if path is None:
            text = resources.files("deckplay_core").joinpath("data/emulators.json").read_text()
        else:
            text = Path(path).read_text()
        return cls(json.loads(text)["systems"], layout, **kw)

    def guess_system(self, rom: Path) -> str | None:
        """Use the roms/<system>/ folder first, then the file extension."""
        try:
            rel = rom.resolve().relative_to(self.layout.roms.resolve())
            if rel.parts and rel.parts[0] in self.systems:
                return rel.parts[0]
        except ValueError:
            pass
        matches = [s for s, cfg in self.systems.items()
                   if rom.suffix.lower() in cfg["extensions"] and rom.suffix]
        return matches[0] if len(matches) == 1 else None

    def plan(self, rom: str | Path, system: str | None = None, safe: bool = False,
             netplay_host: bool = False, netplay_join: str | None = None,
             state_slot: int | None = None) -> LaunchPlan:
        plan = self._plan(rom, system)
        if state_slot is not None and plan.command:
            if plan.command[0] != "retroarch":
                plan.problems.append("Starting from a save state works for RetroArch consoles only.")
            elif not 0 <= state_slot <= 999:
                plan.problems.append("Unknown save-state slot.")
            else:
                plan.command[1:1] = [f"--entryslot={state_slot}"]
        if (netplay_host or netplay_join) and plan.command:
            if plan.command[0] != "retroarch":
                plan.problems.append("Online play works for RetroArch consoles (NES to PS1) only.")
            elif netplay_join and not _HOST.match(netplay_join):
                plan.problems.append(f"'{netplay_join}' isn't an address. Use the one your friend sees, e.g. 192.168.1.20.")
            else:
                extra = ["--host"] if netplay_host else ["--connect", netplay_join]
                plan.command[1:1] = extra
        if safe and plan.command:
            if plan.command[0] == "retroarch":
                from .configs import write_safe_retroarch
                plan.command[1:1] = ["-c", str(write_safe_retroarch(self.layout))]
            else:
                plan.notes.append(f"Safe mode isn't available for {plan.command[0]} yet; "
                                  "starting with your normal settings.")
        return plan

    def _plan(self, rom: str | Path, system: str | None = None) -> LaunchPlan:
        rom = Path(rom)
        system = system or self.guess_system(rom)
        if system is None or system not in self.systems:
            return LaunchPlan(system or "unknown", [],
                              ["Couldn't tell which console this game is for. "
                               "Put it in the right roms/<system> folder."])
        cfg = self.systems[system]
        libretro = os.environ.get("DECKPLAY_LIBRETRO_DIR", DEFAULT_LIBRETRO)
        args = [a.replace("{libretro}", libretro).replace("{saves}", str(self.layout.saves))
                .replace("{rom}", str(rom)) for a in cfg["args"]]
        plan = LaunchPlan(system, [cfg["emulator"], *args])
        if cfg.get("experimental"):
            plan.notes.append(f"{system.upper()} support is experimental: many games won't start or run slowly yet.")

        external = cfg.get("external_flatpak")
        if external:   # an emulator the user installs from Flathub (not shipped by DeckPlay)
            from . import host
            plan.command = host.run_command(external, self.layout, args)
            installed = (self.host_installed or host.app_installed)(external)
            if not rom.exists():
                plan.problems.append(f"Game file not found: {rom}")
            if not installed:
                plan.problems.append(f"Install {cfg['emulator'].capitalize()} first: BIOS & firmware → "
                                     f"{system.capitalize()} → Install (from Flathub).")
            if cfg.get("needs_keys") and not host.switch_keys(self.layout):
                plan.problems.append("Your Switch keys are missing. Copy prod.keys (and title.keys) "
                                     "from your own console into ~/DeckPlay/bios/switch/.")
            return plan

        if not rom.exists():
            plan.problems.append(f"Game file not found: {rom}")
        if not cfg.get("packaged"):
            plan.problems.append(f"{system} support isn't included in DeckPlay yet.")
        elif self.which(cfg["emulator"]) is None:
            plan.problems.append(f"The {cfg['emulator']} emulator is missing. Reinstall DeckPlay.")
        for a in args:
            if a.endswith("_libretro.so") and not Path(a).exists():
                plan.problems.append(f"Missing RetroArch core: {Path(a).name}")
        need = cfg.get("needs_bios")
        if need == "hash" and not self._has_known_bios(system):
            plan.problems.append(f"The {system.upper()} BIOS is missing. Copy the BIOS from your "
                                 "console to ~/DeckPlay/bios (or a USB stick) and run Scan again.")
        elif need == "folder" and not any((self.layout.bios / system).glob("*.[bB][iI][nN]")):
            plan.problems.append(f"No {system.upper()} BIOS found. Copy the BIOS file from your "
                                 f"console into ~/DeckPlay/bios/{system}/.")
        fw = cfg.get("needs_firmware")
        if fw and not any((self.layout.firmware / fw).glob("*.PUP")):
            plan.problems.append(f"{system.upper()} firmware isn't installed. "
                                 "Run the setup step to download it from Sony.")
        return plan

    def _has_known_bios(self, system: str) -> bool:
        from .bios import BiosDB
        names = {e["file"] for e in BiosDB.load().entries if e["system"] == system}
        return any((self.layout.bios / n).is_file() for n in names)

    @staticmethod
    def run(plan: LaunchPlan) -> int:
        if not plan.ok:
            raise RuntimeError("; ".join(plan.problems))
        return subprocess.run(plan.command, check=False).returncode
