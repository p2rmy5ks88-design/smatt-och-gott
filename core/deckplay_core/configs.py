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
        # PulseAudio is what the sandbox allows (SteamOS serves it through PipeWire);
        # RetroArch's native PipeWire driver can't connect from inside the Flatpak.
        "audio_driver": "pulse",
        # Left stick works as the D-pad on consoles that had no stick (NES, SNES, GB...);
        # games with real analog support (N64, PS1, PSP) still get the stick.
        **{f"input_player{n}_analog_dpad_mode": "1" for n in range(1, 5)},
        "input_autodetect_enable": "true",   # map controllers with the bundled profiles
        "joypad_autoconfig_dir": os.environ.get("DECKPLAY_AUTOCONFIG_DIR",
                                                "/app/share/libretro/autoconfig"),
        "libretro_directory": os.environ.get("DECKPLAY_LIBRETRO_DIR", "/app/lib/libretro"),
        "quit_press_twice": "false",         # Select + Start quits at once
        "config_save_on_exit": "true",
        "auto_overrides_enable": "true",     # per-game settings (written by DeckPlay)
        "savestate_thumbnail_enable": "true",  # pictures in the save-state list
    }
    from . import settings as user_settings
    network = user_settings.load(layout)["retroarch_network_commands"]
    s["network_cmd_enable"] = "true" if network else "false"
    s["network_cmd_port"] = "55355"
    from . import achievements
    s.update(achievements.retroarch_settings(layout))
    s["netplay_nickname"] = (achievements.load(layout) or {}).get("username", "") or "DeckPlay"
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


# --- INI files (PCSX2) ---------------------------------------------------------

def set_ini_key(text: str, section: str, key: str, value: str) -> str:
    """Set `key = value` inside `[section]`, keeping every other line as it was."""
    lines = text.splitlines()
    header = f"[{section}]"
    start = next((i for i, l in enumerate(lines) if l.strip() == header), None)
    if start is None:
        if lines and lines[-1].strip():
            lines.append("")
        lines += [header, f"{key} = {value}"]
        return "\n".join(lines) + "\n"
    end = start + 1
    while end < len(lines) and not lines[end].strip().startswith("["):
        end += 1
    for i in range(start + 1, end):
        if lines[i].split("=", 1)[0].strip() == key and "=" in lines[i]:
            lines[i] = f"{key} = {value}"
            return "\n".join(lines) + "\n"
    insert = end
    while insert > start + 1 and not lines[insert - 1].strip():
        insert -= 1
    lines.insert(insert, f"{key} = {value}")
    return "\n".join(lines) + "\n"


def pcsx2_ini_path() -> Path:
    return config_home() / "PCSX2" / "inis" / "PCSX2.ini"


# Deck / Xbox-style pad -> PS2 DualShock 2 (PCSX2's SDL binding names).
PCSX2_PAD = {
    "Type": "DualShock2",
    "Up": "SDL-0/DPadUp", "Right": "SDL-0/DPadRight", "Down": "SDL-0/DPadDown",
    "Left": "SDL-0/DPadLeft", "Triangle": "SDL-0/Y", "Circle": "SDL-0/B",
    "Cross": "SDL-0/A", "Square": "SDL-0/X", "Select": "SDL-0/Back", "Start": "SDL-0/Start",
    "L1": "SDL-0/LeftShoulder", "R1": "SDL-0/RightShoulder",
    "L2": "SDL-0/+LeftTrigger", "R2": "SDL-0/+RightTrigger",
    "L3": "SDL-0/LeftStick", "R3": "SDL-0/RightStick",
    "LUp": "SDL-0/-LeftY", "LRight": "SDL-0/+LeftX", "LDown": "SDL-0/+LeftY",
    "LLeft": "SDL-0/-LeftX", "RUp": "SDL-0/-RightY", "RRight": "SDL-0/+RightX",
    "RDown": "SDL-0/+RightY", "RLeft": "SDL-0/-RightX",
    "SmallMotor": "SDL-0/SmallMotor", "LargeMotor": "SDL-0/LargeMotor",
}

# Same Select-based scheme as everywhere else (names from PCSX2's hotkey list; verify on a Deck).
PCSX2_HOTKEYS = {
    "SaveStateToSlot": "SDL-0/Back & SDL-0/RightShoulder",
    "LoadStateFromSlot": "SDL-0/Back & SDL-0/LeftShoulder",
    "OpenPauseMenu": "SDL-0/Back & SDL-0/X",
    "ToggleTurbo": "SDL-0/Back & SDL-0/Y",
    "Screenshot": "SDL-0/Back & SDL-0/B",
    "ShutdownVM": "SDL-0/Back & SDL-0/Start",
}


def pcsx2_bios_dir(layout: Layout) -> Path:
    return layout.bios / "ps2"


def write_pcsx2(layout: Layout, path: Path | None = None) -> Path:
    path = path or pcsx2_ini_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    bios = pcsx2_bios_dir(layout)
    bios.mkdir(parents=True, exist_ok=True)
    saves = layout.saves / "ps2"
    states = layout.states / "ps2"
    for d in (saves, states):
        d.mkdir(parents=True, exist_ok=True)
    text = path.read_text() if path.exists() else ""
    settings = [
        ("UI", "SetupWizardIncomplete", "false"),    # DeckPlay does the setup
        ("UI", "ConfirmShutdown", "false"),
        ("UI", "StartFullscreen", "true"),
        ("Folders", "Bios", str(bios)),
        ("Folders", "MemoryCards", str(saves)),
        ("Folders", "Savestates", str(states)),
        ("Folders", "Snapshots", str(layout.screenshots)),
        ("InputSources", "SDL", "true"),
    ]
    # Any PS2 BIOS file the user put in bios/ps2 (there are many versions; first one wins)
    found = sorted(p.name for p in bios.iterdir() if p.is_file() and p.suffix.lower() == ".bin")
    if found:
        settings.append(("Filenames", "BIOS", found[0]))
    from . import achievements
    settings += achievements.pcsx2_settings(layout)
    settings += [("Pad1", k, v) for k, v in PCSX2_PAD.items()]
    settings += [("Hotkeys", k, v) for k, v in PCSX2_HOTKEYS.items()]
    for section, key, value in settings:
        text = set_ini_key(text, section, key, value)
    _atomic_write(path, text)
    return path


# --- Dolphin (GameCube / Wii) ------------------------------------------------------
# Controller names are SDL's (Steam Input presents the Deck as "Steam Virtual Gamepad").
# Verify on a Deck: docs/decisions/0004-dolphin.md.

def data_home() -> Path:
    env = os.environ.get("XDG_DATA_HOME")
    return Path(env) if env else Path.home() / ".local" / "share"


def dolphin_config_dir() -> Path:
    return config_home() / "dolphin-emu"


DOLPHIN_DEVICE = "SDL/0/Steam Virtual Gamepad"

DOLPHIN_GCPAD = {
    "Device": DOLPHIN_DEVICE,
    "Buttons/A": "`Button S`", "Buttons/B": "`Button W`", "Buttons/X": "`Button E`",
    "Buttons/Y": "`Button N`", "Buttons/Z": "`Shoulder R`", "Buttons/Start": "`Start`",
    "Main Stick/Up": "`Left Y-`", "Main Stick/Down": "`Left Y+`",
    "Main Stick/Left": "`Left X-`", "Main Stick/Right": "`Left X+`",
    "C-Stick/Up": "`Right Y-`", "C-Stick/Down": "`Right Y+`",
    "C-Stick/Left": "`Right X-`", "C-Stick/Right": "`Right X+`",
    "Triggers/L": "`Trigger L`", "Triggers/R": "`Trigger R`",
    "Triggers/L-Analog": "`Trigger L`", "Triggers/R-Analog": "`Trigger R`",
    "D-Pad/Up": "`Pad N`", "D-Pad/Down": "`Pad S`", "D-Pad/Left": "`Pad W`", "D-Pad/Right": "`Pad E`",
    "Rumble/Motor": "`Motor`",
}

# Wii Remote + Nunchuk: right stick points at the screen, R2 = B (trigger), L2 = Z.
DOLPHIN_WIIMOTE = {
    "Device": DOLPHIN_DEVICE, "Source": "1", "Extension": "Nunchuk",
    "Buttons/A": "`Button S`", "Buttons/B": "`Trigger R`", "Buttons/1": "`Button W`",
    "Buttons/2": "`Button N`", "Buttons/-": "`Back`", "Buttons/+": "`Start`",
    "Buttons/Home": "`Thumb R`",
    "D-Pad/Up": "`Pad N`", "D-Pad/Down": "`Pad S`", "D-Pad/Left": "`Pad W`", "D-Pad/Right": "`Pad E`",
    "IR/Up": "`Right Y-`", "IR/Down": "`Right Y+`", "IR/Left": "`Right X-`", "IR/Right": "`Right X+`",
    "Shake/X": "`Button E`", "Shake/Y": "`Button E`", "Shake/Z": "`Button E`",
    "Nunchuk/Buttons/C": "`Shoulder L`", "Nunchuk/Buttons/Z": "`Trigger L`",
    "Nunchuk/Stick/Up": "`Left Y-`", "Nunchuk/Stick/Down": "`Left Y+`",
    "Nunchuk/Stick/Left": "`Left X-`", "Nunchuk/Stick/Right": "`Left X+`",
    "Rumble/Motor": "`Motor`",
}

DOLPHIN_HOTKEYS = {
    "Device": DOLPHIN_DEVICE,
    "General/Exit": "`Back` & `Start`",
    "Save State/Save to Selected Slot": "`Back` & `Shoulder R`",
    "Load State/Load from Selected Slot": "`Back` & `Shoulder L`",
    "Emulation Speed/Disable Emulation Speed Limit": "`Back` & `Button N`",
    "General/Take Screenshot": "`Back` & `Button E`",
}


def write_dolphin(layout: Layout, folder: Path | None = None) -> Path:
    folder = folder or dolphin_config_dir()
    folder.mkdir(parents=True, exist_ok=True)
    for d in (layout.roms / "gc", layout.roms / "wii"):
        d.mkdir(parents=True, exist_ok=True)
    main = folder / "Dolphin.ini"
    text = main.read_text() if main.exists() else ""
    for section, key, value in [
        ("General", "ISOPaths", "2"), ("General", "ISOPath0", str(layout.roms / "gc")),
        ("General", "ISOPath1", str(layout.roms / "wii")),
        ("Interface", "ConfirmStop", "False"), ("Display", "Fullscreen", "True"),
        ("Core", "SIDevice0", "6"),                       # standard GameCube controller
        ("Analytics", "PermissionAsked", "True"), ("Analytics", "Enabled", "False"),
        ("AutoUpdate", "UpdateTrack", ""),
    ]:
        text = set_ini_key(text, section, key, value)
    _atomic_write(main, text)
    for name, section, values in (("GCPadNew.ini", "GCPad1", DOLPHIN_GCPAD),
                                  ("WiimoteNew.ini", "Wiimote1", DOLPHIN_WIIMOTE),
                                  ("Hotkeys.ini", "Hotkeys", DOLPHIN_HOTKEYS)):
        path = folder / name
        text = path.read_text() if path.exists() else ""
        for k, v in values.items():
            text = set_ini_key(text, section, k, v)
        _atomic_write(path, text)
    return main


# --- PPSSPP (PSP): its fonts and UI files must sit in RetroArch's system folder ----

def install_ppsspp_assets(layout: Layout, source: Path | None = None) -> bool:
    source = source or Path(os.environ.get("DECKPLAY_PPSSPP_ASSETS", "/app/share/libretro/ppsspp"))
    dest = layout.bios / "PPSSPP"
    if not source.is_dir():
        return False
    if (dest / ".deckplay-assets").exists():
        return True
    import shutil
    shutil.copytree(source, dest, dirs_exist_ok=True)
    (dest / ".deckplay-assets").write_text("copied by DeckPlay")
    return True


def extra_save_dirs() -> dict[str, Path]:
    """Emulator save folders outside ~/DeckPlay that backups must include."""
    dolphin = data_home() / "dolphin-emu"
    return {"ps3-savedata": rpcs3_dir() / "dev_hdd0" / "home" / "00000001" / "savedata",
            "gamecube-memcards": dolphin / "GC",
            "wii-saves": dolphin / "Wii" / "title"}
