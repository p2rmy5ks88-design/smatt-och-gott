"""Uses the real rclone binary with a plain folder standing in for the cloud account."""
import os
import shutil
import time

import pytest

from deckplay_core import cloud
from deckplay_core.paths import Layout

pytestmark = pytest.mark.skipif(shutil.which("rclone") is None, reason="rclone not installed")


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setenv("RCLONE_CONFIG", str(tmp_path / "cfg" / "rclone" / "rclone.conf"))
    layout = Layout(tmp_path / "deck")
    cloud_dir = tmp_path / "cloud"
    cloud_dir.mkdir()
    return layout, cloud_dir


def test_connect_sync_both_ways(env, tmp_path):
    layout, cloud_dir = env
    assert not cloud.status(layout)["connected"]
    assert cloud.connect(layout, "folder", str(cloud_dir))["ok"]
    assert cloud.status(layout)["connected"]

    save = layout.saves / "retroarch" / "game.srm"
    save.parent.mkdir(parents=True)
    save.write_bytes(b"deck progress")
    ps3 = tmp_path / "ps3save"
    (ps3 / "BLUS1").mkdir(parents=True)
    (ps3 / "BLUS1" / "SAVE.DAT").write_bytes(b"ps3")
    r = cloud.sync(layout, extras={"ps3-savedata": ps3})
    assert r["ok"], r
    assert (cloud_dir / "DeckPlay/saves/retroarch/game.srm").read_bytes() == b"deck progress"
    assert (cloud_dir / "DeckPlay/extra/ps3-savedata/BLUS1/SAVE.DAT").exists()

    # Another device made progress: the newer cloud copy comes down
    newer = cloud_dir / "DeckPlay/saves/retroarch/game.srm"
    newer.write_bytes(b"other device progress")
    future = time.time() + 60
    os.utime(newer, (future, future))
    r = cloud.sync(layout, extras={"ps3-savedata": ps3})
    assert r["ok"] and save.read_bytes() == b"other device progress"
    assert r["backup"] and os.path.exists(r["backup"])         # undo is always possible
    assert cloud.status(layout)["last_sync"]
    assert cloud.disconnect(layout)["ok"] and not cloud.status(layout)["connected"]


def test_sync_needs_connection(env):
    layout, _ = env
    assert not cloud.sync(layout)["ok"]
    assert not cloud.connect(layout, "icloud")["ok"]
    assert not cloud.connect(layout, "folder", "/does/not/exist")["ok"]
