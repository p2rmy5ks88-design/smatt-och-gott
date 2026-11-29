"""Test helpers. All test files are synthetic: no real BIOS or firmware in the repo."""

import hashlib
import json
import struct

import pytest


def make_pup(path, platform: str, version: str, padding: int = 0) -> None:
    """Write a minimal fake PUP with the same header layout as real PS3 / Vita files."""
    endian, table, kind = (">", 0x30, 0) if platform == "ps3" else ("<", 0x80, 1)
    body = version.encode() + b"\n"
    data_off = table + 0x20 * 2
    header = bytearray(data_off)
    header[:8] = b"SCEUF\x00\x00" + bytes([kind])
    struct.pack_into(endian + "Q", header, 0x18, 2)  # two entries
    struct.pack_into(endian + "QQQ", header, table, 0x200, data_off + len(body), 4)  # other entry
    struct.pack_into(endian + "QQQ", header, table + 0x20, 0x100, data_off, len(body))
    path.write_bytes(bytes(header) + body + b"DATA" + b"\0" * padding)


@pytest.fixture
def fake_bios_db(tmp_path):
    files = {"psx_us.bin": b"fake-psx-us", "psx_eu.bin": b"fake-psx-eu", "gba.bin": b"fake-gba"}
    entries = [
        {"system": "psx", "file": "scph5501.bin", "region": "US", "required": True,
         "md5": hashlib.md5(files["psx_us.bin"]).hexdigest()},
        {"system": "psx", "file": "scph5502.bin", "region": "EU", "required": False,
         "md5": hashlib.md5(files["psx_eu.bin"]).hexdigest()},
        {"system": "gba", "file": "gba_bios.bin", "region": "", "required": False,
         "md5": hashlib.md5(files["gba.bin"]).hexdigest()},
        {"system": "segacd", "file": "bios_CD_U.bin", "region": "US", "required": True,
         "md5": "0" * 32},
    ]
    db_path = tmp_path / "bios.json"
    db_path.write_text(json.dumps({"bios": entries}))
    return db_path, files
