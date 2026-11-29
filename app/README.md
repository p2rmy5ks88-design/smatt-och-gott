# DeckPlay launcher (Godot 4.7)

Controller-first launcher, built from the mockups. It never touches game files
itself: every action goes through the core service (`deckplay-core --json …`).

| Screen | File | What it does |
|---|---|---|
| Home | `scripts/screens/home.gd` | Continue playing, recently played, empty-library help |
| Library | `scripts/screens/library.gd` | Console filter + game grid |
| Game page | `scripts/screens/game.gd` | Play, safe mode, plain-language problems, hotkeys |
| BIOS & firmware | `scripts/screens/setup.gd` | Scans for the user's BIOS, "Download from Sony" for PS3 / Vita |

Controls: D-pad / stick move, **A** select, **B** back, **L1 / R1** switch tabs
(keyboard: arrows, Enter, Esc, Q / E).

## Run it

```bash
# with the real core (installed with `pip install -e core`)
godot --path app

# with canned data, no games or emulators needed
DECKPLAY_UI_FAKE=$PWD/app/tests/fake godot --path app
```

## Tests

```bash
godot --headless --path app --import
godot --headless --path app -s res://tests/test_runner.gd
```

## Not yet
- Bundled fonts (Inter / Space Grotesk, both OFL): uses Godot's default font for now
- Cover art, settings screen, Steam sync and cloud-sync setup steps
- Packaging the exported launcher into the Flatpak
- Downloads run on the UI thread (the screen pauses while Sony's file downloads)
