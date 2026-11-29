# Building the DeckPlay Flatpak

CI does all of this on every push (Actions tab → latest run → `deckplay-x86_64.flatpak`).

To build locally on Linux:

```bash
# 1. Export the launcher (needs Godot 4.7.2 + its Linux export template)
godot --headless --path app --import
godot --headless --path app --export-release "Linux" ../build/launcher/deckplay-launcher.x86_64

# 2. Build and install the Flatpak
flatpak-builder --user --install --force-clean build-dir \
  flatpak/io.github.p2rmy5ks88_design.DeckPlay.yml
```

## On the Deck

```bash
flatpak install --user deckplay-x86_64.flatpak       # from the CI artifact
flatpak run io.github.p2rmy5ks88_design.DeckPlay      # opens the launcher
flatpak run --command=deckplay-core io.github.p2rmy5ks88_design.DeckPlay status
```

To use it in Game Mode: Desktop Mode → Steam → Add a Non-Steam Game → DeckPlay.
