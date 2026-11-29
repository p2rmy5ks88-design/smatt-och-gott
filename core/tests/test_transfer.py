import threading
import urllib.error
import urllib.request

import pytest

from deckplay_core import transfer
from deckplay_core.paths import Layout


@pytest.fixture
def server(tmp_path):
    layout = Layout(tmp_path / "home")
    srv, info = transfer.start(layout, port=0, host="127.0.0.1")
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    base = f"http://127.0.0.1:{info['port']}/{info['token']}/"
    yield layout, base, info
    transfer.stop(srv, layout)


def put(url, data=b"data"):
    req = urllib.request.Request(url, data=data, method="PUT")
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


def test_page_needs_the_code(server):
    layout, base, info = server
    with urllib.request.urlopen(base, timeout=5) as r:
        page = r.read().decode()
    assert "Send to DeckPlay" in page and 'value="snes"' in page and 'value="bios-ps2"' in page
    wrong = base.replace(info["token"], "wrongcode")
    with pytest.raises(urllib.error.HTTPError):
        urllib.request.urlopen(wrong, timeout=5)
    assert (layout.root / ".transfer.json").exists()


def test_upload_lands_in_the_right_folder_and_never_overwrites(server):
    layout, base, _ = server
    assert put(base + "upload/snes/My%20Game.sfc", b"rom") == 201
    assert (layout.roms / "snes" / "My Game.sfc").read_bytes() == b"rom"
    assert put(base + "upload/snes/My%20Game.sfc", b"other") == 409
    assert (layout.roms / "snes" / "My Game.sfc").read_bytes() == b"rom"
    assert put(base + "upload/bios-ps2/SCPH.bin") == 201
    assert (layout.bios / "ps2" / "SCPH.bin").exists()


def test_path_tricks_are_refused(server):
    layout, base, _ = server
    assert put(base + "upload/snes/..%2F..%2Fescape.txt") in (201, 400)
    assert not (layout.root / "escape.txt").exists() and not (layout.roms / "escape.txt").exists()
    assert put(base + "upload/..%2Fsaves/x.srm") == 400
    assert put(base + "upload/snes/.hidden") == 400
    assert put(base + "upload/psvita/game.vpk") == 400        # not a packaged console


def test_safe_name():
    assert transfer.safe_name("..%2F..%2Fetc%2Fpasswd") == "passwd"
    assert transfer.safe_name("a%5Cb.bin") == "b.bin"
    assert transfer.safe_name("..") is None


def test_qr_code_encodes_the_address(server):
    _, base, info = server
    rows = info["qr"]
    assert rows and len(rows) == len(rows[0]) and set("".join(rows)) <= {"0", "1"}
    import segno
    assert rows == ["".join("1" if c else "0" for c in r) for r in segno.make(info["url"], error="m").matrix]
