# Contributing to DeckPlay

Thanks for helping. Please read the legal rules first: one bad commit can get the whole
project taken down.

## Legal rules (pull requests that break these are closed)

1. **No copyrighted files.** Never commit BIOS files, console firmware (`.PUP` etc.),
   encryption keys (`prod.keys`, `title.keys`, Wii U keys), or commercial games/ROMs/ISOs.
   `.gitignore` blocks the common file types, but you are still responsible.
2. **No links to download them.** No links to ROM sites, BIOS collections (including
   GitHub repos that host BIOS packs) or key dumps, in code, docs, issues or Discord.
3. **Hashes are fine.** MD5/SHA1/SHA256 values used to *verify* a user's own files can
   go in `core/deckplay_core/data/`.
4. **Official sources only.** Firmware the console maker publishes itself (e.g. Sony's
   PS3/Vita updates) may be downloaded by the app *from the maker's servers*, on the
   user's device, with their consent. It's never mirrored or bundled.
5. **Bundled games must be redistributable.** Homebrew only, with its license added as
   `games/<name>/LICENSE` in the same pull request.
6. **Emulator licenses.** Any bundled emulator must have a license compatible with
   GPL-3.0 distribution. Note the license in the pull request.

## Project layout

| Folder | What lives there |
|---|---|
| `core/` | Python core service: folders, BIOS/firmware checks, config writers, sync |
| `app/` | Godot 4 launcher UI |
| `decky/` | Decky Loader plugin (TypeScript) |
| `flatpak/` | Flatpak manifest and packaging |
| `games/` | Freely licensed homebrew games bundled with the app |
| `docs/decisions/` | Go/no-go and architecture decisions |

## Development

```bash
cd core
python3 -m pip install -e ".[dev]"
python3 -m pytest
```

All pull requests must pass CI (tests + Flatpak build).
