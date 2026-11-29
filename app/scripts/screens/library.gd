extends HBoxContainer
## Library: consoles on the left, game grid on the right.

const Style = preload("res://scripts/style.gd")
const Tile = preload("res://scripts/tile.gd")

signal open_game(game: Dictionary)
signal message(title: String, text: String)

var core: Node
var accent: Color
var hints: Array = [["A", "Open"], ["B", "Back"], ["L1/R1", "Switch tab"]]
var filter := ""  # "" = all systems
var sidebar: VBoxContainer
var grid: GridContainer
var heading: Label
var tiles: Array = []
var system_buttons: Dictionary = {}
var steam_button: Button


func setup(core_node: Node, accent_color: Color) -> void:
	core = core_node
	accent = accent_color
	add_theme_constant_override("separation", 36)

	sidebar = VBoxContainer.new()
	sidebar.custom_minimum_size.x = 220
	sidebar.add_theme_constant_override("separation", 4)
	add_child(sidebar)

	var right := VBoxContainer.new()
	right.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	right.add_theme_constant_override("separation", 16)
	add_child(right)
	var top := HBoxContainer.new()
	right.add_child(top)
	heading = Style.label("All games", 26, Style.TEXT, true)
	heading.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	top.add_child(heading)
	steam_button = Button.new()
	steam_button.text = "Add to Steam library"
	steam_button.pressed.connect(sync_steam)
	top.add_child(steam_button)

	var scroll := ScrollContainer.new()
	scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
	scroll.follow_focus = true
	scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	right.add_child(scroll)
	var pad := MarginContainer.new()  # room for the focus outline
	pad.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	for side in ["left", "top", "right", "bottom"]:
		pad.add_theme_constant_override("margin_" + side, 10)
	scroll.add_child(pad)
	grid = GridContainer.new()
	grid.columns = 5
	pad.add_child(grid)
	core.library_changed.connect(refresh)


func refresh() -> void:
	for c in sidebar.get_children():
		c.queue_free()
	system_buttons.clear()
	var counts: Dictionary = core.library.get("systems", {})
	var total := 0
	for k in counts:
		total += int(counts[k])
	_system_button("", "All games", total)
	var keys: Array = counts.keys()
	keys.sort()
	for s in keys:
		_system_button(s, Style.system_info(s)[1], int(counts[s]))
	_fill_grid()


func _system_button(system: String, label_text: String, count: int) -> void:
	var b := Button.new()
	b.text = "%s   %d" % [label_text, count]
	b.alignment = HORIZONTAL_ALIGNMENT_LEFT
	b.toggle_mode = true
	b.button_pressed = system == filter
	b.add_theme_stylebox_override("normal", StyleBoxEmpty.new())
	b.add_theme_stylebox_override("pressed", Style.box(Style.TEXT, 10, 12))
	b.add_theme_color_override("font_pressed_color", Style.BG)
	b.add_theme_color_override("font_color", Style.TEXT_2)
	b.pressed.connect(func() -> void: set_filter(system))
	sidebar.add_child(b)
	system_buttons[system] = b


func set_filter(system: String) -> void:
	filter = system
	for s in system_buttons:
		system_buttons[s].button_pressed = s == filter
	_fill_grid()


func _fill_grid() -> void:
	for c in grid.get_children():
		c.queue_free()
	tiles.clear()
	var shown := 0
	for g in core.library.get("games", []):
		if filter != "" and g.get("system", "") != filter:
			continue
		var t := Tile.new()
		t.setup(g, Vector2(174, 174))
		t.chosen.connect(func(game: Dictionary) -> void: open_game.emit(game))
		grid.add_child(t)
		tiles.append(t)
		shown += 1
	var group := "All games" if filter == "" else str(Style.system_info(filter)[1])
	heading.text = "%s   ·   %d game%s" % [group, shown, "" if shown == 1 else "s"]


func focus_first() -> void:
	if not tiles.is_empty():
		tiles[0].grab_focus()
	elif system_buttons.has(""):
		system_buttons[""].grab_focus()


func sync_steam() -> void:
	steam_button.disabled = true
	steam_button.text = "Adding…"
	var r: Dictionary = await core.steam_sync()
	steam_button.disabled = false
	steam_button.text = "Add to Steam library"
	if r.get("ok", false):
		var n := 0
		for a in r.get("accounts", []):
			n = max(n, int(a.get("total_deckplay", 0)))
		message.emit("Added to Steam", "%d game%s will show in your Steam library under Non-Steam the next time Steam starts." % [n, "" if n == 1 else "s"])
	else:
		message.emit("Couldn't add to Steam", str(r.get("error", "Unknown problem")))
