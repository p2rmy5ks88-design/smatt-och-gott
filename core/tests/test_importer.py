from deckplay_core.cli import main
from deckplay_core.importer import cue_files, import_games
from deckplay_core.paths import Layout


def _usb(tmp_path):
    usb = tmp_path / "usb"
    (usb / "Games" / "Nintendo").mkdir(parents=True)
    (usb / "Games" / "Nintendo" / "Hero [!].sfc").write_bytes(b"snes")
    (usb / "Games" / "Pocket.gba").write_bytes(b"gba")
    (usb / "PSX").mkdir()
    (usb / "PSX" / "Disc Game.cue").write_text('FILE "Disc Game (Track 1).bin" BINARY\n  TRACK 01 MODE2/2352\n')
    (usb / "PSX" / "Disc Game (Track 1).bin").write_bytes(b"track")
    (usb / "mixed.chd").write_bytes(b"?")
    (usb / "notes.txt").write_text("x")
    eboot = usb / "PS3" / "MYGAME" / "PS3_GAME" / "USRDIR" / "EBOOT.BIN"
    eboot.parent.mkdir(parents=True)
    eboot.write_bytes(b"ps3")
    return usb


def test_import_sorts_by_console(tmp_path):
    layout = Layout(tmp_path / "home")
    usb = _usb(tmp_path)
    report = import_games(usb, layout)
    d = report.as_dict()
    assert d["per_system"] == {"snes": 1, "gba": 1, "psx": 1, "ps3": 1}
    assert (layout.roms / "snes" / "Hero [!].sfc").read_bytes() == b"snes"
    assert (layout.roms / "psx" / "Disc Game (Track 1).bin").exists()
    assert (layout.roms / "ps3" / "MYGAME" / "PS3_GAME" / "USRDIR" / "EBOOT.BIN").exists()
    assert d["skipped_ambiguous"] == ["mixed.chd"]
    again = import_games(usb, layout).as_dict()
    assert again["copied"] == 0 and again["already_there"] == 4


def test_cue_files_never_escape(tmp_path):
    cue = tmp_path / "a.cue"
    cue.write_text('FILE "../../etc/passwd" BINARY\nFILE track2.bin BINARY\n')
    assert cue_files(cue) == ["passwd", "track2.bin"]


def test_cli_import(tmp_path, capsys):
    assert main(["--home", str(tmp_path / "h"), "--json", "import", str(_usb(tmp_path))]) == 0
