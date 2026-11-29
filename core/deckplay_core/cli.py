"""Command line for the core service. The launcher UI calls this with --json.

  deckplay-core init                 create the folder layout
  deckplay-core storage              list SD cards / USB drives
  deckplay-core scan PATH [--install]   find BIOS dumps in PATH
  deckplay-core firmware FILE [--install]  check a PS3 / Vita firmware file
  deckplay-core launch ROM [--system S] [--safe] [--dry-run]  start a game
  deckplay-core configure | hotkeys | backup [--list] | restore NAME
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .bios import BiosDB
from .firmware import FirmwareDB
from . import configs
from .backup import backup_if_new_version, create_backup, list_backups, restore_backup
from .controllers import is_docked, list_joysticks, player_order
from .launch import Launcher
from .paths import Layout, find_removable_storage


def _out(args, data: dict, text: str) -> None:
    print(json.dumps(data, indent=2) if args.json else text)


def cmd_init(args, layout: Layout) -> int:
    created = layout.create()
    _out(args, {"root": str(layout.root), "created": [str(p) for p in created]},
         f"DeckPlay folders ready in {layout.root} ({len(created)} new)")
    return 0


def cmd_storage(args, layout: Layout) -> int:
    drives = find_removable_storage()
    _out(args, {"storage": [str(d) for d in drives]},
         "\n".join(str(d) for d in drives) or "No SD card or USB drive found")
    return 0


def cmd_scan(args, layout: Layout) -> int:
    db = BiosDB.load()
    report = db.scan(args.path, layout)
    data = report.as_dict()
    if args.install:
        data["installed"] = [str(p) for p in db.install(report, layout)]
    lines = [f"Checked {report.scanned} files"]
    for system, matches in sorted(report.found.items()):
        lines += [f"  found {system}: {e['file']}  <- {p}" for p, e in matches]
    for e in report.missing_required:
        lines.append(f"  missing (needed for {e['system']}): {e['file']} or another region")
    if args.install:
        lines.append(f"Installed {len(data['installed'])} new file(s) into {layout.bios}")
    _out(args, data, "\n".join(lines))
    return 0


def cmd_firmware(args, layout: Layout) -> int:
    db = FirmwareDB.load()
    result = db.check(args.file)
    data = result.as_dict()
    messages = {
        "verified": f"Verified {result.system} firmware {result.version}",
        "unknown_version": f"Looks like {result.system} firmware {result.version or ''}, "
                           "but it doesn't match a known release. Download it again from Sony.",
        "not_firmware": "This isn't a PS3 or PS Vita firmware file.",
        "unsupported": f"Genuine {result.system} firmware, but DeckPlay doesn't support "
                       f"{result.system} yet, so it wasn't installed.",
    }
    text = messages[result.status].replace("  ", " ")
    if args.install and result.ok:
        dest = db.install(result, layout)
        data["installed"] = str(dest)
        text += f"\nInstalled to {dest}"
        if result.system == "ps3":
            data["emulator_install"] = FirmwareDB.install_into_emulator(dest)
            text += f"\nRPCS3 firmware install: {data['emulator_install']}"
    _out(args, data, text)
    return 0 if result.ok else 1


def _apply_configs(layout: Layout) -> dict:
    order = player_order(list_joysticks(), is_docked())
    path = configs.write_retroarch(layout, player_order=order)
    return {"retroarch_cfg": str(path), "player_order": order}


def cmd_configure(args, layout: Layout) -> int:
    layout.create()
    data = _apply_configs(layout)
    _out(args, data, f"Settings written to {data['retroarch_cfg']}\n"
                     f"Controller order (player 1 first): {data['player_order'] or 'none found'}")
    return 0


def cmd_hotkeys(args, layout: Layout) -> int:
    lines = configs.hotkey_help()
    _out(args, {"hotkeys": lines}, "\n".join(lines))
    return 0


def cmd_backup(args, layout: Layout) -> int:
    if args.list:
        items = [p.name for p in list_backups(layout)]
        _out(args, {"backups": items}, "\n".join(items) or "No backups yet")
        return 0
    dest = create_backup(layout, "manual")
    _out(args, {"backup": str(dest) if dest else None},
         f"Backed up to {dest}" if dest else "Nothing to back up yet")
    return 0


def cmd_restore(args, layout: Layout) -> int:
    if Path(args.name).name != args.name or not args.name.startswith("deckplay-"):
        raise ValueError("Use a backup name from `deckplay-core backup --list`.")
    path = layout.backups / args.name
    safety = restore_backup(layout, path)
    _out(args, {"restored": str(path), "safety_backup": str(safety) if safety else None},
         f"Restored {path.name}" + (f" (previous state saved as {safety.name})" if safety else ""))
    return 0


def cmd_launch(args, layout: Layout) -> int:
    launcher = Launcher.load(layout)
    plan = launcher.plan(args.rom, args.system, safe=args.safe)
    if args.dry_run or not plan.ok:
        text = " ".join(plan.command) if plan.ok else "Can't start this game:\n  " + \
            "\n  ".join(plan.problems)
        _out(args, plan.as_dict(), text)
        return 0 if plan.ok else 3
    for note in plan.notes:
        print(note, file=sys.stderr)
    if plan.command[0] == "retroarch" and not args.safe:
        _apply_configs(layout)  # picks up a controller plugged in since last time
    return Launcher.run(plan)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="deckplay-core")
    p.add_argument("--version", action="version", version=__version__)
    p.add_argument("--json", action="store_true", help="machine-readable output for the UI")
    p.add_argument("--home", help="override the DeckPlay folder (default ~/DeckPlay)")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init")
    sub.add_parser("storage")
    sub.add_parser("configure", help="write DeckPlay settings into the emulators")
    sub.add_parser("hotkeys", help="show the hotkeys that work in every emulator")
    b = sub.add_parser("backup", help="back up saves and save states")
    b.add_argument("--list", action="store_true")
    r = sub.add_parser("restore", help="restore a backup (name from `backup --list`)")
    r.add_argument("name")
    l = sub.add_parser("launch")
    l.add_argument("rom")
    l.add_argument("--system", help="e.g. nes, ps3 (default: guess from folder/extension)")
    l.add_argument("--safe", action="store_true", help="start with default settings")
    l.add_argument("--dry-run", action="store_true", help="show the command without running it")
    s = sub.add_parser("scan")
    s.add_argument("path")
    s.add_argument("--install", action="store_true")
    f = sub.add_parser("firmware")
    f.add_argument("file")
    f.add_argument("--install", action="store_true")
    args = p.parse_args(argv)

    layout = Layout(Path(args.home)) if args.home else Layout.default()
    handlers = {"init": cmd_init, "storage": cmd_storage, "scan": cmd_scan, "launch": cmd_launch,
                "firmware": cmd_firmware, "configure": cmd_configure, "hotkeys": cmd_hotkeys,
                "backup": cmd_backup, "restore": cmd_restore}
    try:
        if args.cmd in ("init", "launch", "configure"):
            backup_if_new_version(layout, __version__)
        return handlers[args.cmd](args, layout)
    except FileNotFoundError as e:
        print(f"Not found: {e.filename}", file=sys.stderr)
        return 2
    except ValueError as e:
        print(str(e), file=sys.stderr)
        return 4


if __name__ == "__main__":
    sys.exit(main())
