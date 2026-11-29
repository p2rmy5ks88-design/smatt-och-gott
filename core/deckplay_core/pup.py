"""Read the version out of Sony system-software (.PUP) files without unpacking them.

PS3 and PS Vita PUPs share the "SCEUF" header. PS3 is big-endian with its file table at
0x30; Vita is little-endian with its table at 0x80. The entry with id 0x100 is a
plain-text version.txt. PS4 PUPs are an encrypted "SLB2" container: detected, no version.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass
from pathlib import Path

VERSION_ENTRY = 0x100
HEADER_READ = 0x8000


@dataclass(frozen=True)
class PupInfo:
    platform: str          # "ps3", "psvita", "ps4" or "unknown"
    version: str | None


def read_pup(path: str | Path) -> PupInfo:
    with open(path, "rb") as fh:
        head = fh.read(HEADER_READ)
        if head[:4] == b"SLB2":
            return PupInfo("ps4", None)
        if head[:5] != b"SCEUF" or len(head) < 0x30:
            return PupInfo("unknown", None)

        if head[7] == 0:
            platform, endian, table = "ps3", ">", 0x30
        else:
            platform, endian, table = "psvita", "<", 0x80

        (count,) = struct.unpack(endian + "Q", head[0x18:0x20])
        for i in range(min(count, 512)):
            start = table + i * 0x20
            if start + 24 > len(head):
                break
            fid, off, size = struct.unpack(endian + "QQQ", head[start:start + 24])
            if fid == VERSION_ENTRY and 0 < size <= 256:
                fh.seek(off)
                text = fh.read(size).decode("ascii", "replace").strip()
                return PupInfo(platform, text or None)
        return PupInfo(platform, None)
