"""Add DeckPlay games to the Steam library as non-Steam shortcuts.

Steam keeps them in userdata/<account>/config/shortcuts.vdf, a small binary key/value
format. DeckPlay only adds, updates and removes entries tagged "DeckPlay"; every other
shortcut is written back byte-for-byte equivalent.

Steam rewrites this file from memory when it exits, so it must be written while Steam
is closed. sync() refuses while Steam runs unless forced.
"""

from __future__ import annotations

import os
import shutil
import struct
import subprocess
import zlib
from pathlib import Path

from .paths import Layout
from .rollback import APP_ID

TAG = "DeckPlay"
MAP, STR, INT, END = 0x00, 0x01, 0x02, 0x08


# --- binary VDF ----------------------------------------------------------------

def _read_cstr(data: bytes, i: int) -> tuple[str, int]:
    end = data.index(b"\x00", i)
    return data[i:end].decode("utf-8", "replace"), end + 1


def _parse_map(data: bytes, i: int) -> tuple[dict, int]:
    result: dict = {}
    while True:
        kind = data[i]
        i += 1
        if kind == END:
            return result, i
        key, i = _read_cstr(data, i)
        if kind == MAP:
            result[key], i = _parse_map(data, i)
        elif kind == STR:
            result[key], i = _read_cstr(data, i)
        elif kind == INT:
            result[key] = struct.unpack_from("<i", data, i)[0]
            i += 4
        else:
            raise ValueError(f"unknown VDF field type {kind:#x} at byte {i - 1}")


def parse_vdf(data: bytes) -> dict:
    if not data:
        return {"shortcuts": {}}
    result, _ = _parse_map(data, 0)
    return result


def _dump_map(obj: dict) -> bytes:
    out = bytearray()
    for key, value in obj.items():
        k = key.encode() + b"\x00"
        if isinstance(value, dict):
            out += bytes([MAP]) + k + _dump_map(value)
        elif isinstance(value, bool) or isinstance(value, int):
            out += bytes([INT]) + k + struct.pack("<i", int(value))
        else:
            out += bytes([STR]) + k + str(value).encode() + b"\x00"
    return bytes(out) + bytes([END])


def dump_vdf(obj: dict) -> bytes:
    return _dump_map(obj)


# --- shortcuts -------------------------------------------------------------------

def shortcut_appid(exe: str, name: str) -> int:
    """Steam's id for a non-Steam shortcut (also names its artwork files)."""
    return zlib.crc32((exe + name).encode()) | 0x80000000


def _signed(n: int) -> int:
    return n - (1 << 32) if n >= 1 << 31 else n


def make_shortcut(name: str, launch_options: str, system_label: str) -> dict:
    exe = '"/usr/bin/flatpak"'
    return {
        "appid": _signed(shortcut_appid(exe, name)),
        "AppName": name,
        "Exe": exe,
        "StartDir": '"./"',
        "icon": "",
        "ShortcutPath": "",
        "LaunchOptions": launch_options,
        "IsHidden": 0,
        "AllowDesktopConfig": 1,
        "AllowOverlay": 1,
        "OpenVR": 0,
        "Devkit": 0,
        "DevkitGameID": "",
        "DevkitOverrideAppID": 0,
        "LastPlayTime": 0,
        "FlatpakAppID": "",
        "tags": {"0": TAG, "1": system_label},
    }


def _quote(path: str) -> str:
    return '"' + path.replace('"', '\\"') + '"'


def game_shortcut(game: dict, system_label: str) -> dict:
    opts = f"run --command=deckplay-core {APP_ID} launch {_quote(game['path'])}"
    return make_shortcut(game["title"], opts, system_label)


def build_shortcuts(games: list[dict], system_labels: dict[str, str]) -> list[dict]:
    """One shortcut per game. Titles that appear more than once get the console added,
    and then a number, so every Steam entry (and its artwork) stays separate."""
    counts: dict[str, int] = {}
    for g in games:
        counts[g["title"]] = counts.get(g["title"], 0) + 1
    used: set[str] = set()
    result = []
    for g in games:
        label = system_labels.get(g["system"], g["system"].upper())
        name = g["title"] if counts[g["title"]] == 1 else f"{g['title']} ({label})"
        base, n = name, 2
        while name in used:
            name = f"{base} {n}"
            n += 1
        used.add(name)
        result.append(game_shortcut({**g, "title": name}, label))
    return result


def is_ours(entry: dict) -> bool:
    tags = entry.get("tags", {})
    return isinstance(tags, dict) and TAG in tags.values()


def merge(existing: dict, wanted: list[dict]) -> tuple[dict, dict]:
    """Keep every non-DeckPlay shortcut; replace DeckPlay's with `wanted`."""
    entries = list(existing.get("shortcuts", {}).values())
    others = [e for e in entries if not is_ours(e)]
    ours_before = {e.get("appid") for e in entries if is_ours(e)}
    ours_after = {e["appid"] for e in wanted}
    merged = others + wanted
    stats = {"added": len(ours_after - ours_before), "removed": len(ours_before - ours_after),
             "kept_other": len(others), "total_deckplay": len(wanted)}
    return {"shortcuts": {str(i): e for i, e in enumerate(merged)}}, stats


def copy_artwork(user: Path, games: list[dict], shortcuts: list[dict]) -> int:
    """Steam shows <appid>p.png as a game's cover in the library."""
    grid = user / "config" / "grid"
    copied = 0
    for g, sc in zip(games, shortcuts):
        cover = g.get("cover")
        if not cover or not Path(cover).is_file():
            continue
        grid.mkdir(parents=True, exist_ok=True)
        appid = sc["appid"] & 0xFFFFFFFF
        shutil.copyfile(cover, grid / f"{appid}p{Path(cover).suffix}")
        copied += 1
    return copied


# --- finding Steam -----------------------------------------------------------------

def steam_userdata_dirs(home: Path | None = None) -> list[Path]:
    home = home or Path(os.environ.get("DECKPLAY_STEAM_HOME", Path.home()))
    roots = [home / ".local/share/Steam/userdata", home / ".steam/steam/userdata"]
    seen, found = set(), []
    for root in roots:
        if not root.is_dir():
            continue
        for d in sorted(root.iterdir()):
            real = d.resolve()
            if d.is_dir() and d.name.isdigit() and d.name != "0" and real not in seen:
                seen.add(real)
                found.append(d)
    return found


def steam_running(run=subprocess.run) -> bool:
    cmd = ["pgrep", "-x", "steam"]
    if os.path.exists("/.flatpak-info"):
        cmd = ["flatpak-spawn", "--host", *cmd]
    try:
        return run(cmd, capture_output=True, check=False).returncode == 0
    except OSError:
        return False


def sync(layout: Layout, games: list[dict], system_labels: dict[str, str],
         userdata: list[Path] | None = None, force: bool = False, run=subprocess.run) -> dict:
    if not force and steam_running(run):
        return {"ok": False, "error": "Steam is running. Switch to Desktop Mode, exit Steam "
                                       "(Steam menu → Exit), then sync again."}
    users = steam_userdata_dirs() if userdata is None else userdata
    if not users:
        return {"ok": False, "error": "No Steam account found on this device."}
    wanted = build_shortcuts(games, system_labels)
    results = []
    for user in users:
        path = user / "config" / "shortcuts.vdf"
        path.parent.mkdir(parents=True, exist_ok=True)
        data = path.read_bytes() if path.exists() else b""
        current = parse_vdf(data)
        merged, stats = merge(current, wanted)
        if data:
            shutil.copyfile(path, path.with_name("shortcuts.vdf.deckplay-backup"))
        tmp = path.with_name("shortcuts.vdf.tmp")
        tmp.write_bytes(dump_vdf(merged))
        tmp.replace(path)
        stats["artwork"] = copy_artwork(user, games, wanted)
        results.append({"account": user.name, **stats})
    _remember(layout, [g["path"] for g in games])
    return {"ok": True, "accounts": results}


SYNC_FILE = ".steam-sync.json"


def _remember(layout: Layout, paths: list[str]) -> None:
    import json
    layout.root.mkdir(parents=True, exist_ok=True)
    (layout.root / SYNC_FILE).write_text(json.dumps({"paths": sorted(paths)}))


def pending(layout: Layout, games: list[dict]) -> dict:
    """How many games aren't in Steam yet (only meaningful after a first sync)."""
    import json
    try:
        synced = set(json.loads((layout.root / SYNC_FILE).read_text())["paths"])
    except (OSError, ValueError, KeyError):
        return {"synced_before": False, "new_games": 0}
    return {"synced_before": True, "new_games": sum(1 for g in games if g["path"] not in synced)}
