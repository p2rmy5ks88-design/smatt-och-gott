"""Per-game settings for RetroArch consoles, plus community presets.

A small, safe set of settings DeckPlay understands (never raw config lines):
  aspect   "core" | "4:3" | "16:9" | "full"
  smooth   true/false          (bilinear filtering)
  integer  true/false          (pixel-perfect integer scaling)
  runahead 0..2                (frames of input-lag reduction)

Precedence: the user's own choice > community preset for the game > preset for the
console ("*") > RetroArch default. Presets are a JSON file in DeckPlay's GitHub repo,
downloaded on request; contributions go through pull requests there.
They are written as RetroArch per-game override files right before a game starts.
"""

from __future__ import annotations

import json
import re
import urllib.request
from pathlib import Path

from .configs import config_home
from .library import clean_title, load_history, _save_history
from .paths import Layout

PRESETS_URL = ("https://raw.githubusercontent.com/p2rmy5ks88-design/smatt-och-gott/"
               "steamdeck-emulator/presets/presets.json")
PRESETS_FILE = "presets.json"
MAX_PRESETS = 2 * 1024 * 1024

ASPECT = {"core": "22", "4:3": "0", "16:9": "1", "full": "24"}   # RetroArch aspect_ratio_index
SCHEMA = {
    "aspect": lambda v: v in ASPECT,
    "smooth": lambda v: isinstance(v, bool),
    "integer": lambda v: isinstance(v, bool),
    "runahead": lambda v: isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= 2,
}


def clean_settings(values: dict) -> dict:
    """Keep only known keys with valid values: presets come from the internet."""
    return {k: v for k, v in (values or {}).items() if k in SCHEMA and SCHEMA[k](v)}


def title_key(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", clean_title(title).lower()).strip()


# --- presets ------------------------------------------------------------------

def _bundled() -> Path | None:
    from importlib import resources
    p = resources.files("deckplay_core").joinpath("data/presets.json")
    return Path(str(p)) if p.is_file() else None


def load_presets(layout: Layout, bundled: Path | None = None) -> dict:
    for path in (layout.root / PRESETS_FILE, bundled or _bundled()):
        if path and path.is_file():
            try:
                data = json.loads(path.read_text())
                if isinstance(data, dict) and isinstance(data.get("systems"), dict):
                    return data
            except ValueError:
                pass
    return {"systems": {}}


def update_presets(layout: Layout, opener=urllib.request.urlopen, url: str = PRESETS_URL) -> dict:
    if not url.startswith("https://raw.githubusercontent.com/p2rmy5ks88-design/"):
        return {"ok": False, "error": "Presets only come from DeckPlay's own repository"}
    req = urllib.request.Request(url, headers={"User-Agent": "DeckPlay/0.1.0"})
    try:
        with opener(req, timeout=30) as resp:
            raw = resp.read(MAX_PRESETS + 1)
    except OSError as e:
        return {"ok": False, "error": f"Couldn't download presets: {e}"}
    if len(raw) > MAX_PRESETS:
        return {"ok": False, "error": "Preset file too large"}
    try:
        data = json.loads(raw)
        systems = data["systems"]
        assert isinstance(systems, dict)
    except (ValueError, KeyError, AssertionError, TypeError):
        return {"ok": False, "error": "Preset file isn't valid"}
    cleaned = {"version": data.get("version", 0), "systems": {
        str(s): {title_key(t) if t != "*" else "*": clean_settings(v)
                 for t, v in games.items() if isinstance(v, dict)}
        for s, games in systems.items() if isinstance(games, dict)}}
    layout.root.mkdir(parents=True, exist_ok=True)
    (layout.root / PRESETS_FILE).write_text(json.dumps(cleaned, indent=1))
    count = sum(len(g) for g in cleaned["systems"].values())
    return {"ok": True, "presets": count, "version": cleaned["version"]}


# --- per-game settings ------------------------------------------------------------

def user_settings_for(layout: Layout, game_path: str) -> dict:
    return clean_settings(load_history(layout).get(str(Path(game_path)), {}).get("settings", {}))


def set_user_setting(layout: Layout, game_path: str, key: str, value) -> dict:
    if key not in SCHEMA or not SCHEMA[key](value):
        raise ValueError(f"Invalid value for {key}")
    history = load_history(layout)
    entry = history.setdefault(str(Path(game_path)), {"count": 0})
    entry.setdefault("settings", {})[key] = value
    _save_history(layout, history)
    return entry["settings"]


def reset_user_settings(layout: Layout, game_path: str) -> None:
    history = load_history(layout)
    entry = history.get(str(Path(game_path)))
    if entry and "settings" in entry:
        del entry["settings"]
        _save_history(layout, history)


def effective(layout: Layout, system: str, title: str, game_path: str,
              presets: dict | None = None) -> dict:
    presets = presets if presets is not None else load_presets(layout)
    sys_presets = presets.get("systems", {}).get(system, {})
    result = {}
    result.update(clean_settings(sys_presets.get("*", {})))
    result.update(clean_settings(sys_presets.get(title_key(title), {})))
    result.update(user_settings_for(layout, game_path))
    return result


def retroarch_override(values: dict) -> dict[str, str]:
    out = {}
    if "aspect" in values:
        out["aspect_ratio_index"] = ASPECT[values["aspect"]]
    if "smooth" in values:
        out["video_smooth"] = "true" if values["smooth"] else "false"
    if "integer" in values:
        out["video_scale_integer"] = "true" if values["integer"] else "false"
    if "runahead" in values:
        out["run_ahead_enabled"] = "true" if values["runahead"] > 0 else "false"
        out["run_ahead_frames"] = str(max(1, values["runahead"]))
    return out


def write_game_override(core_name: str, rom: Path, values: dict, base: Path | None = None) -> Path | None:
    """RetroArch reads config/<core name>/<rom name>.cfg on top of the main settings."""
    folder = (base or config_home() / "retroarch" / "config") / core_name
    path = folder / (rom.stem + ".cfg")
    lines = retroarch_override(values)
    if not lines:
        path.unlink(missing_ok=True)
        return None
    folder.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(f'{k} = "{v}"\n' for k, v in lines.items()))
    return path


# RetroArch names override folders after each core's library name.
CORE_NAMES = {
    "fceumm_libretro.so": "FCEUmm", "snes9x_libretro.so": "Snes9x",
    "gambatte_libretro.so": "Gambatte", "mgba_libretro.so": "mGBA",
    "genesis_plus_gx_libretro.so": "Genesis Plus GX",
    "mupen64plus_next_libretro.so": "Mupen64Plus-Next",
    "mednafen_psx_libretro.so": "Beetle PSX", "desmume_libretro.so": "DeSmuME",
    "ppsspp_libretro.so": "PPSSPP",
}


# --- save states (RetroArch) -------------------------------------------------------

def list_states(layout: Layout, rom: str | Path) -> list[dict]:
    """RetroArch keeps states as <rom name>.state (slot 0), .state1, .state2... with an
    optional .png picture next to each. They can sit in a per-core subfolder."""
    stem = Path(rom).stem
    root = layout.states / "retroarch"
    states = []
    if not root.is_dir():
        return states
    pattern = re.compile(re.escape(stem) + r"\.state(\d*)$")
    for path in root.rglob(stem + ".state*"):
        m = pattern.match(path.name)
        if not m or not path.is_file():
            continue
        slot = int(m.group(1) or 0)
        thumb = path.with_name(path.name + ".png")
        states.append({"slot": slot, "path": str(path), "modified": path.stat().st_mtime,
                       "thumbnail": str(thumb) if thumb.is_file() else None})
    return sorted(states, key=lambda s: -s["modified"])
