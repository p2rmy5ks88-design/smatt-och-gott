import io

import pytest
from conftest import make_pup

from deckplay_core.download import (DownloadError, download_firmware, fetch,
                                    parse_ps3_update_list)
from deckplay_core.firmware import FirmwareDB
from deckplay_core.paths import Layout

SUFFIX = ".playstation.net"


class FakeResp(io.BytesIO):
    def __init__(self, data, url):
        super().__init__(data)
        self._url = url
        self.headers = {"Content-Length": str(len(data))}

    def geturl(self):
        return self._url

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def fake_opener(files, redirect=None):
    def opener(url, timeout):
        if url not in files:
            raise OSError(f"404 {url}")
        return FakeResp(files[url], redirect or url)
    return opener


SOURCES = {
    "allowed_host_suffix": SUFFIX,
    "ps3": {"update_list": "http://fus01.ps3.update.playstation.net/list.txt",
            "file": "PS3UPDAT.PUP", "platform": "ps3", "min_version": "4.92"},
}
LIST = (b"Dest=84;CompatibleSystemSoftwareVersion=4.9200-;\n"
        b"Dest=84;ImageVersion=0001;SystemSoftwareVersion=4.9300;"
        b"CDN=http://dus01.ps3.update.playstation.net/image/PS3UPDAT.PUP;CDN_Timeout=30;\n")
PUP_URL = "http://dus01.ps3.update.playstation.net/image/PS3UPDAT.PUP"


def _pup_bytes(tmp_path, platform, version):
    f = tmp_path / f"src-{platform}-{version}.pup"
    make_pup(f, platform, version)
    return f.read_bytes()


def test_parse_update_list():
    assert parse_ps3_update_list(LIST.decode()) == PUP_URL
    with pytest.raises(DownloadError):
        parse_ps3_update_list("nothing here")


def test_downloads_newer_ps3_firmware_from_sony(tmp_path):
    files = {SOURCES["ps3"]["update_list"]: LIST, PUP_URL: _pup_bytes(tmp_path, "ps3", "4.93")}
    layout = Layout(tmp_path / "home")
    result = download_firmware("ps3", layout, opener=fake_opener(files),
                               db=FirmwareDB([]), sources=SOURCES)
    assert (result.version, result.method) == ("4.93", "header")
    assert result.path == layout.firmware / "ps3" / "PS3UPDAT.PUP"
    assert not (layout.root / ".downloads" / "PS3UPDAT.PUP").exists()


def test_rejects_wrong_console_or_older_version(tmp_path):
    layout = Layout(tmp_path / "home")
    for platform, version in (("psvita", "3.74"), ("ps3", "4.80")):
        files = {SOURCES["ps3"]["update_list"]: LIST,
                 PUP_URL: _pup_bytes(tmp_path, platform, version)}
        with pytest.raises(DownloadError):
            download_firmware("ps3", layout, opener=fake_opener(files),
                              db=FirmwareDB([]), sources=SOURCES)
    assert not (layout.firmware / "ps3").exists()


def test_refuses_non_sony_hosts_and_redirects(tmp_path):
    with pytest.raises(DownloadError):
        fetch("http://evil.example.com/PS3UPDAT.PUP", tmp_path / "x", SUFFIX)
    with pytest.raises(DownloadError):
        fetch("http://playstation.net.evil.com/x", tmp_path / "x", SUFFIX)
    opener = fake_opener({PUP_URL: b"data"}, redirect="http://mirror.example.com/x")
    with pytest.raises(DownloadError):
        fetch(PUP_URL, tmp_path / "x", SUFFIX, opener)
    assert not (tmp_path / "x").exists()


def test_unknown_target(tmp_path):
    with pytest.raises(DownloadError):
        download_firmware("ps4", Layout(tmp_path), sources=SOURCES)


def test_bundled_sources_are_sony_only():
    from deckplay_core.download import load_sources
    src = load_sources()
    for key, value in src.items():
        if isinstance(value, dict):
            for url in (value.get("url"), value.get("update_list")):
                if url:
                    assert ".playstation.net/" in url, url


def test_cli_requires_consent(tmp_path):
    from deckplay_core.cli import main
    assert main(["--home", str(tmp_path), "--json", "firmware-download", "ps3"]) == 4
