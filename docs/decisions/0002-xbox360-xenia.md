# 0002 — Xbox 360 via Xenia: go/no-go

**Status:** not packaged yet. Highest technical risk in the plan.

## The problem
Xenia (Xenia Canary fork) is developed mainly for Windows and needs Vulkan or D3D12.
Before packaging anything, find out which route actually runs well on the Deck.

## Routes to test, in order
1. **Native Linux build** of Xenia Canary, if the project currently publishes one.
2. **Windows build under Proton/Wine** (add it to Steam as a non-Steam game, force Proton).
3. If neither is playable, **no-go**: Xbox 360 stays out of 1.0.

## Test on the Deck (no DeckPlay needed yet)
Use a game you dumped from your own console, in `~/DeckPlay/roms/xbox360/`.

| Check | Native | Proton |
|---|---|---|
| Starts at all | | |
| Reaches gameplay | | |
| FPS in a light game | | |
| FPS in a heavy game | | |
| Controller works | | |
| Crashes in 30 min | | |

## Packaging if GO
- Native: add as a Flatpak module like RPCS3.
- Proton/Wine: ship as a **separate optional add-on**, because Flathub may not
  accept a bundled Wine layer in the main app.

## Decision
_Fill in after testing._
