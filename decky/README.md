# DeckPlay Decky plugin

Quick-access panel (the ••• button) for games started from DeckPlay:

- **In game (RetroArch consoles):** save / load state, fast forward, screenshot,
  emulator menu, quit. Off until you turn on "Buttons in this panel", because
  RetroArch then also accepts these commands from other devices on your Wi-Fi.
- **Hotkeys:** the Select-based hotkeys that work in every console.
- **Install:** game count and "Check my install" (runs `deckplay-core selftest`).

## Install (until it's in the Decky store)
1. Decky settings → enable **Developer mode**.
2. Download `deckplay-decky` from the latest GitHub Actions run, unzip it once to get
   `deckplay-decky.zip`.
3. Decky → Developer → **Install plugin from ZIP** → pick `deckplay-decky.zip`.

Installing it from inside DeckPlay isn't possible: Decky's plugin folder belongs to
root, and the DeckPlay Flatpak is (deliberately) not allowed to write there.

## Develop
```bash
npm ci && npx tsc --noEmit && npx rollup -c     # frontend → dist/index.js
python -m pytest tests                          # backend
```
