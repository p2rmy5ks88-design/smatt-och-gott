import asyncio
import json
import os
import socket
import stat
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import main  # noqa: E402


def fake_flatpak(tmp_path, answers: dict):
    """A `flatpak` on PATH that answers like `flatpak run --command=deckplay-core APP --json CMD`."""
    script = tmp_path / "flatpak"
    script.write_text("#!/usr/bin/env python3\nimport json,sys\nanswers=json.loads(%r)\n"
                      "cmd=sys.argv[5] if len(sys.argv)>5 else ''\n"
                      "print(json.dumps(answers.get(cmd, {'ok': False, 'error': 'unknown'})))\n"
                      % json.dumps(answers))
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    os.environ["PATH"] = f"{tmp_path}:{os.environ['PATH']}"


def run(coro):
    return asyncio.run(coro)


def test_status_and_hotkeys(tmp_path):
    fake_flatpak(tmp_path, {"status": {"root": "/home/deck/DeckPlay"},
                            "library": {"games": [1, 2, 3]},
                            "hotkeys": {"hotkeys": ["Select + R1: Save state"]}})
    p = main.Plugin()
    assert run(p.status()) == {"installed": True, "games": 3}
    assert run(p.hotkeys()) == ["Select + R1: Save state"]


def test_not_installed(tmp_path):
    fake_flatpak(tmp_path, {})
    assert run(main.Plugin().status())["installed"] is False


def test_retroarch_command_sends_udp_and_rejects_unknown():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(("127.0.0.1", 0))
        s.settimeout(2)
        port = s.getsockname()[1]
        main.RETROARCH_PORT = port
        main.send_udp.__defaults__ = ("127.0.0.1", port)
        assert run(main.Plugin().retroarch_command("SAVE_STATE")) == {"ok": True}
        assert s.recv(64) == b"SAVE_STATE"
    assert not run(main.Plugin().retroarch_command("WRITE_CORE_MEMORY 0 00"))["ok"]


def test_network_setting_roundtrip(tmp_path):
    fake_flatpak(tmp_path, {"settings": {"ok": True, "settings": {"retroarch_network_commands": True}}})
    p = main.Plugin()
    assert run(p.get_network_commands()) is True
    assert run(p.set_network_commands(False))["ok"] is True
