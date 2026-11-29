"""Go back to an earlier DeckPlay version if an update breaks something.

Flatpak keeps every published version on the server, so rolling back is
`flatpak update --commit=<id>`. Inside the sandbox this runs on the host through
flatpak-spawn (the manifest allows talking to org.freedesktop.Flatpak).
Saves are backed up first by the CLI.
"""

from __future__ import annotations

import os
import re
import subprocess
from dataclasses import dataclass

APP_ID = "io.github.p2rmy5ks88_design.DeckPlay"
_COMMIT = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True)
class Version:
    commit: str
    subject: str
    date: str


def _host(cmd: list[str]) -> list[str]:
    return ["flatpak-spawn", "--host", *cmd] if os.path.exists("/.flatpak-info") else cmd


def _run(cmd: list[str], run=subprocess.run) -> subprocess.CompletedProcess:
    return run(_host(cmd), capture_output=True, text=True, check=False)


def installed_origin(run=subprocess.run) -> str | None:
    """The remote DeckPlay was installed from, or None for a one-off bundle install."""
    proc = _run(["flatpak", "info", "--show-origin", APP_ID], run)
    origin = proc.stdout.strip() if proc.returncode == 0 else ""
    return origin or None


def parse_log(text: str) -> list[Version]:
    versions, current = [], {}
    for line in text.splitlines():
        key, _, value = line.strip().partition(":")
        key, value = key.strip(), value.strip()
        if key in ("Commit", "Subject", "Date"):
            if key in current:            # a new entry started
                if "Commit" in current:
                    versions.append(current)
                current = {}
            current[key] = value
    if "Commit" in current:
        versions.append(current)
    seen, result = set(), []
    for v in versions:
        if v["Commit"] not in seen and _COMMIT.match(v["Commit"]):
            seen.add(v["Commit"])
            result.append(Version(v["Commit"], v.get("Subject", ""), v.get("Date", "")))
    return result


def list_versions(run=subprocess.run) -> list[Version]:
    origin = installed_origin(run)
    if origin is None:
        raise RuntimeError("DeckPlay was installed from a single file, so there are no older "
                           "versions to go back to. Install it from the DeckPlay repository "
                           "to get rollback.")
    proc = _run(["flatpak", "remote-info", "--log", origin, APP_ID], run)
    if proc.returncode != 0:
        raise RuntimeError(f"couldn't read version history: {proc.stderr.strip()}")
    return parse_log(proc.stdout)


def rollback(commit: str, run=subprocess.run) -> None:
    if not _COMMIT.match(commit):
        raise ValueError("Use a version id from `deckplay-core versions`.")
    proc = _run(["flatpak", "update", "-y", f"--commit={commit}", APP_ID], run)
    if proc.returncode != 0:
        raise RuntimeError(f"rollback failed: {proc.stderr.strip()}")
