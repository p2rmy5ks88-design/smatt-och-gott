# Bundled components and their licenses

DeckPlay itself is GPL-3.0-or-later. Every emulator keeps its own license; they run as
separate programs or RetroArch cores loaded at runtime.

| Component | Used for | License | Source |
|---|---|---|---|
| RetroArch 1.22.2 | Frontend for the retro consoles | GPL-3.0 | github.com/libretro/RetroArch |
| retroarch-joypad-autoconfig | Controller profiles | MIT | github.com/libretro/retroarch-joypad-autoconfig |
| FCEUmm | NES | GPL-2.0 | github.com/libretro/libretro-fceumm |
| Snes9x | SNES | **Non-commercial** (Snes9x license) | github.com/libretro/snes9x |
| Gambatte | Game Boy / Color | GPL-2.0 | github.com/libretro/gambatte-libretro |
| mGBA | Game Boy Advance | MPL-2.0 | github.com/libretro/mgba |
| Genesis Plus GX | Mega Drive, Master System, Game Gear, Sega CD | **Non-commercial** (Genesis Plus GX license) | github.com/libretro/Genesis-Plus-GX |
| Beetle PSX (Mednafen) | PlayStation | GPL-2.0 | github.com/libretro/beetle-psx-libretro |
| DeSmuME | Nintendo DS | GPL-2.0 | github.com/libretro/desmume |
| PPSSPP 1.20.4 | PSP | GPL-2.0+ | github.com/hrydgard/ppsspp |
| Dolphin 2609b | GameCube / Wii | GPL-2.0+ | github.com/dolphin-emu/dolphin |
| Mupen64Plus-Next | Nintendo 64 | GPL-2.0 | github.com/libretro/mupen64plus-libretro-nx |
| PCSX2 2.8.2 | PlayStation 2 | GPL-3.0 | github.com/PCSX2/pcsx2 |
| Xenia Canary e6cd2e4 | Xbox 360 (experimental) | BSD-3-Clause | github.com/xenia-canary/xenia-canary |
| Ryujinx (Ryubing) | Switch: **not bundled**, installed from Flathub on request | MIT | flathub.org (io.github.ryubing.Ryujinx) |
| RPCS3 0.0.43 | PlayStation 3 | GPL-2.0 | github.com/RPCS3/rpcs3 |
| Godot 4.7.2 (export template) | Launcher | MIT | github.com/godotengine/godot |
| rclone 1.76.0 | Cloud saves | MIT | github.com/rclone/rclone |
| segno 1.6.6 | QR code for Wi-Fi transfer | BSD-3-Clause | github.com/heuer/segno |
| Inter 4.1, Space Grotesk | Launcher fonts | SIL OFL 1.1 | github.com/rsms/inter, github.com/floriankarsten/space-grotesk |

**Consequence of the non-commercial cores:** DeckPlay must stay free. It can't be sold
or bundled with something sold while Snes9x and Genesis Plus GX are included. If that
ever changes, swap them for GPL cores (e.g. bsnes for SNES, PicoDrive for Mega Drive).

**Not included, ever:** BIOS files, console firmware, encryption keys, commercial games.
