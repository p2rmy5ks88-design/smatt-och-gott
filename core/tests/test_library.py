import json

from deckplay_core.cli import main
from deckplay_core.library import clean_title, library_dict, list_games, record_play
from deckplay_core.paths import Layout


def _games(tmp_path):
    layout = Layout(tmp_path / "home")
    layout.create()
    (layout.roms / "nes" / "Cool Game (USA) [!].nes").write_bytes(b"")
    (layout.roms / "nes" / "notes.txt").write_text("not a game")
    (layout.roms / "gba" / "sub").mkdir()
    (layout.roms / "gba" / "sub" / "Pocket_Quest (Europe).gba").write_bytes(b"")
    eboot = layout.roms / "ps3" / "MY GAME [BLUS00001]" / "PS3_GAME" / "USRDIR" / "EBOOT.BIN"
    eboot.parent.mkdir(parents=True)
    eboot.write_bytes(b"")
    (layout.roms / "ps3" / "empty folder").mkdir()
    return layout, eboot


def test_clean_title():
    assert clean_title("Cool Game (USA) [!]") == "Cool Game"
    assert clean_title("Pocket_Quest (Europe)") == "Pocket Quest"
    assert clean_title("(Beta)") == "(Beta)"


def test_list_games_finds_files_and_ps3_folders(tmp_path):
    layout, eboot = _games(tmp_path)
    games = {(g.system, g.title) for g in list_games(layout)}
    assert games == {("nes", "Cool Game"), ("gba", "Pocket Quest"), ("ps3", "MY GAME")}
    ps3 = [g for g in list_games(layout) if g.system == "ps3"][0]
    assert ps3.path == str(eboot)


def test_history_and_recent(tmp_path):
    layout, eboot = _games(tmp_path)
    nes = str(layout.roms / "nes" / "Cool Game (USA) [!].nes")
    record_play(layout, nes, when=100)
    record_play(layout, eboot, when=200)
    record_play(layout, nes, when=300)
    data = library_dict(layout)
    assert [g["title"] for g in data["recent"]] == ["Cool Game", "MY GAME"]
    assert data["recent"][0]["play_count"] == 2
    assert data["systems"] == {"gba": 1, "nes": 1, "ps3": 1}


def test_cli_library_json(tmp_path, capsys):
    layout, _ = _games(tmp_path)
    assert main(["--home", str(layout.root), "--json", "library"]) == 0
    assert len(json.loads(capsys.readouterr().out)["games"]) == 3


def test_cli_status_and_setup_done(tmp_path, capsys):
    home = str(tmp_path / "h")
    assert main(["--home", home, "--json", "status"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["firmware"] == {"ps3": False, "psvita": False} and not data["setup_done"]
    assert main(["--home", home, "setup-done"]) == 0
    capsys.readouterr()
    main(["--home", home, "--json", "status"])
    assert json.loads(capsys.readouterr().out)["setup_done"]


def test_favorites(tmp_path, capsys):
    layout, eboot = _games(tmp_path)
    assert main(["--home", str(layout.root), "favorite", str(eboot), "on"]) == 0
    data = library_dict(layout)
    assert data["favorites"] == 1
    assert [g["title"] for g in data["games"] if g["favorite"]] == ["MY GAME"]
    main(["--home", str(layout.root), "favorite", str(eboot), "off"])
    assert library_dict(layout)["favorites"] == 0
    assert main(["--home", str(layout.root), "favorite", str(eboot), "maybe"]) == 4
