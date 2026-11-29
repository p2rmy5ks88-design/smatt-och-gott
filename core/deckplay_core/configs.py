"""Write DeckPlay's settings into each emulator's own config file.

Only the keys DeckPlay manages are changed; every other line the user (or the emulator)
wrote is kept as it was. Running it again is safe.
"""

from __future__ import annotations

import json
import os
import re
from importlib import resources
from pathlib import Path

from .paths import Layout

_LINE = re.compile(r'^\s*([A-Za-z0-9_]+)\s*=\s*(.*?)\s*$')


def load_hotkeys() -> dict:
    return json.loads(resources.files("deckplay_core").joinpath("data/hotkeys.json").read_text())


def hotkey_help() -> list[str]:
    hk = load_hotkeys()
    mod = hk["modifier"]["button"]
    return [f"{mod} + {a['button']}: {a['label']}" for a in hk["actions"].values()]


def config_home() -> Path:
    """Inside the Flatpak this is ~/.var/app/<app-id>/config."""
    env = os.environ.get("XDG_CONFIG_HOME")
    return Path(env) if env else Path.home() / ".config"


def retroarch_cfg_path() -> Path:
    return config_home() / "retroarch" / "retroarch.cfg"


def retroarch_settings(layout: Layout, player_order: list[int] | None = None) -> dict[str, str]:
    s = {
        "system_directory": str(layout.bios),
        "savefile_directory": str(layout.saves / "retroarch"),
        "savestate_directory": str(layout.states / "retroarch"),
        "screenshot_directory": str(layout.screenshots),
        "sort_savefiles_enable": "true",
        "sort_savestates_enable": "true",
        "savestate_auto_index": "true",
        "video_fullscreen": "true",
        "menu_show_core_updater": "false",   # cores come from DeckPlay updates only
        "pause_nonactive": "false",
        # Stability defaults for the packaged RetroArch:
        "menu_driver": "rgui",               # built-in menu, needs no extra asset files
        "input_joypad_driver": "udev",
        "input_autodetect_enable": "true",   # map controllers with the bundled profiles
        "joypad_autoconfig_dir": os.environ.get("DECKPLAY_AUTOCONFIG_DIR",
                                                "/app/share/libretro/autoconfig"),
        "libretro_directory": os.environ.get("DECKPLAY_LIBRETRO_DIR", "/app/lib/libretro"),
        "quit_press_twice": "false",         # Select + Start quits at once
        "config_save_on_exit": "true",
    }
    hk = load_hotkeys()
    keys = hk["retroarch"]
    s[keys["modifier"]] = str(hk["modifier"]["index"])
    for action, cfg in hk["actions"].items():
        s[keys[action]] = str(cfg["index"])
    for player, joypad in enumerate(player_order or [], start=1):
        if player > 4:
            break
        s[f"input_player{player}_joypad_index"] = str(joypad)
    return s


def merge_cfg(text: str, settings: dict[str, str]) -> str:
    """Set keys in a RetroArch-style `key = "value"` file, keeping everything else."""
    remaining = dict(settings)
    out = []
    for line in text.splitlines():
        m = _LINE.match(line)
        if m and m.group(1) in remaining:
            key = m.group(1)
            out.append(f'{key} = "{remaining.pop(key)}"')
        else:
            out.append(line)
    out += [f'{k} = "{v}"' for k, v in remaining.items()]
    return "\n".join(out) + "\n"


def read_cfg(text: str) -> dict[str, str]:
    result = {}
    for line in text.splitlines():
        m = _LINE.match(line)
        if m:
            result[m.group(1)] = m.group(2).strip('"')
    return result


def write_retroarch(layout: Layout, path: Path | None = None,
                    player_order: list[int] | None = None) -> Path:
    path = path or retroarch_cfg_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    for d in (layout.saves / "retroarch", layout.states / "retroarch", layout.screenshots):
        d.mkdir(parents=True, exist_ok=True)
    old = path.read_text() if path.exists() else ""
    new = merge_cfg(old, retroarch_settings(layout, player_order))
    if new != old:
        tmp = path.with_suffix(".cfg.tmp")
        tmp.write_text(new)
        tmp.replace(path)  # atomic: a crash never leaves a half-written config
    return path


def write_safe_retroarch(layout: Layout) -> Path:
    """A minimal config with only DeckPlay's defaults, for safe-mode launches."""
    path = layout.root / ".safe" / "retroarch-safe.cfg"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(merge_cfg("", retroarch_settings(layout)))
    return path


# --- RPCS3 (PS3) -------------------------------------------------------------
# RPCS3 keeps simple two-level YAML files. These helpers edit single keys line by line,
# so no YAML library is needed inside the Flatpak and the rest of the file is untouched.

def rpcs3_dir() -> Path:
    return config_home() / "rpcs3"


def set_yaml_key(text: str, section: str | None, key: str, value: str) -> str:
    lines = text.splitlines()
    if section is None:
        for i, line in enumerate(lines):
            if not line.startswith(" ") and line.split(":", 1)[0] == key and ":" in line:
                lines[i] = f"{key}: {value}"
                return "\n".join(lines) + "\n"
        lines.append(f"{key}: {value}")
        return "\n".join(lines) + "\n"

    start = next((i for i, l in enumerate(lines) if l.rstrip() == f"{section}:"), None)
    if start is None:
        lines += [f"{section}:", f"  {key}: {value}"]
        return "\n".join(lines) + "\n"
    end = start + 1
    while end < len(lines) and (lines[end].startswith(" ") or not lines[end].strip()):
        end += 1
    for i in range(start + 1, end):
        stripped = lines[i].strip()
        if lines[i].startswith("  ") and not lines[i].startswith("   ") \
                and stripped.split(":", 1)[0] == key:
            lines[i] = f"  {key}: {value}"
            return "\n".join(lines) + "\n"
    lines.insert(end, f"  {key}: {value}")
    return "\n".join(lines) + "\n"


RPCS3_SETTINGS = [
    ("Miscellaneous", "Start games in fullscreen mode", "true"),
    ("Miscellaneous", "Exit RPCS3 when process finishes", "true"),  # back to DeckPlay/Steam
]


def _atomic_write(path: Path, new: str) -> None:
    old = path.read_text() if path.exists() else ""
    if new != old:
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(new)
        tmp.replace(path)


def write_rpcs3(layout: Layout, folder: Path | None = None) -> Path:
    folder = folder or rpcs3_dir()
    folder.mkdir(parents=True, exist_ok=True)
    cfg = folder / "config.yml"
    text = cfg.read_text() if cfg.exists() else ""
    for section, key, value in RPCS3_SETTINGS:
        text = set_yaml_key(text, section, key, value)
    _atomic_write(cfg, text)

    games = layout.roms / "ps3"
    games.mkdir(parents=True, exist_ok=True)
    vfs = folder / "vfs.yml"
    text = vfs.read_text() if vfs.exists() else ""
    _atomic_write(vfs, set_yaml_key(text, None, "/games/", f"{games}/"))
    return cfg


def extra_save_dirs() -> dict[str, Path]:
    """Emulator save folders outside ~/DeckPlay that backups must include."""
    return {"ps3-savedata": rpcs3_dir() / "dev_hdd0" / "home" / "00000001" / "savedata"}
