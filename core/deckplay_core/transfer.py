"""Wi-Fi transfer: a small upload page the user opens on a phone or PC to send games and
BIOS files to the Deck.

Safety: the URL holds a random code (only someone who can see the Deck's screen knows
it); files can only go to roms/<system>/ or bios/ (names are reduced to a plain file
name, nothing is overwritten); it only runs while the transfer screen is open.
"""

from __future__ import annotations

import hmac
import html
import json
import os
import secrets
import socket
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

from .launch import Launcher
from .paths import Layout

MAX_UPLOAD = 64 * 1024**3
CHUNK = 1024 * 1024
STATE_FILE = ".transfer.json"


def local_ip() -> str:
    """The address other devices on the Wi-Fi reach this one at (no packet is sent)."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 9))   # TEST-NET address: only picks the route
            return s.getsockname()[0]
        except OSError:
            return "127.0.0.1"


def targets(layout: Layout) -> dict[str, Path]:
    launcher = Launcher.load(layout)
    t = {s: layout.roms / s for s, cfg in launcher.systems.items() if cfg.get("packaged")}
    t["bios"] = layout.bios
    t["bios-ps2"] = layout.bios / "ps2"
    t["bios-switch"] = layout.bios / "switch"
    t["firmware"] = layout.root / "firmware-inbox"
    return t


def safe_name(raw: str) -> str | None:
    name = Path(unquote(raw).replace("\\", "/")).name.strip()
    if not name or name in (".", "..") or name.startswith(".") or len(name) > 255:
        return None
    return name


PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>DeckPlay transfer</title>
<style>body{margin:0;font-family:system-ui,sans-serif;background:#0D1015;color:#F2F4F7}
main{max-width:560px;margin:0 auto;padding:24px}h1{font-size:28px}label{display:block;margin:16px 0 6px;color:#C7CDD6}
select,input{width:100%;font-size:17px;padding:12px;border-radius:10px;border:1px solid #262C36;background:#161A21;color:#F2F4F7;box-sizing:border-box}
button{margin-top:20px;width:100%;font-size:18px;font-weight:600;padding:14px;border:0;border-radius:12px;background:#4CC2FF;color:#0D1015}
li{margin:6px 0;color:#C7CDD6}.ok{color:#5FD39A}.bad{color:#FFB020}p{color:#9AA3B2}</style></head>
<body><main><h1>Send to DeckPlay</h1>
<p>Only send games and BIOS files you dumped from consoles you own.</p>
<label for="t">Where should it go?</label><select id="t">__OPTIONS__</select>
<label for="f">Files</label><input id="f" type="file" multiple>
<button id="go" type="button">Send</button><ul id="log"></ul></main>
<script>
const log=document.getElementById('log');
document.getElementById('go').onclick=async()=>{
 const t=document.getElementById('t').value;
 for(const file of document.getElementById('f').files){
  const li=document.createElement('li');li.textContent=file.name+' …';log.appendChild(li);
  const r=await fetch('upload/'+encodeURIComponent(t)+'/'+encodeURIComponent(file.name),{method:'PUT',body:file});
  li.textContent=file.name+(r.ok?' ✓ sent':' — '+(await r.text()));li.className=r.ok?'ok':'bad';
 }
};
</script></body></html>"""

LABELS = {"bios": "BIOS files", "bios-ps2": "PS2 BIOS", "bios-switch": "Switch keys (prod.keys / title.keys)",
          "firmware": "Firmware (.PUP)"}


def make_handler(layout: Layout, token: str, dests: dict[str, Path]):
    options = "".join(f'<option value="{html.escape(k)}">{html.escape(LABELS.get(k, k.upper()))}</option>'
                      for k in dests)
    page = PAGE.replace("__OPTIONS__", options).encode()

    class Handler(BaseHTTPRequestHandler):
        server_version = "DeckPlay"

        def log_message(self, *args):  # quiet
            pass

        def _parts(self) -> list[str] | None:
            parts = self.path.split("?", 1)[0].strip("/").split("/")
            if not parts or not hmac.compare_digest(parts[0], token):
                return None
            return parts[1:]

        def _send(self, code: int, body: bytes, ctype: str = "text/plain; charset=utf-8"):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            parts = self._parts()
            if parts is None or parts not in ([], [""]):
                return self._send(404, b"Not found")
            self._send(200, page, "text/html; charset=utf-8")

        def do_PUT(self):
            parts = self._parts()
            if parts is None or len(parts) != 3 or parts[0] != "upload":
                return self._send(404, b"Not found")
            dest_dir = dests.get(unquote(parts[1]))
            name = safe_name(parts[2])
            if dest_dir is None or name is None:
                return self._send(400, b"Not allowed")
            try:
                length = int(self.headers.get("Content-Length", "-1"))
            except ValueError:
                length = -1
            if length < 0 or length > MAX_UPLOAD:
                return self._send(411 if length < 0 else 413, b"Bad size")
            dest = dest_dir / name
            if dest.exists():
                return self._send(409, b"Already on the Deck")
            dest_dir.mkdir(parents=True, exist_ok=True)
            part = dest.with_name(dest.name + ".part")
            remaining = length
            try:
                with open(part, "wb") as out:
                    while remaining > 0:
                        chunk = self.rfile.read(min(CHUNK, remaining))
                        if not chunk:
                            raise OSError("connection closed early")
                        out.write(chunk)
                        remaining -= len(chunk)
                part.replace(dest)
            except OSError as e:
                part.unlink(missing_ok=True)
                return self._send(500, f"Failed: {e}".encode())
            self._send(201, b"OK")

    return Handler


def qr_rows(text: str) -> list[str]:
    """QR code as rows of '1' (dark) / '0' (light), no border. [] if segno is missing."""
    try:
        import segno
    except ImportError:
        return []
    return ["".join("1" if cell else "0" for cell in row)
            for row in segno.make(text, error="m").matrix]


def start(layout: Layout, port: int = 8765, host: str = "0.0.0.0") -> tuple[ThreadingHTTPServer, dict]:
    token = secrets.token_urlsafe(6)
    server = ThreadingHTTPServer((host, port), make_handler(layout, token, targets(layout)))
    url = f"http://{local_ip()}:{server.server_address[1]}/{token}/"
    info = {"url": url, "port": server.server_address[1], "token": token, "pid": os.getpid(),
            "qr": qr_rows(url)}
    layout.root.mkdir(parents=True, exist_ok=True)
    (layout.root / STATE_FILE).write_text(json.dumps(info))
    return server, info


def stop(server: ThreadingHTTPServer, layout: Layout) -> None:
    server.shutdown()
    server.server_close()
    (layout.root / STATE_FILE).unlink(missing_ok=True)
