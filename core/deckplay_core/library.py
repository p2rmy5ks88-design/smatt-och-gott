"""List the user's games from ~/DeckPlay/roms/<system>/ and remember what was played.

The launcher shows this list; nothing is copied or renamed. Titles come from file
names with tags like "(Europe)" or "[!]" removed.
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import asdict, dataclass
from pathlib import Path

from .launch import Launcher
from .paths import Layout

HISTORY_FILE = ".history.json"
_TAGS = re.compile(r"\s*[\(\[][^\)\]]*[\)\]]")


@dataclass
class Game:
    system: str
    title: str
    path: str
    last_played: float | None = None
    play_count: int = 0
    favorite: bool = False
    cover: str | None = None


def clean_title(name: str) -> str:
    title = _TAGS.sub("", name).replace("_", " ").strip()
    return re.sub(r"\s{2,}", " ", title) or name


def _ps3_games(folder: Path) -> list[tuple[str, Path]]:
    """PS3 games are folders: <Game>/PS3_GAME/USRDIR/EBOOT.BIN (disc) or <Game>/USRDIR/EBOOT.BIN."""
    found = []
    for game_dir in sorted(p for p in folder.iterdir() if p.is_dir()):
        for rel in ("PS3_GAME/USRDIR/EBOOT.BIN", "USRDIR/EBOOT.BIN"):
            eboot = game_dir / rel
            if eboot.is_file():
                found.append((game_dir.name, eboot))
                break
    return found


def load_history(layout: Layout) -> dict:
    path = layout.root / HISTORY_FILE
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return {}


def _save_history(layout: Layout, history: dict) -> None:
    layout.root.mkdir(parents=True, exist_ok=True)
    tmp = layout.root / (HISTORY_FILE + ".tmp")
    tmp.write_text(json.dumps(history, indent=1))
    tmp.replace(layout.root / HISTORY_FILE)


def record_play(layout: Layout, game_path: str | Path, when: float | None = None) -> None:
    history = load_history(layout)
    key = str(Path(game_path))
    entry = history.get(key, {"count": 0})
    entry["count"] = int(entry.get("count", 0)) + 1
    entry["last_played"] = when if when is not None else time.time()
    history[key] = entry
    _save_history(layout, history)


def set_favorite(layout: Layout, game_path: str | Path, on: bool) -> bool:
    history = load_history(layout)
    key = str(Path(game_path))
    entry = history.get(key, {"count": 0})
    entry["favorite"] = bool(on)
    history[key] = entry
    _save_history(layout, history)
    return bool(on)


def list_games(layout: Layout, launcher: Launcher | None = None) -> list[Game]:
    launcher = launcher or Launcher.load(layout)
    history = load_history(layout)
    games: list[Game] = []
    for system, cfg in sorted(launcher.systems.items()):
        folder = layout.roms / system
        if not folder.is_dir():
            continue
        if system == "ps3":
            entries = _ps3_games(folder)
        else:
            exts = {e for e in cfg["extensions"] if e}
            entries = [(p.stem, p) for p in sorted(folder.rglob("*"))
                       if p.is_file() and p.suffix.lower() in exts]
        for name, path in entries:
            h = history.get(str(path), {})
            games.append(Game(system, clean_title(name), str(path),
                              h.get("last_played"), int(h.get("count", 0)),
                              bool(h.get("favorite", False))))
    return games


def library_dict(layout: Layout, recent: int = 6) -> dict:
    from .artwork import cover_path
    games = list_games(layout)
    for g in games:
        c = cover_path(layout, g)
        g.cover = str(c) if c else None
    played = sorted((g for g in games if g.last_played), key=lambda g: -g.last_played)
    counts: dict[str, int] = {}
    for g in games:
        counts[g.system] = counts.get(g.system, 0) + 1
    return {
        "games": [asdict(g) for g in sorted(games, key=lambda g: (g.title.lower(), g.system))],
        "recent": [asdict(g) for g in played[:recent]],
        "systems": counts,
        "favorites": sum(1 for g in games if g.favorite),
    }
