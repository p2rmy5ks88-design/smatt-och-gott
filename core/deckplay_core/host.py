"""Emulators DeckPlay uses but deliberately does not ship, installed by the user from
Flathub (currently: Ryujinx for Switch). DeckPlay installs them only when the user
presses the button, launches them, and copies the user's own keys into place.

Commands run on the host through flatpak-spawn (allowed by the manifest's
org.freedesktop.Flatpak permission); outside the Flatpak they run directly.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from .paths import Layout

FLATHUB = "https://dl.flathub.org/repo/flathub.flatpakrepo"
RYUJINX = "io.github.ryubing.Ryujinx"
SWITCH_KEYS = ("prod.keys", "title.keys")


def inside_flatpak() -> bool:
    return os.path.exists("/.flatpak-info")


def host(cmd: list[str]) -> list[str]:
    return ["flatpak-spawn", "--host", *cmd] if inside_flatpak() else cmd


def _run(cmd: list[str], run=subprocess.run, timeout: int = 60) -> tuple[int, str]:
    try:
        p = run(host(cmd), capture_output=True, text=True, timeout=timeout, check=False)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except subprocess.TimeoutExpired:
        return -1, "timed out"
    except OSError as e:
        return -2, str(e)


def app_installed(app_id: str, run=subprocess.run) -> bool:
    code, _ = _run(["flatpak", "info", app_id], run, timeout=30)
    return code == 0


def install_app(app_id: str, run=subprocess.run) -> dict:
    code, out = _run(["flatpak", "remote-add", "--user", "--if-not-exists", "flathub", FLATHUB], run)
    if code != 0:
        return {"ok": False, "error": f"Couldn't add Flathub: {out[-300:]}"}
    code, out = _run(["flatpak", "install", "--user", "-y", "--noninteractive", "flathub", app_id],
                     run, timeout=1800)
    if code != 0:
        return {"ok": False, "error": f"Couldn't install {app_id}: {out[-300:]}"}
    return {"ok": True, "app": app_id}


def run_command(app_id: str, layout: Layout, args: list[str]) -> list[str]:
    """Start a Flathub app with read access to the user's DeckPlay folder."""
    return host(["flatpak", "run", f"--filesystem={layout.root}:ro", app_id, *args])


def ryujinx_system_dir() -> Path:
    return Path.home() / ".var" / "app" / RYUJINX / "config" / "Ryujinx" / "system"


def switch_keys(layout: Layout) -> list[Path]:
    folder = layout.bios / "switch"
    return [folder / k for k in SWITCH_KEYS if (folder / k).is_file()]


def install_switch_keys(layout: Layout, run=subprocess.run) -> bool:
    """Copy the user's own keys (from ~/DeckPlay/bios/switch) to where Ryujinx reads them."""
    keys = switch_keys(layout)
    if not keys:
        return False
    dest = ryujinx_system_dir()
    code, _ = _run(["mkdir", "-p", str(dest)], run)
    if code != 0:
        return False
    for k in keys:
        code, _ = _run(["cp", "-f", str(k), str(dest / k.name)], run)
        if code != 0:
            return False
    return True
