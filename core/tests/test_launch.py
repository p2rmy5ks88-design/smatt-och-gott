import json

from deckplay_core.cli import main
from deckplay_core.launch import Launcher
from deckplay_core.paths import Layout


def _setup(tmp_path, monkeypatch, installed=("retroarch", "rpcs3")):
    layout = Layout(tmp_path / "home")
    layout.create()
    cores = tmp_path / "cores"
    cores.mkdir()
    (cores / "fceumm_libretro.so").write_bytes(b"")
    monkeypatch.setenv("DECKPLAY_LIBRETRO_DIR", str(cores))
    which = lambda name: f"/app/bin/{name}" if name in installed else None
    return layout, cores, Launcher.load(layout, which=which)


def test_nes_game_builds_retroarch_command(tmp_path, monkeypatch):
    layout, cores, launcher = _setup(tmp_path, monkeypatch)
    rom = tmp_path / "homebrew.nes"
    rom.write_bytes(b"NES\x1a")
    plan = launcher.plan(rom)
    assert plan.ok, plan.problems
    assert plan.command == ["retroarch", "-L", f"{cores}/fceumm_libretro.so", str(rom)]


def test_folder_decides_system_over_extension(tmp_path, monkeypatch):
    layout, _, launcher = _setup(tmp_path, monkeypatch)
    game = layout.roms / "ps3" / "MYGAME" / "PS3_GAME" / "USRDIR" / "EBOOT.BIN"
    game.parent.mkdir(parents=True)
    game.write_bytes(b"")
    assert launcher.guess_system(game) == "ps3"
    assert launcher.guess_system(tmp_path / "game.chd") is None  # ambiguous: ps2/segacd
    assert launcher.guess_system(tmp_path / "game.iso") is None   # ps2/psp/gc/wii: folder decides
    assert launcher.guess_system(tmp_path / "game.wbfs") == "wii"


def test_ps3_without_firmware_explains_what_to_do(tmp_path, monkeypatch):
    layout, _, launcher = _setup(tmp_path, monkeypatch)
    game = tmp_path / "EBOOT.BIN"
    game.write_bytes(b"")
    plan = launcher.plan(game, "ps3")
    assert not plan.ok and "firmware" in plan.problems[0]
    (layout.firmware / "ps3").mkdir(parents=True)
    (layout.firmware / "ps3" / "PS3UPDAT.PUP").write_bytes(b"x")
    assert launcher.plan(game, "ps3").ok


def test_unpackaged_and_missing_things_are_reported(tmp_path, monkeypatch):
    layout, cores, launcher = _setup(tmp_path, monkeypatch, installed=())
    rom = tmp_path / "x.nes"
    rom.write_bytes(b"")
    assert any("retroarch emulator is missing" in p for p in launcher.plan(rom).problems)
    (cores / "fceumm_libretro.so").unlink()
    _, _, launcher = _setup(tmp_path / "b", monkeypatch)
    (tmp_path / "b" / "cores" / "fceumm_libretro.so").unlink()
    assert any("Missing RetroArch core" in p for p in launcher.plan(rom).problems)
    x360 = tmp_path / "g.xex"
    x360.write_bytes(b"")
    assert any("experimental" in n for n in launcher.plan(x360).notes)
    assert not launcher.plan(tmp_path / "missing.nes").ok


def test_cli_launch_dry_run(tmp_path, monkeypatch, capsys):
    cores = tmp_path / "cores"
    cores.mkdir()
    (cores / "fceumm_libretro.so").write_bytes(b"")
    monkeypatch.setenv("DECKPLAY_LIBRETRO_DIR", str(cores))
    rom = tmp_path / "x.nes"
    rom.write_bytes(b"")
    code = main(["--home", str(tmp_path / "h"), "--json", "launch", str(rom), "--dry-run"])
    data = json.loads(capsys.readouterr().out)
    # retroarch isn't installed on the test machine, so this reports the problem
    assert data["system"] == "nes"
    assert code == (0 if data["ok"] else 3)


def test_netplay_options(tmp_path, monkeypatch):
    layout, cores, launcher = _setup(tmp_path, monkeypatch)
    rom = tmp_path / "x.nes"
    rom.write_bytes(b"")
    host = launcher.plan(rom, netplay_host=True)
    assert host.ok and host.command[1] == "--host"
    join = launcher.plan(rom, netplay_join="192.168.1.20")
    assert join.command[1:3] == ["--connect", "192.168.1.20"]
    bad = launcher.plan(rom, netplay_join="1.2.3.4; rm -rf ~")
    assert not bad.ok
    eboot = tmp_path / "EBOOT.BIN"
    eboot.write_bytes(b"")
    (layout.firmware / "ps3").mkdir(parents=True)
    (layout.firmware / "ps3" / "PS3UPDAT.PUP").write_bytes(b"x")
    assert any("RetroArch consoles" in p for p in launcher.plan(eboot, "ps3", netplay_host=True).problems)


def test_xbox360_saves_go_to_deckplay(tmp_path, monkeypatch):
    layout, _, launcher = _setup(tmp_path, monkeypatch, installed=("xenia_canary",))
    game = layout.roms / "xbox360" / "default.xex"
    game.write_bytes(b"")
    plan = launcher.plan(game)
    assert plan.ok and f"--content_root={layout.saves}/xbox360" in plan.command
