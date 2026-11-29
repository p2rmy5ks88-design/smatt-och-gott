# 0003 — Switch emulation: decision

**Decision (2026-11-29): supported through Ryujinx (Ryubing fork) from Flathub, NOT bundled.**

- DeckPlay doesn't ship any Switch emulator. In BIOS & firmware → Nintendo Switch →
  **Install (Flathub)** installs `io.github.ryubing.Ryujinx` (MIT) for the user, on request.
- DeckPlay launches it with read-only access to `~/DeckPlay` and copies the user's own
  `prod.keys` / `title.keys` from `~/DeckPlay/bios/switch/` into Ryujinx's folder.
- The user installs their own Switch firmware once in Ryujinx (Open Ryujinx → Tools →
  Install firmware). DeckPlay never downloads or bundles keys or firmware.
- If the emulator disappears from Flathub, DeckPlay keeps working for everything else.

## Check on a Deck
| Check | Result |
|---|---|
| Install (Flathub) works from DeckPlay | |
| Keys copied (Ryujinx doesn't ask for them) | |
| A game you dumped starts fullscreen from DeckPlay (`--fullscreen` flag) | |
| Controls work (Ryujinx's own input settings, first time) | |
| Speed | |
