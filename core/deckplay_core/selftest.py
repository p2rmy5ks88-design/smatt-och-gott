"""`deckplay-core selftest`: checks that everything DeckPlay ships actually works on this
machine, without needing any game. Run in CI inside the installed Flatpak, and by users
("is my install OK?").

The NES check boots a tiny program written here (an iNES file whose code is an endless
loop), so no copyrighted game is involved.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path

from .paths import Layout

TIMEOUT = 90


@dataclass
class Check:
    name: str
    ok: bool
    detail: str = ""


def make_test_nes_rom() -> bytes:
    """Smallest valid NES program: mapper 0, 16 KB code, 8 KB graphics.
    Code at $C000: SEI; CLD; JMP $C002 (loop forever). All vectors point at $C000."""
    header = b"NES\x1a" + bytes([1, 1, 0, 0]) + bytes(8)
    prg = bytearray(16 * 1024)
    prg[0:5] = bytes([0x78, 0xD8, 0x4C, 0x02, 0xC0])
    for vec in (0x3FFA, 0x3FFC, 0x3FFE):  # NMI, RESET, IRQ -> $C000
        prg[vec:vec + 2] = bytes([0x00, 0xC0])
    chr_rom = bytes(8 * 1024)
    return header + bytes(prg) + chr_rom


def _run(cmd: list[str], env: dict | None = None, run=subprocess.run):
    try:
        proc = run(cmd, capture_output=True, text=True, timeout=TIMEOUT,
                   env={**os.environ, **(env or {})}, check=False)
        return proc.returncode, (proc.stdout or "") + (proc.stderr or "")
    except subprocess.TimeoutExpired:
        return -1, f"timed out after {TIMEOUT}s"
    except OSError as e:
        return -2, str(e)


def run_selftest(layout: Layout, which=shutil.which, run=subprocess.run,
                 libretro_dir: str | None = None, autoconfig_dir: str | None = None) -> list[Check]:
    libretro_dir = libretro_dir or os.environ.get("DECKPLAY_LIBRETRO_DIR", "/app/lib/libretro")
    autoconfig_dir = autoconfig_dir or os.environ.get("DECKPLAY_AUTOCONFIG_DIR",
                                                      "/app/share/libretro/autoconfig")
    checks: list[Check] = []

    # Folders
    try:
        layout.create()
        probe = layout.root / ".write-test"
        probe.write_text("ok")
        probe.unlink()
        checks.append(Check("DeckPlay folder", True, str(layout.root)))
    except OSError as e:
        checks.append(Check("DeckPlay folder", False, f"can't write to {layout.root}: {e}"))
        return checks

    # Emulators and data that ship in the package
    for exe in ("retroarch", "rpcs3", "pcsx2-qt", "dolphin-emu-nogui", "xenia_canary", "rclone"):
        path = which(exe)
        checks.append(Check(f"{exe} installed", path is not None, path or "not found"))
    core = Path(libretro_dir) / "fceumm_libretro.so"
    checks.append(Check("NES core (fceumm)", core.is_file(), str(core)))
    ppsspp = Path(os.environ.get("DECKPLAY_PPSSPP_ASSETS", "/app/share/libretro/ppsspp"))
    checks.append(Check("PSP support files", (ppsspp / "ppge_atlas.zim").is_file()
                        or any(ppsspp.glob("*.zim")), str(ppsspp)))
    profiles = Path(autoconfig_dir) / "udev"
    count = len(list(profiles.glob("*.cfg"))) if profiles.is_dir() else 0
    checks.append(Check("Controller profiles", count > 0, f"{count} profiles in {profiles}"))

    # Boot the NES test program in RetroArch with video/audio off
    if which("retroarch") and core.is_file():
        work = layout.root / ".selftest"
        work.mkdir(parents=True, exist_ok=True)
        rom = work / "selftest.nes"
        rom.write_bytes(make_test_nes_rom())
        cfg = work / "retroarch-selftest.cfg"
        cfg.write_text('video_driver = "null"\naudio_driver = "null"\ninput_driver = "null"\n'
                       'input_joypad_driver = "null"\nmenu_driver = "rgui"\n'
                       f'savefile_directory = "{work}"\nsavestate_directory = "{work}"\n'
                       f'system_directory = "{work}"\nconfig_save_on_exit = "false"\n')
        code, out = _run(["retroarch", "-c", str(cfg), "-L", str(core), str(rom),
                          "--max-frames=120"], run=run)
        checks.append(Check("RetroArch boots an NES program", code == 0,
                            "ran 120 frames" if code == 0 else f"exit {code}: {out[-300:]}"))
        shutil.rmtree(work, ignore_errors=True)

    # Every RetroArch core DeckPlay ships: file present, all its libraries present
    for so in packaged_cores():
        path = Path(libretro_dir) / so
        if not path.is_file():
            checks.append(Check(f"Core {so}", False, f"{path} missing"))
            continue
        checks.append(library_check(f"Core {so}", path, None, run))

    # Standalone emulators (unpacked official builds, or built from source into /app)
    for exe, folder, binary, probe in STANDALONE:
        if not which(exe):
            continue
        if folder is None:
            bin_path, libdir = Path(which(exe)), None
        else:
            appdir = Path(os.environ.get(f"DECKPLAY_{exe.upper().replace('-', '_')}_DIR", folder))
            bin_path, libdir = appdir / "usr" / "bin" / binary, appdir / "usr" / "lib"
        checks.append(library_check(f"{exe} libraries", bin_path, libdir, run))
        if has_display() and probe:  # on the Deck: really start it
            code, out = _run([exe, probe], run=run)
            # PCSX2 prints its help and exits with code 1: printing it proves it started.
            started = code == 0 or (exe == "pcsx2-qt" and "-fullscreen" in out)
            first = next((line for line in out.splitlines() if line.strip()), "")
            checks.append(Check(f"{exe} starts", started,
                                first[:120] if started else f"exit {code}: {out[-300:]}"))
    return checks


# (command, install folder, binary inside it, harmless argument that exits at once)
STANDALONE = [
    ("rpcs3", "/app/rpcs3", "rpcs3", "--version"),
    ("pcsx2-qt", "/app/pcsx2", "pcsx2-qt", "-help"),
    ("dolphin-emu-nogui", None, "dolphin-emu-nogui", "--version"),
    ("xenia_canary", "/app/xenia", "xenia_canary", None),   # libraries only: it has no quick-exit flag
]
LOADER = "/lib64/ld-linux-x86-64.so.2"


def packaged_cores() -> list[str]:
    import json
    from importlib import resources
    data = json.loads(resources.files("deckplay_core").joinpath("data/emulators.json").read_text())
    cores = []
    for cfg in data["systems"].values():
        if cfg.get("packaged") and cfg["emulator"] == "retroarch":
            so = next(a for a in cfg["args"] if a.endswith("_libretro.so")).split("/")[-1]
            if so not in cores:
                cores.append(so)
    return cores


def has_display() -> bool:
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def library_check(name: str, binary: Path, libdir: Path | None, run=subprocess.run) -> Check:
    """Ask the system loader which libraries `binary` needs and whether all are found."""
    if not binary.is_file():
        return Check(name, False, f"{binary} missing")
    env = {}
    if libdir is not None:
        env["LD_LIBRARY_PATH"] = f"{libdir}:{os.environ.get('LD_LIBRARY_PATH', '')}"
    code, out = _run([LOADER, "--list", str(binary)], env=env, run=run)
    missing = [line.split()[0] for line in out.splitlines() if "not found" in line]
    ok = code == 0 and not missing
    detail = "all libraries found" if ok else \
        (f"missing: {', '.join(missing)}" if missing else f"exit {code}: {out[-300:]}")
    return Check(name, ok, detail)


def as_dict(checks: list[Check]) -> dict:
    return {"ok": all(c.ok for c in checks), "checks": [asdict(c) for c in checks]}
