import io
import json
from pathlib import Path

from deckplay_core import pergame
from deckplay_core.cli import main
from deckplay_core.paths import Layout

ROOT = Path(__file__).resolve().parents[2]


class Resp(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self, *a): self.close()


def test_bundled_presets_match_repo_file():
    assert (ROOT / "presets/presets.json").read_text() == \
        (ROOT / "core/deckplay_core/data/presets.json").read_text()


def test_precedence_user_over_game_over_console(tmp_path):
    layout = Layout(tmp_path)
    presets = {"systems": {"psx": {"*": {"aspect": "4:3", "smooth": False},
                                   "my game": {"aspect": "16:9"}}}}
    rom = "/roms/psx/My Game (USA).cue"
    assert pergame.effective(layout, "psx", "My Game", rom, presets) == {"aspect": "16:9", "smooth": False}
    pergame.set_user_setting(layout, rom, "smooth", True)
    assert pergame.effective(layout, "psx", "My Game", rom, presets)["smooth"] is True
    pergame.reset_user_settings(layout, rom)
    assert pergame.effective(layout, "psx", "My Game", rom, presets)["smooth"] is False


def test_downloaded_presets_are_sanitised(tmp_path):
    layout = Layout(tmp_path)
    evil = {"version": 2, "systems": {"nes": {"*": {"aspect": "4:3", "video_driver": "evil",
                                                    "runahead": 99},
                                              "Cool Game (USA)": {"smooth": True}}}}
    r = pergame.update_presets(layout, lambda req, timeout: Resp(json.dumps(evil).encode()))
    assert r == {"ok": True, "presets": 2, "version": 2}
    stored = pergame.load_presets(layout)["systems"]["nes"]
    assert stored["*"] == {"aspect": "4:3"} and stored["cool game"] == {"smooth": True}
    bad = pergame.update_presets(layout, lambda req, timeout: Resp(b"<html>"))
    assert not bad["ok"]
    assert not pergame.update_presets(layout, url="https://evil.example.com/p.json")["ok"]


def test_override_file(tmp_path):
    path = pergame.write_game_override("Beetle PSX", Path("/r/My Game.cue"),
                                       {"aspect": "16:9", "runahead": 1}, base=tmp_path)
    text = path.read_text()
    assert path == tmp_path / "Beetle PSX" / "My Game.cfg"
    assert 'aspect_ratio_index = "1"' in text and 'run_ahead_frames = "1"' in text
    assert pergame.write_game_override("Beetle PSX", Path("/r/My Game.cue"), {}, base=tmp_path) is None
    assert not path.exists()


def test_cli_game_settings_and_launch_writes_override(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    cores = tmp_path / "cores"
    cores.mkdir()
    (cores / "snes9x_libretro.so").write_bytes(b"")
    monkeypatch.setenv("DECKPLAY_LIBRETRO_DIR", str(cores))
    home = tmp_path / "h"
    Layout(home).create()
    rom = home / "roms" / "snes" / "Hero.sfc"
    rom.write_bytes(b"")
    assert main(["--home", str(home), "--json", "game-settings", str(rom), "aspect", "16:9"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["effective"]["aspect"] == "16:9" and data["supported"]
    assert data["effective"]["runahead"] == 1          # from the console preset
    import deckplay_core.launch as launch_mod
    monkeypatch.setattr(launch_mod.Launcher, "run", staticmethod(lambda plan: 0))
    fakebin = tmp_path / "bin"
    fakebin.mkdir()
    (fakebin / "retroarch").write_text("#!/bin/sh\n")
    (fakebin / "retroarch").chmod(0o755)
    monkeypatch.setenv("PATH", f"{fakebin}:" + __import__("os").environ["PATH"])
    assert main(["--home", str(home), "launch", str(rom)]) == 0
    override = tmp_path / "cfg" / "retroarch" / "config" / "Snes9x" / "Hero.cfg"
    assert 'aspect_ratio_index = "1"' in override.read_text()


def test_list_states_and_start_from_one(tmp_path, monkeypatch):
    import os
    layout = Layout(tmp_path / "h")
    folder = layout.states / "retroarch" / "Snes9x"
    folder.mkdir(parents=True)
    for name, t in (("Hero.state", 100), ("Hero.state3", 300), ("Hero.state3.png", 300),
                    ("Other.state1", 200), ("Hero.srm", 50)):
        (folder / name).write_bytes(b"x")
        os.utime(folder / name, (t, t))
    states = pergame.list_states(layout, "/roms/snes/Hero.sfc")
    assert [s["slot"] for s in states] == [3, 0]
    assert states[0]["thumbnail"].endswith("Hero.state3.png") and states[1]["thumbnail"] is None

    from deckplay_core.launch import Launcher
    cores = tmp_path / "cores"
    cores.mkdir()
    (cores / "snes9x_libretro.so").write_bytes(b"")
    monkeypatch.setenv("DECKPLAY_LIBRETRO_DIR", str(cores))
    rom = tmp_path / "Hero.sfc"
    rom.write_bytes(b"")
    plan = Launcher.load(layout, which=lambda n: "/app/bin/" + n).plan(rom, state_slot=3)
    assert plan.ok and plan.command[1] == "--entryslot=3"
