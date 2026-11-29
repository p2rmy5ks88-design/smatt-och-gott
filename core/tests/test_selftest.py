import subprocess

from deckplay_core import configs
from deckplay_core.paths import Layout
from deckplay_core.selftest import as_dict, make_test_nes_rom, run_selftest


def test_test_rom_is_valid_ines():
    rom = make_test_nes_rom()
    assert rom[:4] == b"NES\x1a" and len(rom) == 16 + 16384 + 8192
    prg = rom[16:16 + 16384]
    assert prg[0x3FFC:0x3FFE] == b"\x00\xc0"          # reset vector -> $C000
    assert prg[:5] == bytes([0x78, 0xD8, 0x4C, 0x02, 0xC0])


def _env(tmp_path):
    from deckplay_core.selftest import packaged_cores
    lib = tmp_path / "libretro"
    lib.mkdir()
    for so in packaged_cores():
        (lib / so).write_bytes(b"")
    import os
    for env, folder, binary in (("DECKPLAY_RPCS3_DIR", "rpcs3", "rpcs3"),
                                ("DECKPLAY_PCSX2_QT_DIR", "pcsx2", "pcsx2-qt"),
                                ("DECKPLAY_XENIA_CANARY_DIR", "xenia", "xenia_canary")):
        b = tmp_path / folder / "usr" / "bin" / binary
        b.parent.mkdir(parents=True)
        b.write_bytes(b"")
        os.environ[env] = str(tmp_path / folder)
    ppsspp = tmp_path / "ppsspp"
    ppsspp.mkdir()
    (ppsspp / "ppge_atlas.zim").write_bytes(b"x")
    os.environ["DECKPLAY_PPSSPP_ASSETS"] = str(ppsspp)
    bindir = tmp_path / "bin"
    bindir.mkdir()
    for exe in ("retroarch", "rpcs3", "pcsx2-qt", "dolphin-emu-nogui", "xenia_canary", "rclone"):
        (bindir / exe).write_bytes(b"")
    auto = tmp_path / "autoconfig" / "udev"
    auto.mkdir(parents=True)
    (auto / "Microsoft X-Box 360 pad.cfg").write_text("x")
    return str(lib), str(tmp_path / "autoconfig")


def test_all_checks_pass_with_working_emulators(tmp_path, monkeypatch):
    monkeypatch.setenv("DISPLAY", ":0")
    lib, auto = _env(tmp_path)
    calls = []

    def run(cmd, **kw):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, "RPCS3 v0.0.43\n", "")

    checks = run_selftest(Layout(tmp_path / "home"), which=lambda n: str(tmp_path / "bin" / n),
                          run=run, libretro_dir=lib, autoconfig_dir=auto)
    assert as_dict(checks)["ok"], [c for c in checks if not c.ok]
    ra = next(c for c in calls if c[0] == "retroarch")
    assert "--max-frames=120" in ra and ra[-2].endswith("selftest.nes")
    assert not (tmp_path / "home" / ".selftest").exists()   # cleaned up


def test_failures_are_reported(tmp_path, monkeypatch):
    monkeypatch.setenv("DISPLAY", ":0")
    lib, auto = _env(tmp_path)

    def run(cmd, **kw):
        return subprocess.CompletedProcess(cmd, 1, "", "core crashed")

    checks = run_selftest(Layout(tmp_path / "home"), which=lambda n: str(tmp_path / "bin" / n),
                          run=run, libretro_dir=lib, autoconfig_dir=auto)
    failed = {c.name for c in checks if not c.ok}
    assert "RetroArch boots an NES program" in failed and "rpcs3 starts" in failed
    assert "pcsx2-qt starts" in failed and "Core snes9x_libretro.so" in failed
    checks = run_selftest(Layout(tmp_path / "h2"), which=lambda n: None,
                          libretro_dir=lib, autoconfig_dir=auto)
    assert {"retroarch installed", "rpcs3 installed", "pcsx2-qt installed"} <= {c.name for c in checks if not c.ok}


def test_retroarch_config_has_stability_defaults(tmp_path):
    s = configs.retroarch_settings(Layout(tmp_path))
    assert s["menu_driver"] == "rgui" and s["input_autodetect_enable"] == "true"
    assert s["joypad_autoconfig_dir"].endswith("autoconfig") and s["quit_press_twice"] == "false"


def test_library_check_reports_missing_libraries(tmp_path):
    from deckplay_core.selftest import library_check
    binary = tmp_path / "usr" / "bin" / "rpcs3"
    binary.parent.mkdir(parents=True)
    binary.write_bytes(b"")
    ok_out = "libQt6Core.so.6 => /app/rpcs3/usr/lib/libQt6Core.so.6\n"
    run = lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, ok_out, "")
    assert library_check("x", binary, tmp_path / "usr" / "lib", run).ok
    run = lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, "libfoo.so.1 => not found\n", "")
    check = library_check("x", binary, None, run)
    assert not check.ok and "libfoo.so.1" in check.detail
    assert not library_check("x", tmp_path / "nope", None, run).ok


def test_packaged_cores_listed_once():
    from deckplay_core.selftest import packaged_cores
    cores = packaged_cores()
    assert "fceumm_libretro.so" in cores and "mednafen_psx_libretro.so" in cores
    assert cores.count("gambatte_libretro.so") == 1 and cores.count("genesis_plus_gx_libretro.so") == 1


def test_pcsx2_help_with_exit_1_counts_as_started(tmp_path, monkeypatch):
    monkeypatch.setenv("DISPLAY", ":0")
    lib, auto = _env(tmp_path)

    def run(cmd, **kw):
        if cmd[0] == "pcsx2-qt":
            return subprocess.CompletedProcess(cmd, 1, "  -fullscreen: Enters fullscreen mode\n", "")
        return subprocess.CompletedProcess(cmd, 0, "ok\n", "")

    checks = run_selftest(Layout(tmp_path / "home"), which=lambda n: str(tmp_path / "bin" / n),
                          run=run, libretro_dir=lib, autoconfig_dir=auto)
    assert next(c for c in checks if c.name == "pcsx2-qt starts").ok
