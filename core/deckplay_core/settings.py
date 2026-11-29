"""User settings that change how DeckPlay configures the emulators.

Stored in ~/DeckPlay/settings.json. Only the keys below exist; anything else is ignored.
"""

from __future__ import annotations

import json

from .paths import Layout

DEFAULTS: dict[str, object] = {
    # RetroArch listens for commands (save state, quit...) on UDP 55355 so the Decky panel
    # can control it. RetroArch opens this port to the whole local network, so it's off
    # until the user turns it on.
    "retroarch_network_commands": False,
    # Personal SteamGridDB API key for cover art (free at steamgriddb.com → Preferences → API)
    "steamgriddb_key": "",
}


def _path(layout: Layout):
    return layout.root / "settings.json"


def load(layout: Layout) -> dict:
    values = dict(DEFAULTS)
    try:
        stored = json.loads(_path(layout).read_text())
        for k, v in stored.items():
            if k in DEFAULTS and type(v) is type(DEFAULTS[k]):
                values[k] = v
    except (OSError, ValueError, AttributeError):
        pass
    return values


def parse_on_off(text: str) -> bool:
    low = text.strip().lower()
    if low in ("on", "true", "yes", "1"):
        return True
    if low in ("off", "false", "no", "0"):
        return False
    raise ValueError("Use on or off")


def parse_value(key: str, text: str) -> object:
    if key not in DEFAULTS:
        raise ValueError(f"Unknown setting '{key}'. Settings: {', '.join(DEFAULTS)}")
    if isinstance(DEFAULTS[key], bool):
        low = text.strip().lower()
        if low in ("on", "true", "yes", "1"):
            return True
        if low in ("off", "false", "no", "0"):
            return False
        raise ValueError(f"'{key}' must be on or off")
    return text


def save(layout: Layout, key: str, value: object) -> dict:
    values = load(layout)
    values[key] = value
    layout.root.mkdir(parents=True, exist_ok=True)
    tmp = _path(layout).with_suffix(".json.tmp")
    tmp.write_text(json.dumps(values, indent=2))
    tmp.replace(_path(layout))
    return values
