#!/usr/bin/env bash
# Checks an INSTALLED DeckPlay Flatpak: core, emulators, NES boot, RPCS3, launcher.
# Used by CI after building the package; also safe to run on a Steam Deck:
#   bash flatpak/smoke-test.sh
set -uo pipefail

APP=io.github.p2rmy5ks88_design.DeckPlay
fail=0

step() { printf '\n== %s\n' "$1"; }

step "Installed version"
flatpak info "$APP" | grep -E "Version|Commit|Installed" || { echo "DeckPlay isn't installed"; exit 1; }

step "Core self-test (folders, emulators, NES boot, RPCS3)"
if ! flatpak run --command=deckplay-core "$APP" selftest; then
  fail=1
fi

step "Core status"
flatpak run --command=deckplay-core "$APP" status || fail=1

step "Launcher starts and talks to the core (headless, 3 seconds)"
log=$(mktemp)
timeout 60 flatpak run "$APP" --headless --quit-after 180 >"$log" 2>&1
code=$?
if [ $code -ne 0 ] || grep -qE "SCRIPT ERROR|^ERROR" "$log"; then
  echo "Launcher problem (exit $code):"; cat "$log"; fail=1
else
  echo "OK"
fi
rm -f "$log"

echo
if [ $fail -eq 0 ]; then echo "ALL CHECKS PASSED"; else echo "SOME CHECKS FAILED"; fi
exit $fail
