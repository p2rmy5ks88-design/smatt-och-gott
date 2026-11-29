"""RetroAchievements: sign in once, every emulator that supports it gets the account.

The password is sent to retroachievements.org once and never stored: only the token
it returns is kept (in ~/DeckPlay/.achievements.json, readable by the user only), then
written into RetroArch's and PCSX2's own settings.
"""

from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request

from .paths import Layout

API = "https://retroachievements.org/dorequest.php"
USER_AGENT = "DeckPlay/0.1.0"
FILE = ".achievements.json"


class LoginError(Exception):
    pass


def login(username: str, password: str, opener=urllib.request.urlopen) -> dict:
    body = urllib.parse.urlencode({"r": "login2", "u": username, "p": password}).encode()
    req = urllib.request.Request(API, data=body, headers={"User-Agent": USER_AGENT})
    try:
        with opener(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8", "replace"))
    except (OSError, ValueError) as e:
        raise LoginError(f"Couldn't reach RetroAchievements: {e}") from e
    if not data.get("Success") or not data.get("Token"):
        raise LoginError(data.get("Error") or "Wrong username or password")
    return {"username": data.get("User", username), "token": data["Token"]}


def load(layout: Layout) -> dict | None:
    try:
        data = json.loads((layout.root / FILE).read_text())
        return data if data.get("username") and data.get("token") else None
    except (OSError, ValueError, AttributeError):
        return None


def save(layout: Layout, account: dict, hardcore: bool = False) -> None:
    layout.root.mkdir(parents=True, exist_ok=True)
    path = layout.root / FILE
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump({**account, "hardcore": hardcore}, f)


def logout(layout: Layout) -> None:
    (layout.root / FILE).unlink(missing_ok=True)


def retroarch_settings(layout: Layout) -> dict[str, str]:
    acc = load(layout)
    if not acc:
        return {"cheevos_enable": "false", "cheevos_username": "", "cheevos_token": "",
                "cheevos_password": ""}
    return {"cheevos_enable": "true", "cheevos_username": acc["username"],
            "cheevos_token": acc["token"], "cheevos_password": "",
            "cheevos_hardcore_mode_enable": "true" if acc.get("hardcore") else "false"}


def pcsx2_settings(layout: Layout) -> list[tuple[str, str, str]]:
    acc = load(layout)
    if not acc:
        return [("Achievements", "Enabled", "false")]
    return [("Achievements", "Enabled", "true"), ("Achievements", "Username", acc["username"]),
            ("Achievements", "Token", acc["token"]),
            ("Achievements", "ChallengeMode", "true" if acc.get("hardcore") else "false")]
