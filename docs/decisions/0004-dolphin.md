# 0004 — GameCube / Wii via Dolphin: what to check on a Deck

**Status:** packaged (Dolphin 2609b, "nogui" build), controls need a Deck check.

DeckPlay starts games with `dolphin-emu-nogui -p x11 -e <game>` and writes Dolphin's
settings (`~/.var/app/io.github.p2rmy5ks88_design.DeckPlay/config/dolphin-emu/`).

## The part that can't be checked without a Deck
Dolphin names controllers by device. DeckPlay maps **`SDL/0/Steam Virtual Gamepad`**
(the controller Steam Input presents in Game Mode) with SDL's button names
(`Button S` = A, `Shoulder R` = R1...). If a game doesn't react to the controls:

1. Start a GameCube game once, quit, then open Dolphin's log:
   `~/.var/app/io.github.p2rmy5ks88_design.DeckPlay/data/dolphin-emu/Logs/dolphin.log`
   and look for the controller name it detected (a line starting with `SDL/0/`).
2. Put that name into `DOLPHIN_DEVICE` in `core/deckplay_core/configs.py`.

## Results
| Check | Result |
|---|---|
| A GameCube game starts fullscreen | |
| Buttons / sticks / triggers work (GameCube) | |
| Wii game: pointer on right stick, Nunchuk on left stick | |
| Select + Start quits back to DeckPlay | |
| Select + R1 / L1 save / load state | |
| Speed (light and heavy game) | |
