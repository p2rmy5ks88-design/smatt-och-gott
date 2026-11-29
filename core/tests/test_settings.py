import json

import pytest

from deckplay_core import configs, settings
from deckplay_core.cli import main
from deckplay_core.paths import Layout


def test_defaults_and_validation(tmp_path):
    layout = Layout(tmp_path)
    assert settings.load(layout)["retroarch_network_commands"] is False
    (tmp_path / "settings.json").write_text('{"retroarch_network_commands": "yes", "evil": 1}')
    assert settings.load(layout) == settings.DEFAULTS          # wrong type / unknown key ignored
    with pytest.raises(ValueError):
        settings.parse_value("nope", "on")
    with pytest.raises(ValueError):
        settings.parse_value("retroarch_network_commands", "maybe")


def test_network_commands_off_by_default_and_toggle(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    layout = Layout(tmp_path / "home")
    assert configs.retroarch_settings(layout)["network_cmd_enable"] == "false"
    assert main(["--home", str(layout.root), "--json", "settings", "retroarch_network_commands", "on"]) == 0
    assert json.loads(capsys.readouterr().out)["settings"]["retroarch_network_commands"] is True
    cfg = configs.read_cfg((tmp_path / "cfg" / "retroarch" / "retroarch.cfg").read_text())
    assert cfg["network_cmd_enable"] == "true" and cfg["network_cmd_port"] == "55355"
    assert main(["--home", str(layout.root), "settings", "bogus", "on"]) == 4


def test_retroarch_uses_pulse_audio(tmp_path):
    assert configs.retroarch_settings(Layout(tmp_path))["audio_driver"] == "pulse"


def test_left_stick_drives_dpad_for_all_players(tmp_path):
    s = configs.retroarch_settings(Layout(tmp_path))
    assert all(s[f"input_player{n}_analog_dpad_mode"] == "1" for n in range(1, 5))
