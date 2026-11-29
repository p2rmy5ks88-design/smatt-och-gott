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
    lib = tmp_path / "libretro"
    lib.mkdir()
    (lib / "fceumm_libretro.so").write_bytes(b"")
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

    checks = run_selftest(Layout(tmp_path / "home"), which=lambda n: "/app/bin/" + n,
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

    checks = run_selftest(Layout(tmp_path / "home"), which=lambda n: "/app/bin/" + n,
                          run=run, libretro_dir=lib, autoconfig_dir=auto)
    failed = {c.name for c in checks if not c.ok}
    assert failed == {"RetroArch boots an NES program", "RPCS3 starts"}
    checks = run_selftest(Layout(tmp_path / "h2"), which=lambda n: None,
                          libretro_dir=lib, autoconfig_dir=auto)
    assert {c.name for c in checks if not c.ok} == {"retroarch installed", "rpcs3 installed"}


def test_retroarch_config_has_stability_defaults(tmp_path):
    s = configs.retroarch_settings(Layout(tmp_path))
    assert s["menu_driver"] == "rgui" and s["input_autodetect_enable"] == "true"
    assert s["joypad_autoconfig_dir"].endswith("autoconfig") and s["quit_press_twice"] == "false"


def test_rpcs3_without_screen_checks_libraries(tmp_path, monkeypatch):
    from deckplay_core.selftest import rpcs3_libraries_check
    appdir = tmp_path / "rpcs3"
    (appdir / "usr" / "bin").mkdir(parents=True)
    (appdir / "usr" / "bin" / "rpcs3").write_bytes(b"")
    monkeypatch.setenv("DECKPLAY_RPCS3_DIR", str(appdir))
    ok_out = "libQt6Core.so.6 => /app/rpcs3/usr/lib/libQt6Core.so.6\n"
    run = lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, ok_out, "")
    assert rpcs3_libraries_check(run).ok
    bad = "libfoo.so.1 => not found\n"
    run = lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, bad, "")
    check = rpcs3_libraries_check(run)
    assert not check.ok and "libfoo.so.1" in check.detail
