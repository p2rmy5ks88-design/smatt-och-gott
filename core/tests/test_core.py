import json

from conftest import make_pup

from deckplay_core.bios import BiosDB
from deckplay_core.cli import main
from deckplay_core.firmware import FirmwareDB
from deckplay_core.hashing import hash_file
from deckplay_core.paths import SYSTEMS, Layout, find_removable_storage
from deckplay_core.pup import read_pup


# --- folder layout ---------------------------------------------------------

def test_layout_create_is_idempotent(tmp_path):
    layout = Layout(tmp_path / "DeckPlay")
    first = layout.create()
    assert (layout.roms / "ps3").is_dir() and layout.bios.is_dir()
    assert len(first) == 7 + len(SYSTEMS)
    assert layout.create() == []


def test_layout_respects_env(monkeypatch, tmp_path):
    monkeypatch.setenv("DECKPLAY_HOME", str(tmp_path / "x"))
    assert Layout.default().root == tmp_path / "x"


def test_removable_storage(tmp_path):
    (tmp_path / "deck" / "SDCARD").mkdir(parents=True)
    assert find_removable_storage(tmp_path) == [tmp_path / "deck" / "SDCARD"]
    assert find_removable_storage(tmp_path / "missing") == []


# --- PUP reading -----------------------------------------------------------

def test_read_ps3_and_vita_pup(tmp_path):
    make_pup(tmp_path / "PS3UPDAT.PUP", "ps3", "4.92")
    make_pup(tmp_path / "PSVUPDAT.PUP", "psvita", "3.74")
    assert read_pup(tmp_path / "PS3UPDAT.PUP").version == "4.92"
    info = read_pup(tmp_path / "PSVUPDAT.PUP")
    assert (info.platform, info.version) == ("psvita", "3.74")


def test_read_ps4_and_junk(tmp_path):
    (tmp_path / "ps4.pup").write_bytes(b"SLB2" + b"\0" * 60)
    (tmp_path / "junk.bin").write_bytes(b"hello")
    assert read_pup(tmp_path / "ps4.pup").platform == "ps4"
    assert read_pup(tmp_path / "junk.bin").platform == "unknown"


# --- firmware --------------------------------------------------------------

def _fw_db(tmp_path, pup):
    h = hash_file(pup)
    entry = {"system": "ps3", "emulator": "rpcs3", "file": "PS3UPDAT.PUP", "version": "4.92",
             "size": pup.stat().st_size, "md5": h["md5"], "sha256": h["sha256"]}
    return FirmwareDB([entry])


def test_firmware_verified_and_installed(tmp_path):
    pup = tmp_path / "download (1).PUP"
    make_pup(pup, "ps3", "4.92")
    db = _fw_db(tmp_path, pup)
    result = db.check(pup)
    assert result.ok and result.version == "4.92"
    dest = db.install(result, Layout(tmp_path / "home"))
    assert dest.name == "PS3UPDAT.PUP" and dest.read_bytes() == pup.read_bytes()


def test_firmware_tampered_is_rejected(tmp_path):
    good = tmp_path / "good.PUP"
    make_pup(good, "ps3", "4.92")
    db = _fw_db(tmp_path, good)
    bad = tmp_path / "bad.PUP"
    bad.write_bytes(good.read_bytes()[:-1] + b"X")  # same size, different content
    result = db.check(bad)
    assert result.status == "unknown_version" and result.version == "4.92"
    try:
        db.install(result, Layout(tmp_path / "home"))
        raise AssertionError("should refuse")
    except ValueError:
        pass


def test_firmware_without_emulator_is_unsupported(tmp_path):
    pup = tmp_path / "PS4UPDATE.PUP"
    pup.write_bytes(b"SLB2" + b"\0" * 60)
    h = hash_file(pup)
    db = FirmwareDB([{"system": "ps4", "emulator": None, "file": "PS4UPDATE.PUP",
                      "version": "?", "size": 64, "md5": h["md5"], "sha256": h["sha256"]}])
    assert db.check(pup).status == "unsupported"


def test_installed_copy_is_writable(tmp_path):
    pup = tmp_path / "x.PUP"
    make_pup(pup, "ps3", "4.92")
    pup.chmod(0o444)
    db = _fw_db(tmp_path, pup)
    layout = Layout(tmp_path / "home")
    dest = db.install(db.check(pup), layout)
    db.install(db.check(pup), layout)  # reinstall over the first copy must work
    assert dest.stat().st_mode & 0o200


def test_bundled_firmware_db_loads():
    db = FirmwareDB.load()
    assert {e["system"] for e in db.entries} >= {"ps3", "psvita"}


# --- BIOS ------------------------------------------------------------------

def test_bios_scan_finds_renamed_files_and_reports_missing(tmp_path, fake_bios_db):
    db_path, files = fake_bios_db
    src = tmp_path / "usb" / "random"
    src.mkdir(parents=True)
    (src / "my ps1 bios (eu).bin").write_bytes(files["psx_eu.bin"])
    (src / "copy.bin").write_bytes(files["psx_eu.bin"])   # duplicate, counted once
    (src / "notes.txt").write_text("hi")
    db = BiosDB.load(db_path)
    report = db.scan(tmp_path / "usb")
    assert report.scanned == 3
    assert [e["file"] for _, e in report.found["psx"]] == ["scph5502.bin"]
    # EU BIOS covers PS1 even though the "required" entry is the US one
    assert [e["system"] for e in report.missing_required] == ["segacd"]


def test_bios_install_never_overwrites(tmp_path, fake_bios_db):
    db_path, files = fake_bios_db
    src = tmp_path / "in"
    src.mkdir()
    (src / "a.bin").write_bytes(files["gba.bin"])
    layout = Layout(tmp_path / "home")
    db = BiosDB.load(db_path)
    report = db.scan(src, layout)
    assert BiosDB.install(report, layout) == [layout.bios / "gba_bios.bin"]
    assert BiosDB.install(db.scan(src, layout), layout) == []


def test_bundled_bios_db_loads():
    assert len(BiosDB.load().entries) > 0


# --- CLI -------------------------------------------------------------------

def test_cli_init_and_firmware_json(tmp_path, capsys):
    home = tmp_path / "home"
    assert main(["--home", str(home), "--json", "init"]) == 0
    assert json.loads(capsys.readouterr().out)["root"] == str(home)
    junk = tmp_path / "junk.bin"
    junk.write_bytes(b"nope")
    assert main(["--home", str(home), "--json", "firmware", str(junk)]) == 1
    assert json.loads(capsys.readouterr().out)["status"] == "not_firmware"


def test_cli_missing_file(tmp_path):
    assert main(["--home", str(tmp_path), "firmware", str(tmp_path / "nope.PUP")]) == 2


def test_removable_storage_skips_unreadable(tmp_path, monkeypatch):
    (tmp_path / "deck" / "SD").mkdir(parents=True)
    (tmp_path / "other").mkdir()
    real_iterdir = type(tmp_path).iterdir

    def iterdir(self):
        if self.name == "other":
            raise PermissionError("nope")
        return real_iterdir(self)
    monkeypatch.setattr(type(tmp_path), "iterdir", iterdir)
    assert find_removable_storage(tmp_path) == [tmp_path / "deck" / "SD"]


def test_unexpected_errors_come_back_as_json(tmp_path, capsys, monkeypatch):
    import deckplay_core.cli as cli
    monkeypatch.setattr(cli, "find_removable_storage", lambda: 1 / 0)
    assert main(["--home", str(tmp_path), "--json", "status"]) == 1
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is False and out["error"].startswith("ZeroDivisionError")
    assert "core-errors.log" in out["error"]
    assert "Traceback" in (tmp_path / "logs" / "core-errors.log").read_text()
