"""Decky backend for DeckPlay. Runs on the Deck (outside the Flatpak) and talks to:
  - the DeckPlay core, through `flatpak run --command=deckplay-core ...`
  - a running RetroArch, through its local network command port (UDP 55355,
    enabled by DeckPlay's RetroArch settings, listening on this device only).
"""

import asyncio
import json
import socket

APP_ID = "io.github.p2rmy5ks88_design.DeckPlay"
RETROARCH_PORT = 55355
ALLOWED_COMMANDS = {"SAVE_STATE", "LOAD_STATE", "FAST_FORWARD", "SCREENSHOT", "MENU_TOGGLE", "QUIT"}


async def core(*args: str, timeout: float = 120) -> dict:
    proc = await asyncio.create_subprocess_exec(
        "flatpak", "run", "--command=deckplay-core", APP_ID, "--json", *args,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    try:
        out, err = await asyncio.wait_for(proc.communicate(), timeout)
    except asyncio.TimeoutError:
        proc.kill()
        return {"ok": False, "error": "DeckPlay took too long to answer"}
    try:
        return json.loads(out.decode() or "{}")
    except ValueError:
        return {"ok": False, "error": (err.decode().strip() or "No answer from DeckPlay")[-300:]}


def send_udp(command: str, host: str = "127.0.0.1", port: int = RETROARCH_PORT) -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.sendto(command.encode(), (host, port))


class Plugin:
    async def status(self) -> dict:
        st = await core("status")
        if "root" not in st:
            return {"installed": False, "error": st.get("error", "DeckPlay isn't installed")}
        lib = await core("library")
        return {"installed": True, "games": len(lib.get("games", []))}

    async def hotkeys(self) -> list:
        return (await core("hotkeys")).get("hotkeys", [])

    async def selftest(self) -> dict:
        return await core("selftest", timeout=300)

    async def get_network_commands(self) -> bool:
        st = await core("settings")
        return bool(st.get("settings", {}).get("retroarch_network_commands", False))

    async def set_network_commands(self, enabled: bool) -> dict:
        return await core("settings", "retroarch_network_commands", "on" if enabled else "off")

    async def retroarch_command(self, command: str) -> dict:
        if command not in ALLOWED_COMMANDS:
            return {"ok": False, "error": f"Unknown command {command}"}
        try:
            send_udp(command)
            return {"ok": True}
        except OSError as e:
            return {"ok": False, "error": f"No RetroArch game running ({e})"}

    async def _main(self):
        pass

    async def _unload(self):
        pass
