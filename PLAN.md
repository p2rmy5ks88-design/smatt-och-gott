# Build Plan — Plug-and-Play Emulation Platform for Steam Deck

Working name: **DeckPlay** (rename anytime).
Branch: `steamdeck-emulator` — separate from `main`; the Little Plates site is untouched.

## Goal

One install from Discover (Flatpak), open it, and play. Every emulator is bundled and
pre-configured, with no extra installs, including PS3, Xbox 360 and Switch where a working
Linux build exists. It fixes the reliability gaps found in RetroDECK and has a modern
controller-first UI and a built-in Decky plugin.

## Legal ground rules (non-negotiable)

These keep the project alive. Projects that broke them (Yuzu) were shut down.

- **No copyrighted BIOS, firmware, keys or commercial games are ever committed or bundled.**
- Users supply their **own dumps**. The app finds, verifies (by hash) and installs them.
- Hash lists (MD5/SHA1 of known-good BIOS files) are fine to ship. The files themselves are not.
- Preinstalled games are **only homebrew with a license that allows redistribution**.
  Each game gets a license file in `games/<name>/LICENSE` before it's added.
- Don't link to ROM or BIOS download sites anywhere in the app, docs or issues.
  That includes third-party BIOS collections (GitHub "retrobios"-style repos, free-download sites).
  Files from those must never be copied into this repo or the app.

### Firmware Sony publishes itself (PS3, PS Vita)

Sony hosts PS3 and PS Vita system software as free public downloads, which lets the
setup wizard be close to plug and play without us redistributing anything:

- The wizard shows a **"Download official firmware from Sony"** button. With the user's
  OK, it downloads straight from Sony's own servers onto the user's device, checks the
  hash against `core/deckplay_core/data/known_firmware.json`, then installs it into RPCS3 / Vita3K.
- If the user already has the file, "Import from file" does the same check and install.
- Before 1.0: re-check Sony's download terms and that the URLs are stable; fall back to
  opening Sony's page in the browser if direct download isn't allowed.
- PS4 firmware is not used: PS4 isn't a target system in this plan.

---

## Architecture

| Layer | Choice | Why |
|---|---|---|
| Packaging | Flatpak (Flathub + own repo) | Installs and updates through Discover, sandboxed, one-step updates |
| Launcher UI | Godot 4 | Controller-first, smooth on Deck, same engine RetroDECK picked for its configurator |
| Core service | Python 3 or Rust daemon | Config writing, BIOS scan, sync, backups, Steam shortcuts |
| Multi-system | RetroArch + stable cores | NES, SNES, GB/GBC/GBA, Genesis, N64, PC Engine, arcade |
| Steam integration | Write `shortcuts.vdf` directly + artwork from SteamGridDB API | One-tap "add all games to Steam" |
| Decky plugin | TypeScript + `@decky/ui` | Quick settings in the Steam sidebar |
| Cloud sync | rclone (Drive/Dropbox/OneDrive) + Syncthing option | Fixes RetroDECK's missing cloud saves |
| CI | GitHub Actions on this branch | Builds Flatpak, runs tests, publishes nightly |

### Emulator per system (re-verify each at build time; projects change fast)

| System | Emulator | Notes / risk |
|---|---|---|
| PS1 | DuckStation | User BIOS required |
| PS2 | PCSX2 | User BIOS required |
| PSP | PPSSPP | No BIOS needed |
| PS Vita | Vita3K | User firmware required |
| **PS3** | **RPCS3** | Native Linux AppImage/Flatpak. User installs PS3 firmware (PUP) from Sony via the wizard |
| GameCube / Wii | Dolphin | No BIOS needed |
| Wii U | Cemu | User keys required |
| DS | melonDS | BIOS optional |
| 3DS | Azahar (Citra successor) | Check current status |
| Xbox | xemu | User BIOS/EEPROM required |
| **Xbox 360** | **Xenia Canary** | Mainly Windows. Plan: run through bundled Wine/Proton layer. **High risk**: needs a prototype first |
| **Switch** | Maintained Ryujinx fork (evaluate at build time) | **High legal + technical risk.** Ship the emulator only. User provides keys/firmware from their own console. Be ready to drop it |

---

## Phases and tasks

Status: `[ ]` todo · `[~]` in progress · `[x]` done

### Phase 0 — Foundations (week 1–2)
- [ ] Confirm the final project name and check for trademark clashes
- [x] Repo layout: `app/` (Godot), `core/` (service), `decky/`, `flatpak/`, `docs/`, `games/`
- [x] License the project (GPL-3.0, compatible with the bundled emulators)
- [x] GitHub Actions: lint + test + build artifact on every push to this branch
- [x] Write `CONTRIBUTING.md` including the legal ground rules above
- [x] Flatpak builds in CI (first run passed, artifact: deckplay-x86_64.flatpak)
- [x] Launcher packaged in the Flatpak: exported Godot player, app icon, menu entry, app details (`flatpak/README.md`)
- [x] CI installs the built package and runs `flatpak/smoke-test.sh`: self-test (RetroArch boots a test NES program, controller profiles, RPCS3 libraries) + launcher start
- [ ] Install the CI Flatpak on a real Deck, open DeckPlay, add it to Steam for Game Mode (guide: `docs/INSTALL-ON-DECK.md`)
- [ ] **Done when:** an empty Flatpak builds in CI and installs on a Deck

### Phase 1 — Packaging spike: prove the hard systems (week 2–4)
- [x] Flatpak manifest bundling RetroArch + cores: NES, SNES, GB/GBC, GBA, DS, Mega Drive/Sega CD, N64, PS1, PSP + Dolphin (GameCube/Wii) + PCSX2 (PS2) + RPCS3 (PS3); checked inside the installed package by CI
- [~] Add RPCS3 inside the Flatpak — RPCS3 0.0.43-20372 builds in CI. To do: boot test on a Deck (guide: `docs/decisions/0001-ps3-rpcs3.md`)
- [x] Xbox 360: Xenia Canary native Linux build (pinned e6cd2e4, checksum) bundled as EXPERIMENTAL; saves in ~/DeckPlay/saves/xbox360. Deck test still decides how far to promote it
- [x] Switch: Ryujinx (Ryubing, MIT) from Flathub, installed on request and launched by DeckPlay; not bundled (`docs/decisions/0003-switch.md`)
- [ ] Measure Flatpak size; decide on bundling everything vs. optional "component packs"
- [~] Test guides written for PS3, Xbox 360 and Switch in `docs/decisions/` (results need a Deck)
- [ ] **Done when:** a written go/no-go for each of PS3, 360 and Switch is in `docs/decisions/`

### Phase 2 — Core service (week 4–8)
- [x] Shared folder layout: `~/DeckPlay/{roms,bios,saves,states,screenshots}`, SD card auto-detect
- [~] Config writer per emulator — RetroArch (paths, hotkeys, player order) and RPCS3 (fullscreen, exit to Steam, games folder) done, user settings kept. To do: emulators added later, resolution presets
- [~] **BIOS/keys import wizard:** scan a folder/USB/SD → hash-match → copy to the right place → report what's missing
- [x] **Official firmware download:** `firmware-download ps3|psvita|psvita-font --yes` fetches from Sony's servers only, checks fingerprint or header + version, installs, hands PS3 firmware to RPCS3. Sony URLs still to confirm on a Deck (Sony now ships PS3 4.93)
- [x] Hash list for PS3 4.92 and Vita 3.74 firmware in `core/deckplay_core/data/known_firmware.json`
- [x] **Player-1 fix:** when docked and an external pad is connected, make it P1 automatically (RetroArch; verify on a Deck)
- [~] **Unified hotkeys:** (scheme + RetroArch done, `deckplay-core hotkeys` shows them; other emulators to do) map one scheme (save/load state, menu, fast-forward, exit) onto every emulator; document gaps
- [x] **Auto-backup** saves + states (incl. PS3 saves) on first run of a new version; keep the last 5
- [x] **Rollback:** save restore (undoable) + `versions` / `rollback COMMIT --yes` for earlier app versions (needs install from a Flatpak repo, not a single file)
- [~] **Safe-mode launch:** done for RetroArch games (`launch --safe`); other emulators to do
- [~] Unit tests for config writers and the hash matcher
- [ ] **Done when:** a fresh install + user BIOS folder → every system boots a test file with zero manual steps

### Phase 3 — Launcher UI (week 6–12, overlaps Phase 2)
- [x] Design mockups: home, library, game page, first-run BIOS step, Decky panel (design canvas)
- [x] Design system: colors, Inter + Space Grotesk (OFL, bundled), thick focus outline; screenshots in docs/screenshots
- [~] First-run wizard: BIOS & firmware step built in Godot (scan + Sony download). Storage, Steam sync, cloud sync steps to do
- [x] Library: grid, console filter, recently played, favorites (Y), search
- [x] Cover art from SteamGridDB with the user's own free API key; shown in DeckPlay and copied to Steam's library on "Add to Steam"
- [x] Game page: play, safe mode, favorite, problems in plain words, hotkeys, per-game picture settings, save states (load from a slot), online play
- [x] Settings screen: Decky in-game buttons, hotkeys, backups + restore, remove from Steam, earlier versions, about/licenses
- [~] Full controller navigation: D-pad focus, A/B, L1/R1 tabs; 19 headless UI checks in CI. Test on a Deck
- [ ] **Done when:** a new user can go from install to playing without leaving Game Mode

### Phase 4 — Steam & Decky integration (week 10–14)
- [x] "Add to Steam library": one entry per game with cover art, keeps other shortcuts, refuses while Steam runs; Home reminds you of new games not in Steam (a silent automatic sync is impossible: Steam is always running in Game Mode)
- [~] Decky plugin: RetroArch in-game actions (opt-in), hotkey cheat sheet, install check; built + tested in CI. To do: per-game resolution / FPS / shader
- [x] Decky plugin talks to the core via `flatpak run --command=deckplay-core` (no extra socket needed)
- [ ] ~~Built-in install~~: not possible from the sandbox (Decky's folder is root-owned). Install from ZIP until it's in the Decky store
- [ ] Submit the plugin to the Decky store
- [ ] **Done when:** games launch from the Steam library and the sidebar panel controls them

### Phase 5 — Sync & transfer (week 12–16)
- [x] Cloud saves via rclone 1.76 (bundled): Google Drive, Dropbox or any folder; newest copy wins, backup before every sync (incl. PS3 saves). OneDrive later
- [ ] Syncthing option for Deck ↔ PC (the "folder" option covers a synced or network folder for now)
- [x] **Wi-Fi transfer:** upload page with a random code in the address + QR code; only to roms/bios; never overwrites; stops when you leave the tab
- [x] USB / SD import: sorts games by console, copies PS3 folders and .cue tracks, skips shared file types, never overwrites
- [ ] **Done when:** play on Deck, continue on a second Deck with the same save

### Phase 6 — Extras that make it great (week 14–20)
- [x] RetroAchievements: one sign-in (token only, password never stored) applied to RetroArch and PCSX2; hardcore option
- [x] Netplay for RetroArch consoles: Host / Join a friend's address from the game page (Dolphin not packaged)
- [x] Community presets: `presets/presets.json` on this branch (hosted by GitHub, contributions via pull request), sanitised on download; your own choices win
- [ ] Optional fast-track updates per emulator (beta channel)
- [ ] HDR in RetroArch where SteamOS supports it; light-gun / gyro profiles
- [ ] Preinstalled homebrew pack: shortlist ~10–30 freely licensed games, verify each license

### Phase 7 — Testing & release (week 18–24)
- [ ] Test matrix: Deck LCD, Deck OLED, docked to TV, Linux desktop (X11 + Wayland)
- [ ] Compatibility list: top games per system with your own dumps → playable / issues
- [ ] Performance presets per system (TDP, resolution) checked on hardware
- [ ] Docs: install, BIOS wizard, FAQ, troubleshooting
- [ ] Public beta via own Flatpak repo → fix → Flathub submission
- [ ] **Done when:** 1.0 is on Flathub and installs from Discover

---

## Key risks

| Risk | Impact | Mitigation |
|---|---|---|
| Switch emulator takedowns | Feature disappears | Keep it an optional component; don't brand around Switch |
| Xenia doesn't run well under Wine on Deck | No 360 | Phase 1 go/no-go before building UI for it |
| Flatpak too large | Slow installs | Optional component packs for heavy emulators |
| Flathub rejects bundled Wine layer | Distribution blocked | Ship 360 support as a separate add-on |
| Emulator updates break configs | The "no troubleshooting" promise fails | Pinned versions, CI boot tests, rollback |
| Scope (this is RetroDECK-sized) | Never ships | Ship 1.0 with Phases 0–4, then add the rest |

## Suggested first sprint (next 2 weeks)

1. Phase 0 in full
2. Flatpak spike with RetroArch + one homebrew game booting in Game Mode
3. RPCS3 + Xenia + Switch go/no-go tests (Phase 1)
4. First UI mockups (Phase 3, first task)
