# 0003 — Switch emulation: go/no-go

**Status:** not packaged. High legal and technical risk.

## Background
Nintendo's lawsuit ended Yuzu in 2024, and Ryujinx stopped later that year. Community
forks continue. Because forks appear and disappear, the emulator stays an **optional
component** that can be removed without breaking the rest of DeckPlay.

## Pick a fork: requirements
Check each candidate (community Ryujinx forks, Yuzu forks) at decision time:

| Requirement | Fork A | Fork B |
|---|---|---|
| Open-source license we can redistribute | | |
| Official Linux build | | |
| Release in the last 3 months | | |
| No piracy features or bundled keys/firmware | | |
| Runs well on Deck (test below) | | |

## Rules regardless of fork
- Ship the emulator only. Keys (`prod.keys`) and firmware come from the user's own
  Switch, imported through the setup step. Never downloaded or bundled by DeckPlay.
- Don't use Switch in DeckPlay's name, logo or marketing.

## Deck test
Homebrew `.nro` boots → a game dumped from your own console reaches gameplay →
FPS and stability over 30 minutes, docked and handheld.

## Decision
_Fill in after testing._
