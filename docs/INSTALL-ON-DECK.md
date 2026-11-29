# Install and test DeckPlay on a Steam Deck (test build)

## 1. Download
GitHub → this repo → **Actions** → newest green run on `steamdeck-emulator` →
**Artifacts** → `deckplay-x86_64.flatpak`. You get a `.zip`; unzip it.

## 2. Install (Desktop Mode, Konsole)
```bash
cd ~/Downloads
flatpak install --user -y deckplay-x86_64.flatpak
```
If it asks for the runtime: `flatpak install --user flathub org.freedesktop.Platform//25.08`

## 3. Check the install
```bash
flatpak run --command=deckplay-core io.github.p2rmy5ks88_design.DeckPlay selftest
```
Every line should say `OK`. On the Deck this also really starts RPCS3.
(Or in DeckPlay: **BIOS & firmware → Check my install**.)

## 4. Add to Game Mode
Steam (Desktop Mode) → **Games → Add a Non-Steam Game** → tick **DeckPlay** → back to Game Mode.

## 5. First run
- DeckPlay opens on **BIOS & firmware**. PS3: **Download from Sony**. Other consoles:
  put your own BIOS dumps on a USB stick or in `~/DeckPlay/bios`, then **Scan again** → **Done**.
- Put your games in `~/DeckPlay/roms/<console>/` (e.g. `roms/nes/`, `roms/ps3/<GAME>/`).

## 6. What to test and report
| Test | What "good" looks like |
|---|---|
| Move around DeckPlay with D-pad, A, B, L1/R1 | Selection outline always visible, nothing needs the touchscreen |
| Start a game on each console you own | Fullscreen, Deck controls work, sound |
| Hotkeys in game | Select+R1 save, Select+L1 load, Select+Start quits back to DeckPlay |
| Dock with an external controller | External controller is player 1 |
| PS3: firmware download + a game you dumped | Firmware installs, game boots (see `docs/decisions/0001-ps3-rpcs3.md`) |

## Extras
- **Decky panel:** see `decky/README.md` (install from ZIP, artifact `deckplay-decky`).
- **Steam library:** Library → Add to Steam (Steam must be closed: Desktop Mode → Steam → Exit).
- **Cover art:** Settings → Cover art, with your free SteamGridDB API key.
- **Cloud saves, Wi-Fi transfer, USB import:** the Add & sync tab.
- **RetroAchievements:** Settings → sign in once.

## Consoles in this build
NES, SNES, Game Boy / Color, Game Boy Advance, Nintendo DS, Mega Drive / Master System /
Game Gear, Sega CD, Nintendo 64, GameCube, Wii, PlayStation, PSP, PlayStation 2, PlayStation 3.
Not yet: PS Vita, Xbox 360, Switch. GameCube/Wii controls need a Deck check
(`docs/decisions/0004-dolphin.md`).

## Known limits of this test build
- Not tested on a real Steam Deck yet: hotkey buttons, player 1 when docked, PCSX2 and
  RPCS3 setting names, and Sony's download addresses need confirming there.
- To remove: `flatpak uninstall --user io.github.p2rmy5ks88_design.DeckPlay`
  (your `~/DeckPlay` folder with games and saves is kept).
