import struct

from deckplay_core import steam
from deckplay_core.cli import main
from deckplay_core.paths import Layout


def _foreign_vdf() -> bytes:
    """A shortcuts.vdf with one non-DeckPlay shortcut, written the way Steam does."""
    def s(k, v): return b"\x01" + k.encode() + b"\x00" + v.encode() + b"\x00"
    def i(k, v): return b"\x02" + k.encode() + b"\x00" + struct.pack("<i", v)
    entry = (i("appid", -123456) + s("AppName", "Heroic") + s("Exe", '"/usr/bin/heroic"')
             + s("LaunchOptions", "") + i("IsHidden", 0)
             + b"\x00tags\x00" + s("0", "Launchers") + b"\x08")
    return b"\x00shortcuts\x00" + b"\x000\x00" + entry + b"\x08" + b"\x08" + b"\x08"


GAMES = [
    {"system": "nes", "title": "Example", "path": "/home/deck/DeckPlay/roms/nes/Example.nes"},
    {"system": "snes", "title": "Example", "path": "/home/deck/DeckPlay/roms/snes/Example.sfc"},
    {"system": "ps3", "title": 'Quote "Game"', "path": "/home/deck/DeckPlay/roms/ps3/Q/EBOOT.BIN"},
]
LABELS = {"nes": "NES", "snes": "SNES", "ps3": "PS3"}


def test_vdf_roundtrip_is_exact():
    data = _foreign_vdf()
    assert steam.dump_vdf(steam.parse_vdf(data)) == data


def test_appid_matches_steams_formula():
    # crc32 of exe+name with the top bit set, as Steam computes for non-Steam shortcuts
    assert steam.shortcut_appid('"/usr/bin/flatpak"', "Example") & 0x80000000


def _user(tmp_path):
    user = tmp_path / "userdata" / "12345"
    (user / "config").mkdir(parents=True)
    (user / "config" / "shortcuts.vdf").write_bytes(_foreign_vdf())
    return user


def test_sync_keeps_other_shortcuts_and_dedupes_names(tmp_path):
    user = _user(tmp_path)
    no_steam = lambda cmd, **kw: type("P", (), {"returncode": 1})()
    result = steam.sync(Layout(tmp_path), GAMES, LABELS, userdata=[user], run=no_steam)
    assert result["ok"] and result["accounts"][0]["added"] == 3
    data = steam.parse_vdf((user / "config" / "shortcuts.vdf").read_bytes())
    entries = list(data["shortcuts"].values())
    names = [e["AppName"] for e in entries]
    assert names[0] == "Heroic"                                   # untouched, still first
    assert "Example (NES)" in names and "Example (SNES)" in names
    ps3 = next(e for e in entries if e["AppName"].startswith("Quote"))
    assert ps3["LaunchOptions"].endswith('launch "/home/deck/DeckPlay/roms/ps3/Q/EBOOT.BIN"')
    assert (user / "config" / "shortcuts.vdf.deckplay-backup").exists()

    again = steam.sync(Layout(tmp_path), GAMES[:1], LABELS, userdata=[user], run=no_steam)
    assert again["accounts"][0]["removed"] == 3 and again["accounts"][0]["added"] == 1
    removed = steam.sync(Layout(tmp_path), [], LABELS, userdata=[user], run=no_steam)
    entries = steam.parse_vdf((user / "config" / "shortcuts.vdf").read_bytes())["shortcuts"]
    assert [e["AppName"] for e in entries.values()] == ["Heroic"] and removed["ok"]


def test_refuses_while_steam_runs(tmp_path):
    user = _user(tmp_path)
    running = lambda cmd, **kw: type("P", (), {"returncode": 0})()
    result = steam.sync(Layout(tmp_path), GAMES, LABELS, userdata=[user], run=running)
    assert not result["ok"] and "Steam is running" in result["error"]
    assert steam.dump_vdf(steam.parse_vdf((user / "config" / "shortcuts.vdf").read_bytes())) == _foreign_vdf()


def test_finds_accounts(tmp_path):
    (tmp_path / ".local/share/Steam/userdata/0").mkdir(parents=True)
    (tmp_path / ".local/share/Steam/userdata/987").mkdir(parents=True)
    assert [d.name for d in steam.steam_userdata_dirs(tmp_path)] == ["987"]


def test_cli_without_steam(tmp_path, monkeypatch):
    monkeypatch.setenv("DECKPLAY_STEAM_HOME", str(tmp_path / "nohome"))
    monkeypatch.setattr(steam, "steam_running", lambda run=None: False)
    assert main(["--home", str(tmp_path / "h"), "steam-sync"]) == 1


def test_pending_counts_new_games(tmp_path):
    layout = Layout(tmp_path)
    assert steam.pending(layout, GAMES) == {"synced_before": False, "new_games": 0}
    no_steam = lambda cmd, **kw: type("P", (), {"returncode": 1})()
    steam.sync(layout, GAMES[:2], LABELS, userdata=[_user(tmp_path)], run=no_steam)
    assert steam.pending(layout, GAMES) == {"synced_before": True, "new_games": 1}
