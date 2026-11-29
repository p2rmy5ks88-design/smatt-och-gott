import subprocess

from deckplay_core import host
from deckplay_core.launch import Launcher
from deckplay_core.paths import Layout


def test_switch_launch_uses_flathub_ryujinx(tmp_path):
    layout = Layout(tmp_path / "home")
    layout.create()
    game = layout.roms / "switch" / "Game.nsp"
    game.write_bytes(b"")
    launcher = Launcher.load(layout, host_installed=lambda app: False)
    plan = launcher.plan(game)
    assert plan.system == "switch" and not plan.ok
    assert any("Install Ryujinx" in p for p in plan.problems)
    assert any("Switch keys are missing" in p for p in plan.problems)

    (layout.bios / "switch").mkdir(parents=True)
    (layout.bios / "switch" / "prod.keys").write_text("k")
    plan = Launcher.load(layout, host_installed=lambda app: True).plan(game)
    assert plan.ok, plan.problems
    assert plan.command[-4:] == [f"--filesystem={layout.root}:ro", host.RYUJINX, "--fullscreen", str(game)]


def test_install_and_keys_go_through_host_commands(tmp_path, monkeypatch):
    calls = []
    run = lambda cmd, **kw: calls.append(cmd) or subprocess.CompletedProcess(cmd, 0, "", "")
    assert host.install_app(host.RYUJINX, run)["ok"]
    assert calls[-1][-2:] == ["flathub", host.RYUJINX]
    layout = Layout(tmp_path / "home")
    assert not host.install_switch_keys(layout, run)          # no keys: nothing copied
    (layout.bios / "switch").mkdir(parents=True)
    (layout.bios / "switch" / "prod.keys").write_text("k")
    (layout.bios / "switch" / "title.keys").write_text("t")
    calls.clear()
    assert host.install_switch_keys(layout, run)
    assert [c[0] for c in calls] == ["mkdir", "cp", "cp"]
    assert calls[1][-1].endswith("io.github.ryubing.Ryujinx/config/Ryujinx/system/prod.keys")


def test_host_prefix_inside_flatpak(monkeypatch):
    monkeypatch.setattr(host, "inside_flatpak", lambda: True)
    assert host.host(["flatpak", "info", "x"])[:2] == ["flatpak-spawn", "--host"]


def test_install_failure_reported():
    run = lambda cmd, **kw: subprocess.CompletedProcess(cmd, 1, "", "no network")
    r = host.install_app(host.RYUJINX, run)
    assert not r["ok"] and "no network" in r["error"]
