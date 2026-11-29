# Community presets

`presets.json` is downloaded by DeckPlay (Settings → Update presets) from this branch.
Per game you can set:

| Key | Values | Meaning |
|---|---|---|
| `aspect` | `core`, `4:3`, `16:9`, `full` | Picture shape |
| `smooth` | `true` / `false` | Smooth (blurred) pixels |
| `integer` | `true` / `false` | Pixel-perfect scaling |
| `runahead` | `0`–`2` | Frames of input-lag reduction (costs CPU) |

Add a game under its console with the name as DeckPlay shows it, e.g.
`"psx": {"*": {...}, "My Game": {"aspect": "16:9"}}`, and open a pull request.
Anything else in the file is ignored by DeckPlay, so a mistake can't break anyone's setup.
