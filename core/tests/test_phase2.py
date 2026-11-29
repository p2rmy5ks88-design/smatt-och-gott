import tarfile

import pytest

from deckplay_core import configs
from deckplay_core.backup import (backup_if_new_version, create_backup, list_backups,
                                  restore_backup)
from deckplay_core.cli import main
from deckplay_core.controllers import is_docked, list_joysticks, player_order
from deckplay_core.firmware import FirmwareDB
from deckplay_core.launch import Launcher
from deckplay_core.paths import Layout

# --- RetroArch config ------------------------------------------------------

def test_merge_keeps_user_lines_and_replaces_managed(tmp_path):
    old = '# my comment\nvideo_driver = "vulkan"\nsystem_directory = "/old"\n'
    new = configs.merge_cfg(old, {"system_directory": "/new", "added": "1"})
    assert new.splitlines() == ['# my comment', 'video_driver = "vulkan"',
                                'system_directory = "/new"', 'added = "1"']
    assert configs.merge_cfg(new, {"system_directory": "/new", "added": "1"}) == new


def test_write_retroarch_sets_paths_hotkeys_and_players(tmp_path):
    layout = Layout(tmp_path / "home")
    cfg = tmp_path / "ra" / "retroarch.cfg"
    cfg.parent.mkdir()
    cfg.write_text('video_driver = "vulkan"\n')
    configs.write_retroarch(layout, cfg, player_order=[1, 0])
    values = configs.read_cfg(cfg.read_text())
    assert values["video_driver"] == "vulkan"
    assert values["system_directory"] == str(layout.bios)
    assert values["input_enable_hotkey_btn"] == "6"      # Select
    assert values["input_save_state_btn"] == "5"         # R1
    assert values["input_player1_joypad_index"] == "1"   # external pad first
    assert (layout.saves / "retroarch").is_dir()


def test_hotkey_help_is_readable():
    lines = configs.hotkey_help()
    assert "Select + R1: Save state" in lines and len(lines) == 6


# --- controllers -----------------------------------------------------------

DEVICES = """I: Bus=0003 Vendor=28de Product=1205 Version=0111
N: Name="Valve Software Steam Deck Controller"
H: Handlers=event5 js0

I: Bus=0005 Vendor=054c Product=0ce6 Version=8100
N: Name="DualSense Wireless Controller"
H: Handlers=event9 js1

I: Bus=0011 Vendor=0001 Product=0001 Version=ab41
N: Name="AT Translated Set 2 keyboard"
H: Handlers=sysrq kbd event0
"""


def test_list_joysticks_skips_keyboards(tmp_path):
    f = tmp_path / "devices"
    f.write_text(DEVICES)
    pads = list_joysticks(f)
    assert [(j.index, j.builtin) for j in pads] == [(0, True), (1, False)]
    assert list_joysticks(tmp_path / "none") == []


def _drm(tmp_path, statuses):
    for name, status in statuses.items():
        d = tmp_path / "drm" / name
        d.mkdir(parents=True)
        (d / "status").write_text(status + "\n")
    return tmp_path / "drm"


def test_docked_detection(tmp_path):
    assert not is_docked(_drm(tmp_path / "a", {"card0-eDP-1": "connected",
                                               "card0-DP-1": "disconnected"}))
    assert is_docked(_drm(tmp_path / "b", {"card0-eDP-1": "connected",
                                           "card0-DP-1": "connected"}))
    assert not is_docked(tmp_path / "missing")


def test_player_order(tmp_path):
    f = tmp_path / "devices"
    f.write_text(DEVICES)
    pads = list_joysticks(f)
    assert player_order(pads, docked=True) == [1, 0]
    assert player_order(pads, docked=False) == [0, 1]
    assert player_order(pads[:1], docked=True) == [0]


# --- backups ---------------------------------------------------------------

def _with_saves(tmp_path):
    layout = Layout(tmp_path / "home")
    (layout.saves / "retroarch").mkdir(parents=True)
    (layout.saves / "retroarch" / "mario.srm").write_bytes(b"level 8")
    return layout


def test_backup_restore_roundtrip(tmp_path):
    layout = _with_saves(tmp_path)
    backup = create_backup(layout)
    save = layout.saves / "retroarch" / "mario.srm"
    save.write_bytes(b"corrupted")
    (layout.saves / "new.srm").write_bytes(b"x")
    safety = restore_backup(layout, backup)
    assert save.read_bytes() == b"level 8"
    assert not (layout.saves / "new.srm").exists()
    restore_backup(layout, safety)  # a restore can be undone
    assert save.read_bytes() == b"corrupted"


def test_backup_keeps_newest_five_and_skips_empty(tmp_path):
    assert create_backup(Layout(tmp_path / "empty")) is None
    layout = _with_saves(tmp_path)
    for _ in range(7):
        create_backup(layout)
    assert len(list_backups(layout)) == 5


def test_restore_rejects_unsafe_archive(tmp_path):
    layout = _with_saves(tmp_path)
    evil = tmp_path / "evil.tar.gz"
    payload = tmp_path / "p"
    payload.write_text("x")
    with tarfile.open(evil, "w:gz") as tar:
        tar.add(payload, arcname="../escape.txt")
    with pytest.raises(ValueError):
        restore_backup(layout, evil)
    assert (layout.saves / "retroarch" / "mario.srm").exists()


def test_auto_backup_only_on_version_change(tmp_path):
    layout = _with_saves(tmp_path)
    assert backup_if_new_version(layout, "0.1.0") is None   # first run
    assert backup_if_new_version(layout, "0.1.0") is None   # same version
    assert "update-0-1-0-to-0-2-0" in backup_if_new_version(layout, "0.2.0").name


# --- safe mode & firmware hand-off -----------------------------------------

def test_safe_mode_uses_minimal_retroarch_config(tmp_path, monkeypatch):
    layout = Layout(tmp_path / "home")
    cores = tmp_path / "cores"
    cores.mkdir()
    (cores / "fceumm_libretro.so").write_bytes(b"")
    monkeypatch.setenv("DECKPLAY_LIBRETRO_DIR", str(cores))
    rom = tmp_path / "x.nes"
    rom.write_bytes(b"")
    launcher = Launcher.load(layout, which=lambda n: "/app/bin/" + n)
    plan = launcher.plan(rom, safe=True)
    assert plan.command[1] == "-c" and plan.command[2].endswith("retroarch-safe.cfg")
    game = tmp_path / "EBOOT.BIN"
    game.write_bytes(b"")
    assert launcher.plan(game, "ps3", safe=True).notes


def test_firmware_handed_to_rpcs3(tmp_path):
    calls = []

    class Proc:
        returncode = 0

    result = FirmwareDB.install_into_emulator(
        tmp_path / "PS3UPDAT.PUP", which=lambda n: "/app/bin/rpcs3",
        run=lambda cmd, check: calls.append(cmd) or Proc())
    assert result == "ok" and calls[0][:2] == ["rpcs3", "--installfw"]
    assert FirmwareDB.install_into_emulator(tmp_path / "x", which=lambda n: None).startswith("skipped")


def test_cli_backup_and_hotkeys(tmp_path, capsys):
    layout = _with_saves(tmp_path)
    home = str(layout.root)
    assert main(["--home", home, "backup"]) == 0
    assert main(["--home", home, "backup", "--list"]) == 0
    assert "deckplay-" in capsys.readouterr().out
    assert main(["--home", home, "hotkeys"]) == 0
    assert "Select + Start: Quit game" in capsys.readouterr().out


def test_cli_configure_writes_retroarch_cfg(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    assert main(["--home", str(tmp_path / "h"), "--json", "configure"]) == 0
    cfg = tmp_path / "cfg" / "retroarch" / "retroarch.cfg"
    assert configs.read_cfg(cfg.read_text())["system_directory"] == str(tmp_path / "h" / "bios")


def test_newest_backup_survives_pruning(tmp_path):
    layout = _with_saves(tmp_path)
    made = [create_backup(layout, keep=3) for _ in range(5)]
    assert list_backups(layout) == made[-3:]


def test_cli_restore_only_accepts_backup_names(tmp_path):
    assert main(["--home", str(tmp_path), "restore", "../../etc/passwd"]) == 4


# --- RPCS3 settings & PS3 saves in backups ---------------------------------

def test_set_yaml_key_edits_only_target():
    text = "Core:\n  PPU Decoder: Recompiler (LLVM)\nMiscellaneous:\n  Start games in fullscreen mode: false\n  Other: 1\nVideo:\n  Renderer: Vulkan\n"
    out = configs.set_yaml_key(text, "Miscellaneous", "Start games in fullscreen mode", "true")
    assert "  Start games in fullscreen mode: true" in out and "  Other: 1" in out
    assert "PPU Decoder: Recompiler (LLVM)" in out and "Renderer: Vulkan" in out
    out = configs.set_yaml_key(out, "Miscellaneous", "Exit RPCS3 when process finishes", "true")
    lines = out.splitlines()
    assert lines.index("  Exit RPCS3 when process finishes: true") < lines.index("Video:")
    assert configs.set_yaml_key("", "New", "k", "v") == "New:\n  k: v\n"
    assert configs.set_yaml_key("/games/: old/\n", None, "/games/", "new/") == "/games/: new/\n"


def test_write_rpcs3(tmp_path):
    layout = Layout(tmp_path / "home")
    folder = tmp_path / "rpcs3"
    cfg = configs.write_rpcs3(layout, folder)
    assert "  Start games in fullscreen mode: true" in cfg.read_text()
    assert f"/games/: {layout.roms / 'ps3'}/" in (folder / "vfs.yml").read_text()
    before = cfg.read_text()
    configs.write_rpcs3(layout, folder)
    assert cfg.read_text() == before


def test_backup_includes_ps3_saves(tmp_path):
    layout = _with_saves(tmp_path)
    ps3 = tmp_path / "rpcs3" / "savedata"
    (ps3 / "BLUS00001").mkdir(parents=True)
    (ps3 / "BLUS00001" / "SAVE.DAT").write_bytes(b"ps3 progress")
    extras = {"ps3-savedata": ps3}
    backup = create_backup(layout, extras=extras)
    (ps3 / "BLUS00001" / "SAVE.DAT").write_bytes(b"broken")
    restore_backup(layout, backup, extras=extras)
    assert (ps3 / "BLUS00001" / "SAVE.DAT").read_bytes() == b"ps3 progress"
    with pytest.raises(ValueError):           # unknown extra folder in archive = rejected
        restore_backup(layout, backup, extras={})


# --- PS2 / PCSX2 and BIOS checks at launch ---------------------------------

def test_set_ini_key():
    text = "[UI]\nSetupWizardIncomplete = true\nTheme = dark\n\n[Folders]\nBios = /old\n"
    out = configs.set_ini_key(text, "UI", "SetupWizardIncomplete", "false")
    out = configs.set_ini_key(out, "Folders", "Bios", "/new")
    out = configs.set_ini_key(out, "UI", "ConfirmShutdown", "false")
    out = configs.set_ini_key(out, "Pad1", "Cross", "SDL-0/A")
    assert "SetupWizardIncomplete = false" in out and "Theme = dark" in out
    assert "Bios = /new" in out and out.endswith("[Pad1]\nCross = SDL-0/A\n")
    lines = out.splitlines()
    assert lines.index("ConfirmShutdown = false") < lines.index("[Folders]")


def test_write_pcsx2(tmp_path):
    layout = Layout(tmp_path / "home")
    ini = tmp_path / "PCSX2.ini"
    configs.write_pcsx2(layout, ini)
    text = ini.read_text()
    assert "SetupWizardIncomplete = false" in text
    assert f"Bios = {layout.bios / 'ps2'}" in text and "Cross = SDL-0/A" in text
    assert "BIOS =" not in text                       # no BIOS yet: nothing picked
    (layout.bios / "ps2" / "SCPH-70012.bin").write_bytes(b"x")
    configs.write_pcsx2(layout, ini)
    assert "BIOS = SCPH-70012.bin" in ini.read_text()
    assert "ShutdownVM = SDL-0/Back & SDL-0/Start" in ini.read_text()


def test_launch_checks_bios(tmp_path, monkeypatch):
    layout = Layout(tmp_path / "home")
    layout.create()
    cores = tmp_path / "cores"
    cores.mkdir()
    (cores / "mednafen_psx_libretro.so").write_bytes(b"")
    monkeypatch.setenv("DECKPLAY_LIBRETRO_DIR", str(cores))
    launcher = Launcher.load(layout, which=lambda n: "/app/bin/" + n)
    psx = layout.roms / "psx" / "game.cue"
    psx.write_text("FILE")
    assert any("PSX BIOS is missing" in p for p in launcher.plan(psx).problems)
    (layout.bios / "scph5502.bin").write_bytes(b"x")
    assert launcher.plan(psx).ok
    ps2 = layout.roms / "ps2" / "game.iso"
    ps2.write_bytes(b"")
    assert any("No PS2 BIOS" in p for p in launcher.plan(ps2).problems)
    (layout.bios / "ps2").mkdir()
    (layout.bios / "ps2" / "bios.BIN").write_bytes(b"x")
    assert launcher.plan(ps2).ok


# --- Dolphin and PPSSPP ------------------------------------------------------

def test_write_dolphin(tmp_path):
    layout = Layout(tmp_path / "home")
    folder = tmp_path / "dolphin-emu"
    (folder).mkdir()
    (folder / "Dolphin.ini").write_text("[Display]\nFullscreen = False\nRenderToMain = True\n")
    configs.write_dolphin(layout, folder)
    main = (folder / "Dolphin.ini").read_text()
    assert "Fullscreen = True" in main and "RenderToMain = True" in main
    assert f"ISOPath0 = {layout.roms / 'gc'}" in main and "Enabled = False" in main
    pad = (folder / "GCPadNew.ini").read_text()
    assert "[GCPad1]" in pad and "Device = SDL/0/Steam Virtual Gamepad" in pad
    assert "Buttons/A = `Button S`" in pad
    assert "Extension = Nunchuk" in (folder / "WiimoteNew.ini").read_text()
    assert "General/Exit = `Back` & `Start`" in (folder / "Hotkeys.ini").read_text()


def test_ppsspp_assets_copied_once(tmp_path):
    layout = Layout(tmp_path / "home")
    src = tmp_path / "assets"
    (src / "flash0" / "font").mkdir(parents=True)
    (src / "ppge_atlas.zim").write_bytes(b"x")
    assert configs.install_ppsspp_assets(layout, src)
    assert (layout.bios / "PPSSPP" / "ppge_atlas.zim").exists()
    (layout.bios / "PPSSPP" / "ppge_atlas.zim").write_bytes(b"user changed")
    configs.install_ppsspp_assets(layout, src)
    assert (layout.bios / "PPSSPP" / "ppge_atlas.zim").read_bytes() == b"user changed"
    assert not configs.install_ppsspp_assets(Layout(tmp_path / "h2"), tmp_path / "missing")


def test_backups_cover_dolphin_saves(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    extras = configs.extra_save_dirs()
    assert extras["gamecube-memcards"] == tmp_path / "data" / "dolphin-emu" / "GC"
    assert "wii-saves" in extras and "ps3-savedata" in extras
