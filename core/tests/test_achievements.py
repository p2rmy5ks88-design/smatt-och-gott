import io
import json
import os
import stat

import pytest

from deckplay_core import achievements, configs
from deckplay_core.cli import main
from deckplay_core.paths import Layout


class Resp(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self, *a): self.close()


def opener_for(payload, seen=None):
    def opener(req, timeout):
        if seen is not None:
            seen.append(req)
        return Resp(json.dumps(payload).encode())
    return opener


def test_login_keeps_token_not_password(tmp_path, monkeypatch):
    seen = []
    acc = achievements.login("deckfan", "secret", opener_for({"Success": True, "User": "DeckFan", "Token": "tok123"}, seen))
    assert acc == {"username": "DeckFan", "token": "tok123"}
    assert seen[0].get_header("User-agent") == achievements.USER_AGENT
    layout = Layout(tmp_path)
    achievements.save(layout, acc)
    stored = (tmp_path / achievements.FILE).read_text()
    assert "secret" not in stored and "tok123" in stored
    assert stat.S_IMODE(os.stat(tmp_path / achievements.FILE).st_mode) == 0o600


def test_wrong_password():
    with pytest.raises(achievements.LoginError, match="Invalid"):
        achievements.login("x", "y", opener_for({"Success": False, "Error": "Invalid User/Password combination."}))


def test_emulators_get_the_account(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    layout = Layout(tmp_path / "home")
    assert configs.retroarch_settings(layout)["cheevos_enable"] == "false"
    achievements.save(layout, {"username": "DeckFan", "token": "tok123"}, hardcore=True)
    ra = configs.retroarch_settings(layout)
    assert ra["cheevos_enable"] == "true" and ra["cheevos_token"] == "tok123"
    assert ra["cheevos_password"] == "" and ra["cheevos_hardcore_mode_enable"] == "true"
    assert ra["netplay_nickname"] == "DeckFan"
    ini = tmp_path / "PCSX2.ini"
    configs.write_pcsx2(layout, ini)
    assert "Token = tok123" in ini.read_text() and "ChallengeMode = true" in ini.read_text()
    achievements.logout(layout)
    assert configs.retroarch_settings(layout)["cheevos_token"] == ""


def test_cli_login_flow(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setenv("DECKPLAY_RA_PASSWORD", "secret")
    monkeypatch.setattr(achievements, "login", lambda u, p: {"username": u, "token": "t"})
    home = str(tmp_path / "h")
    assert main(["--home", home, "--json", "achievements", "login", "DeckFan"]) == 0
    capsys.readouterr()
    main(["--home", home, "--json", "achievements", "status"])
    assert json.loads(capsys.readouterr().out)["username"] == "DeckFan"
