"""Player-1 fix: when the Deck is docked and an external controller is connected, that
controller becomes player 1 instead of the Deck's built-in controls.

Reads Linux's own device lists, so it needs no extra permissions inside the Flatpak.
Paths are parameters so tests can use fake folders.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

VALVE_VENDOR = "28de"
DECK_PRODUCTS = {"1205"}  # Steam Deck built-in controller


@dataclass(frozen=True)
class Joystick:
    index: int        # order the emulators see (js0, js1, ...)
    name: str
    vendor: str
    product: str

    @property
    def builtin(self) -> bool:
        return self.vendor == VALVE_VENDOR and self.product in DECK_PRODUCTS


def list_joysticks(devices_file: str | Path = "/proc/bus/input/devices") -> list[Joystick]:
    path = Path(devices_file)
    if not path.exists():
        return []
    found = []
    for block in path.read_text(errors="replace").split("\n\n"):
        info = {"name": "", "vendor": "", "product": "", "js": None}
        for line in block.splitlines():
            if line.startswith("I:"):
                for part in line[2:].split():
                    k, _, v = part.partition("=")
                    if k in ("Vendor", "Product"):
                        info[k.lower()] = v.lower()
            elif line.startswith("N: Name="):
                info["name"] = line.split("=", 1)[1].strip().strip('"')
            elif line.startswith("H: Handlers="):
                for h in line.split("=", 1)[1].split():
                    if h.startswith("js") and h[2:].isdigit():
                        info["js"] = int(h[2:])
        if info["js"] is not None:
            found.append(Joystick(info["js"], info["name"], info["vendor"], info["product"]))
    return sorted(found, key=lambda j: j.index)


def is_docked(drm_dir: str | Path = "/sys/class/drm") -> bool:
    """Docked = an external screen (HDMI or DisplayPort) is connected. The Deck's own
    screen is eDP, so it never counts."""
    root = Path(drm_dir)
    if not root.is_dir():
        return False
    for conn in root.iterdir():
        name = conn.name.split("-", 1)[-1]
        if name.startswith(("HDMI", "DP")):
            status = conn / "status"
            if status.exists() and status.read_text().strip() == "connected":
                return True
    return False


def player_order(joysticks: list[Joystick], docked: bool) -> list[int]:
    """Joystick indexes for player 1, 2, 3... External pads go first when docked."""
    external = [j.index for j in joysticks if not j.builtin]
    builtin = [j.index for j in joysticks if j.builtin]
    if docked and external:
        return external + builtin
    return builtin + external
