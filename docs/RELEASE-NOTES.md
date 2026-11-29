**Test build. Not yet checked on a real Steam Deck.**

## Install
1. Download `deckplay.flatpak` below (Desktop Mode).
2. Konsole: `flatpak install --user -y ~/Downloads/deckplay.flatpak`
3. Check it: `flatpak run --command=deckplay-core io.github.p2rmy5ks88_design.DeckPlay selftest`
4. Steam → Add a Non-Steam Game → DeckPlay.

Decky panel (optional): `deckplay-decky.zip` → Decky → Developer → Install plugin from ZIP.

Full guide: `docs/INSTALL-ON-DECK.md` on the `steamdeck-emulator` branch.
Checksums: `SHA256SUMS.txt`.

## Consoles
NES, SNES, Game Boy / Color, GBA, DS, Mega Drive / Master System / Game Gear, Sega CD,
N64, GameCube, Wii, PlayStation, PSP, PS2, PS3.

DeckPlay includes no games, BIOS files, firmware or keys. Bundled emulator licenses:
`docs/LICENSES.md`.
