import io
import json

import pytest

from deckplay_core import artwork, steam
from deckplay_core.library import library_dict
from deckplay_core.paths import Layout

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 100


class Resp(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self, *a): self.close()


def fake_api(seen):
    def opener(req, timeout):
        url = req.full_url
        seen.append((url, req.get_header("Authorization")))
        if "/search/autocomplete/" in url:
            hit = "Nothing" not in url
            return Resp(json.dumps({"data": [{"id": 42}] if hit else []}).encode())
        if "/grids/game/42" in url:
            return Resp(json.dumps({"data": [{"url": "https://cdn2.steamgriddb.com/grid/abc.png"}]}).encode())
        if url.startswith("https://cdn2.steamgriddb.com/"):
            return Resp(PNG)
        raise AssertionError(url)
    return opener


def _games(tmp_path):
    layout = Layout(tmp_path / "home")
    layout.create()
    (layout.roms / "snes" / "Hero Quest (USA).sfc").write_bytes(b"")
    (layout.roms / "gba" / "Nothing Matches.gba").write_bytes(b"")
    eboot = layout.roms / "ps3" / "BIG GAME" / "PS3_GAME" / "USRDIR" / "EBOOT.BIN"
    eboot.parent.mkdir(parents=True)
    eboot.write_bytes(b"")
    return layout


def test_fetch_missing_covers(tmp_path):
    layout = _games(tmp_path)
    seen = []
    r = artwork.fetch_missing(layout, "KEY", fake_api(seen))
    assert r == {"ok": True, "downloaded": 2, "not_found": ["Nothing Matches"], "failed": []}
    assert (layout.root / "artwork/snes/Hero Quest (USA).png").read_bytes() == PNG
    assert (layout.root / "artwork/ps3/BIG GAME.png").exists()
    assert all(auth == "Bearer KEY" for url, auth in seen if "api/v2" in url)
    games = {g["title"]: g for g in library_dict(layout)["games"]}
    assert games["Hero Quest"]["cover"].endswith("Hero Quest (USA).png")
    seen.clear()
    assert artwork.fetch_missing(layout, "KEY", fake_api(seen))["downloaded"] == 0  # already there


def test_refuses_other_hosts_and_non_images(tmp_path):
    with pytest.raises(artwork.ArtworkError):
        artwork.download("https://evil.example.com/x.png", tmp_path / "x", fake_api([]))
    def html(req, timeout):
        return Resp(b"<html>")
    with pytest.raises(artwork.ArtworkError):
        artwork.download("https://cdn2.steamgriddb.com/x.png", tmp_path / "x", html)


def test_steam_gets_the_covers(tmp_path):
    layout = _games(tmp_path)
    artwork.fetch_missing(layout, "KEY", fake_api([]))
    user = tmp_path / "userdata" / "1"
    no_steam = lambda cmd, **kw: type("P", (), {"returncode": 1})()
    games = library_dict(layout)["games"]
    r = steam.sync(layout, games, {"snes": "SNES", "gba": "GBA", "ps3": "PS3"}, userdata=[user], run=no_steam)
    assert r["accounts"][0]["artwork"] == 2
    assert len(list((user / "config" / "grid").glob("*p.png"))) == 2
