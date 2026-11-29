"""Command line for the core service. The launcher UI calls this with --json.

  deckplay-core init                 create the folder layout
  deckplay-core storage              list SD cards / USB drives
  deckplay-core scan PATH [--install]   find BIOS dumps in PATH
  deckplay-core firmware FILE [--install]  check a PS3 / Vita firmware file
  deckplay-core launch ROM [--system S] [--safe] [--dry-run]  start a game
  deckplay-core configure | hotkeys | backup [--list] | restore NAME
  deckplay-core firmware-download ps3|psvita|psvita-font [--yes]
  deckplay-core versions | rollback COMMIT --yes
  deckplay-core library             list games and recently played
  deckplay-core selftest            check emulators and cores work here
  deckplay-core steam-sync [--remove]   games in the Steam library
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

from . import __version__
from .bios import BiosDB
from .firmware import FirmwareDB
from . import configs
from .backup import backup_if_new_version, create_backup, list_backups, restore_backup
from .controllers import is_docked, list_joysticks, player_order
from .download import DownloadError, download_firmware
from . import rollback as rollback_mod
from .importer import import_games
from .launch import Launcher
from .selftest import as_dict as selftest_dict, run_selftest
from . import settings as user_settings
from . import achievements
from . import artwork
from . import cloud
from . import host
from . import pergame
from . import steam
from . import transfer
from .library import clean_title, library_dict, list_games, record_play, set_favorite
from .paths import Layout, find_removable_storage


SYSTEM_NAMES = {
    "nes": "NES", "snes": "SNES", "gb": "Game Boy", "gbc": "Game Boy Color",
    "gba": "Game Boy Advance", "genesis": "Mega Drive", "segacd": "Sega CD", "n64": "N64",
    "psx": "PlayStation", "ps2": "PS2", "ps3": "PS3",
}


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


def cmd_firmware_download(args, layout: Layout) -> int:
    if not args.yes:
        if args.json or not sys.stdin.isatty():
            raise ValueError("Downloading needs the user's OK: pass --yes.")
        answer = input(f"Download {args.target} firmware from Sony's servers now? [y/N] ")
        if answer.strip().lower() not in ("y", "yes"):
            print("Cancelled.")
            return 1

    def progress(done, total):
        if not args.json and total:
            print(f"\r  {done * 100 // total}%", end="", file=sys.stderr, flush=True)

    try:
        result = download_firmware(args.target, layout, progress=progress)
    except (DownloadError, OSError) as e:
        _out(args, {"ok": False, "error": str(e)}, f"Download failed: {e}")
        return 1
    data = {"ok": True, **result.as_dict()}
    text = f"\nInstalled official {result.system} firmware {result.version} to {result.path}"
    if result.system == "ps3":
        data["emulator_install"] = FirmwareDB.install_into_emulator(result.path)
        text += f"\nRPCS3 firmware install: {data['emulator_install']}"
    _out(args, data, text)
    return 0


def cmd_versions(args, layout: Layout) -> int:
    try:
        versions = rollback_mod.list_versions()
    except RuntimeError as e:
        _out(args, {"ok": False, "error": str(e)}, str(e))
        return 1
    _out(args, {"ok": True, "versions": [v.__dict__ for v in versions]},
         "\n".join(f"{v.commit}  {v.date}  {v.subject}" for v in versions) or "No versions found")
    return 0


def cmd_rollback(args, layout: Layout) -> int:
    if not args.yes:
        raise ValueError("Going back to an older version needs the user's OK: pass --yes.")
    safety = create_backup(layout, "before-rollback", extras=configs.extra_save_dirs())
    try:
        rollback_mod.rollback(args.commit)
    except RuntimeError as e:
        _out(args, {"ok": False, "error": str(e)}, str(e))
        return 1
    _out(args, {"ok": True, "commit": args.commit, "backup": str(safety) if safety else None},
         f"DeckPlay rolled back to {args.commit[:12]}. Restart DeckPlay to use it."
         + (f" Saves backed up as {safety.name}." if safety else ""))
    return 0


def _apply_configs(layout: Layout) -> dict:
    order = player_order(list_joysticks(), is_docked())
    path = configs.write_retroarch(layout, player_order=order)
    rpcs3 = configs.write_rpcs3(layout)
    pcsx2 = configs.write_pcsx2(layout)
    dolphin = configs.write_dolphin(layout)
    configs.install_ppsspp_assets(layout)
    return {"retroarch_cfg": str(path), "rpcs3_cfg": str(rpcs3), "pcsx2_ini": str(pcsx2),
            "dolphin_ini": str(dolphin), "player_order": order}


def cmd_configure(args, layout: Layout) -> int:
    layout.create()
    data = _apply_configs(layout)
    _out(args, data, f"Settings written to {data['retroarch_cfg']} and {data['rpcs3_cfg']}\n"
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
    dest = create_backup(layout, "manual", extras=configs.extra_save_dirs())
    _out(args, {"backup": str(dest) if dest else None},
         f"Backed up to {dest}" if dest else "Nothing to back up yet")
    return 0


def cmd_restore(args, layout: Layout) -> int:
    if Path(args.name).name != args.name or not args.name.startswith("deckplay-"):
        raise ValueError("Use a backup name from `deckplay-core backup --list`.")
    path = layout.backups / args.name
    safety = restore_backup(layout, path, extras=configs.extra_save_dirs())
    _out(args, {"restored": str(path), "safety_backup": str(safety) if safety else None},
         f"Restored {path.name}" + (f" (previous state saved as {safety.name})" if safety else ""))
    return 0


def cmd_status(args, layout: Layout) -> int:
    firmware = {s: any((layout.firmware / s).glob("*.PUP")) for s in ("ps3", "psvita")}
    ps2 = layout.bios / "ps2"
    data = {"root": str(layout.root), "roms": str(layout.roms), "bios": str(layout.bios),
            "firmware": firmware,
            "ps2_bios": ps2.is_dir() and any(p.suffix.lower() == ".bin" for p in ps2.iterdir()), "storage": [str(d) for d in find_removable_storage()],
            "setup_done": (layout.root / ".setup-done").exists(),
            "steam": steam.pending(layout, [g.__dict__ for g in list_games(layout)])}
    _out(args, data, "\n".join(f"{k}: {v}" for k, v in data.items()))
    return 0


def cmd_setup_done(args, layout: Layout) -> int:
    layout.root.mkdir(parents=True, exist_ok=True)
    (layout.root / ".setup-done").write_text("1")
    _out(args, {"ok": True}, "Setup marked as done")
    return 0


def cmd_selftest(args, layout: Layout) -> int:
    checks = run_selftest(layout)
    data = selftest_dict(checks)
    lines = [f"{'OK  ' if c.ok else 'FAIL'}  {c.name}: {c.detail}" for c in checks]
    lines.append("All good." if data["ok"] else "Some checks failed: see above.")
    _out(args, data, "\n".join(lines))
    return 0 if data["ok"] else 1


def cmd_steam_sync(args, layout: Layout) -> int:
    games = [] if args.remove else library_dict(layout)["games"]
    labels = {s: s.upper() for s in Launcher.load(layout).systems}
    labels.update(SYSTEM_NAMES)
    result = steam.sync(layout, games, labels, force=args.force)
    if result["ok"]:
        lines = [f"Steam account {a['account']}: {a['total_deckplay']} DeckPlay games "
                 f"({a['added']} new, {a['removed']} removed, {a['kept_other']} other shortcuts kept)"
                 for a in result["accounts"]]
        lines.append("Start Steam again to see them.")
        text = "\n".join(lines)
    else:
        text = result["error"]
    _out(args, result, text)
    return 0 if result["ok"] else 1


def cmd_settings(args, layout: Layout) -> int:
    if args.key is None:
        values = user_settings.load(layout)
    else:
        if args.value is None:
            raise ValueError("Give a value, e.g. `settings retroarch_network_commands on`")
        values = user_settings.save(layout, args.key, user_settings.parse_value(args.key, args.value))
        configs.write_retroarch(layout)  # apply right away
    _out(args, {"ok": True, "settings": values},
         "\n".join(f"{k}: {v}" for k, v in values.items()))
    return 0


def cmd_import(args, layout: Layout) -> int:
    report = import_games(args.path, layout).as_dict()
    text = f"Copied {report['copied']} game(s): " + ", ".join(
        f"{SYSTEM_NAMES.get(k, k)} {v}" for k, v in report["per_system"].items())
    if report["already_there"]:
        text += f"\n{report['already_there']} already in DeckPlay"
    if report["skipped_ambiguous"]:
        text += "\nNot sure which console (put these in the right roms folder yourself):\n  " + \
            "\n  ".join(report["skipped_ambiguous"])
    _out(args, report, text)
    return 0


def cmd_transfer(args, layout: Layout) -> int:
    import signal
    server, info = transfer.start(layout, port=args.port)
    signal.signal(signal.SIGTERM, lambda *a: (_ for _ in ()).throw(KeyboardInterrupt()))
    _out(args, {"ok": True, **info}, f"Open this on your phone or PC: {info['url']}\nCtrl+C to stop.")
    sys.stdout.flush()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        transfer.stop(server, layout)
    return 0


def cmd_cloud(args, layout: Layout) -> int:
    if args.action == "status":
        r = cloud.status(layout)
        text = (f"Connected ({r['provider']})" if r["connected"] else "Not connected") + \
            (f", last sync {time.strftime('%Y-%m-%d %H:%M', time.localtime(r['last_sync']))}"
             if r.get("last_sync") else "")
    elif args.action == "connect":
        if not args.provider:
            raise ValueError("Which one? " + ", ".join(cloud.PROVIDERS))
        r = cloud.connect(layout, args.provider, args.folder)
        text = "Connected." if r["ok"] else r["error"]
    elif args.action == "disconnect":
        r = cloud.disconnect(layout)
        text = "Disconnected." if r["ok"] else r["error"]
    else:
        r = cloud.sync(layout, extras=configs.extra_save_dirs())
        text = "Saves synced." if r["ok"] else r["error"]
    _out(args, r, text)
    return 0 if r.get("ok") else 1


def cmd_favorite(args, layout: Layout) -> int:
    on = user_settings.parse_on_off(args.state)
    set_favorite(layout, args.rom, on)
    _out(args, {"ok": True, "favorite": bool(on)}, "Favorite" if on else "Not a favorite")
    return 0


def cmd_achievements(args, layout: Layout) -> int:
    if args.action == "login":
        import getpass
        user = args.username or (input("RetroAchievements username: ") if not args.json else "")
        password = os.environ.get("DECKPLAY_RA_PASSWORD") or (
            getpass.getpass("Password (not stored): ") if sys.stdin.isatty() else sys.stdin.readline().rstrip("\n"))
        if not user or not password:
            raise ValueError("Username and password are needed")
        try:
            account = achievements.login(user, password)
        except achievements.LoginError as e:
            _out(args, {"ok": False, "error": str(e)}, str(e))
            return 1
        achievements.save(layout, account, hardcore=args.hardcore)
        _apply_configs(layout)
        _out(args, {"ok": True, "username": account["username"]},
             f"Signed in as {account['username']}. Achievements are on in RetroArch and PCSX2.")
    elif args.action == "logout":
        achievements.logout(layout)
        _apply_configs(layout)
        _out(args, {"ok": True}, "Signed out of RetroAchievements.")
    else:
        acc = achievements.load(layout)
        _out(args, {"ok": True, "signed_in": bool(acc), "username": (acc or {}).get("username"),
                    "hardcore": bool((acc or {}).get("hardcore"))},
             f"Signed in as {acc['username']}" if acc else "Not signed in")
    return 0


def cmd_artwork(args, layout: Layout) -> int:
    key = user_settings.load(layout)["steamgriddb_key"]
    if not key:
        raise ValueError("Add your SteamGridDB API key first: "
                         "settings steamgriddb_key <KEY> (free at steamgriddb.com → Preferences → API)")
    r = artwork.fetch_missing(layout, key)
    text = (f"Downloaded {r['downloaded']} cover(s)." + (f" No cover found for {len(r['not_found'])}."
            if r["not_found"] else "")) if r["ok"] else r["error"]
    _out(args, r, text)
    return 0 if r["ok"] else 1


def _parse_game_setting(key: str, text: str):
    if key in ("smooth", "integer"):
        return user_settings.parse_on_off(text)
    if key == "runahead":
        try:
            return int(text)
        except ValueError:
            raise ValueError("runahead must be 0, 1 or 2")
    return text


def cmd_game_settings(args, layout: Layout) -> int:
    rom = str(Path(args.rom))
    if args.reset:
        pergame.reset_user_settings(layout, rom)
    elif args.key:
        if args.value is None:
            raise ValueError("Give a value")
        pergame.set_user_setting(layout, rom, args.key, _parse_game_setting(args.key, args.value))
    launcher = Launcher.load(layout)
    system = args.system or launcher.guess_system(Path(rom)) or ""
    title = clean_title(Path(rom).stem)
    data = {"ok": True, "system": system,
            "effective": pergame.effective(layout, system, title, rom),
            "yours": pergame.user_settings_for(layout, rom),
            "supported": launcher.systems.get(system, {}).get("emulator") == "retroarch"}
    _out(args, data, "\n".join(f"{k}: {v}" for k, v in data["effective"].items()) or "Defaults")
    return 0


def cmd_states(args, layout: Layout) -> int:
    states = pergame.list_states(layout, args.rom)
    _out(args, {"ok": True, "states": states},
         "\n".join(f"slot {s['slot']}: {time.strftime('%Y-%m-%d %H:%M', time.localtime(s['modified']))}"
                   for s in states) or "No save states yet")
    return 0


def cmd_presets(args, layout: Layout) -> int:
    r = pergame.update_presets(layout)
    _out(args, r, f"{r['presets']} presets downloaded." if r["ok"] else r["error"])
    return 0 if r["ok"] else 1


def cmd_switch(args, layout: Layout) -> int:
    if args.action == "install":
        if not args.yes:
            raise ValueError("Installing Ryujinx from Flathub needs the user's OK: pass --yes.")
        r = host.install_app(host.RYUJINX)
        if r["ok"]:
            host.install_switch_keys(layout)
        _out(args, r, "Ryujinx installed." if r["ok"] else r["error"])
        return 0 if r["ok"] else 1
    if args.action == "open":
        import subprocess
        host.install_switch_keys(layout)
        subprocess.Popen(host.run_command(host.RYUJINX, layout, []))
        _out(args, {"ok": True}, "Ryujinx opened")
        return 0
    data = {"ok": True, "installed": host.app_installed(host.RYUJINX),
            "keys": [k.name for k in host.switch_keys(layout)], "app": host.RYUJINX}
    _out(args, data, f"Ryujinx installed: {data['installed']}\nKeys: {', '.join(data['keys']) or 'none'}")
    return 0


def cmd_library(args, layout: Layout) -> int:
    data = library_dict(layout)
    lines = [f"{g['system']:>8}  {g['title']}" for g in data["games"]]
    _out(args, data, "\n".join(lines) or f"No games yet. Put them in {layout.roms}/<system>/")
    return 0


def cmd_launch(args, layout: Layout) -> int:
    launcher = Launcher.load(layout)
    plan = launcher.plan(args.rom, args.system, safe=args.safe,
                         netplay_host=args.host_online, netplay_join=args.join,
                         state_slot=args.state)
    if args.dry_run or not plan.ok:
        text = " ".join(plan.command) if plan.ok else "Can't start this game:\n  " + \
            "\n  ".join(plan.problems)
        _out(args, plan.as_dict(), text)
        return 0 if plan.ok else 3
    for note in plan.notes:
        print(note, file=sys.stderr)
    if plan.command[0] in ("retroarch", "rpcs3", "pcsx2-qt", "dolphin-emu-nogui") and not args.safe:
        _apply_configs(layout)  # picks up a controller plugged in since last time
    if plan.command[0] == "retroarch" and not args.safe:
        core_so = next((Path(a).name for a in plan.command if a.endswith("_libretro.so")), "")
        if core_so in pergame.CORE_NAMES:
            values = pergame.effective(layout, plan.system, clean_title(Path(args.rom).stem), str(Path(args.rom)))
            pergame.write_game_override(pergame.CORE_NAMES[core_so], Path(args.rom), values)
    if plan.system == "switch":
        host.install_switch_keys(layout)   # the user's own keys, refreshed every launch
    record_play(layout, args.rom)
    return Launcher.run(plan)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="deckplay-core")
    p.add_argument("--version", action="version", version=__version__)
    p.add_argument("--json", action="store_true", help="machine-readable output for the UI")
    p.add_argument("--home", help="override the DeckPlay folder (default ~/DeckPlay)")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init")
    sub.add_parser("storage")
    ss = sub.add_parser("steam-sync", help="add your games to the Steam library (Steam must be closed)")
    ss.add_argument("--force", action="store_true", help="write even if Steam seems to be running")
    ss.add_argument("--remove", action="store_true", help="remove all DeckPlay games from Steam")
    st = sub.add_parser("settings", help="show or change a setting")
    st.add_argument("key", nargs="?")
    st.add_argument("value", nargs="?")
    im = sub.add_parser("import", help="copy games from a USB stick or folder into DeckPlay")
    im.add_argument("path")
    tr = sub.add_parser("transfer", help="Wi-Fi upload page for games and BIOS files")
    tr.add_argument("--port", type=int, default=8765)
    cl = sub.add_parser("cloud", help="cloud saves: status | connect PROVIDER [--folder F] | sync | disconnect")
    cl.add_argument("action", choices=["status", "connect", "sync", "disconnect"])
    cl.add_argument("provider", nargs="?")
    cl.add_argument("--folder")
    fv = sub.add_parser("favorite", help="mark a game as favorite: favorite ROM on|off")
    fv.add_argument("rom")
    fv.add_argument("state")
    ac = sub.add_parser("achievements", help="RetroAchievements: status | login [USER] [--hardcore] | logout")
    ac.add_argument("action", choices=["status", "login", "logout"])
    ac.add_argument("username", nargs="?")
    ac.add_argument("--hardcore", action="store_true")
    sub.add_parser("artwork", help="download missing cover art from SteamGridDB")
    gs = sub.add_parser("game-settings", help="per-game settings: ROM [KEY VALUE] [--reset]")
    gs.add_argument("rom")
    gs.add_argument("key", nargs="?", choices=list(pergame.SCHEMA))
    gs.add_argument("value", nargs="?")
    gs.add_argument("--reset", action="store_true")
    gs.add_argument("--system")
    stt = sub.add_parser("states", help="list a game's save states")
    stt.add_argument("rom")
    sub.add_parser("presets", help="download the latest community presets")
    sw = sub.add_parser("switch", help="Switch via Ryujinx from Flathub: status | install --yes | open")
    sw.add_argument("action", choices=["status", "install", "open"])
    sw.add_argument("--yes", action="store_true")
    sub.add_parser("selftest", help="check that emulators and cores work on this machine")
    sub.add_parser("status", help="folders, firmware and first-run state for the UI")
    sub.add_parser("setup-done", help="mark the first-run setup as finished")
    sub.add_parser("library", help="list games in ~/DeckPlay/roms")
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
    l.add_argument("--host-online", action="store_true", help="netplay: host a game a friend can join")
    l.add_argument("--join", metavar="ADDRESS", help="netplay: join a friend's game")
    l.add_argument("--state", type=int, metavar="SLOT", help="start from a save state (RetroArch)")
    l.add_argument("--dry-run", action="store_true", help="show the command without running it")
    s = sub.add_parser("scan")
    s.add_argument("path")
    s.add_argument("--install", action="store_true")
    f = sub.add_parser("firmware")
    f.add_argument("file")
    f.add_argument("--install", action="store_true")
    d = sub.add_parser("firmware-download", help="get PS3 / PS Vita firmware from Sony")
    d.add_argument("target", choices=["ps3", "psvita", "psvita-font"])
    d.add_argument("--yes", action="store_true", help="agree to download without asking")
    sub.add_parser("versions", help="list DeckPlay versions you can go back to")
    rb = sub.add_parser("rollback", help="go back to an earlier DeckPlay version")
    rb.add_argument("commit")
    rb.add_argument("--yes", action="store_true")
    args = p.parse_args(argv)

    layout = Layout(Path(args.home)) if args.home else Layout.default()
    handlers = {"init": cmd_init, "storage": cmd_storage, "scan": cmd_scan, "launch": cmd_launch,
                "firmware": cmd_firmware, "configure": cmd_configure, "hotkeys": cmd_hotkeys,
                "backup": cmd_backup, "restore": cmd_restore,
                "firmware-download": cmd_firmware_download, "versions": cmd_versions,
                "rollback": cmd_rollback, "library": cmd_library,
                "status": cmd_status, "setup-done": cmd_setup_done,
                "selftest": cmd_selftest, "steam-sync": cmd_steam_sync,
                "settings": cmd_settings, "import": cmd_import,
                "transfer": cmd_transfer, "cloud": cmd_cloud,
                "favorite": cmd_favorite, "achievements": cmd_achievements,
                "artwork": cmd_artwork, "game-settings": cmd_game_settings,
                "presets": cmd_presets, "states": cmd_states,
                "switch": cmd_switch}
    try:
        if args.cmd in ("init", "launch", "configure"):
            backup_if_new_version(layout, __version__, extras=configs.extra_save_dirs())
        return handlers[args.cmd](args, layout)
    except FileNotFoundError as e:
        return _fail(args, f"Not found: {e.filename}", 2)
    except ValueError as e:
        return _fail(args, str(e), 4)
    except Exception as e:  # never die silently: the launcher must be able to show why
        log = _log_crash(layout)
        return _fail(args, f"{type(e).__name__}: {e}" + (f" (details in {log})" if log else ""), 1)


def _fail(args, message: str, code: int) -> int:
    if getattr(args, "json", False):
        print(json.dumps({"ok": False, "error": message, "exit_code": code}))
    print(message, file=sys.stderr)
    return code


def _log_crash(layout: Layout) -> str | None:
    import traceback
    try:
        logdir = layout.root / "logs"
        logdir.mkdir(parents=True, exist_ok=True)
        path = logdir / "core-errors.log"
        with open(path, "a") as f:
            f.write(time.strftime("\n=== %Y-%m-%d %H:%M:%S ===\n") + " ".join(sys.argv) + "\n")
            f.write(traceback.format_exc())
        return str(path)
    except OSError:
        return None


if __name__ == "__main__":
    sys.exit(main())
