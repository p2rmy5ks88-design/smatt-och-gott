extends HBoxContainer
## Game page: play, safe mode, what's wrong if it can't start, and the hotkeys.

const Style = preload("res://scripts/style.gd")

signal back

var core: Node
var accent: Color
var hints: Array = [["A", "Select"], ["B", "Back"]]
var game: Dictionary = {}
var play_button: Button
var problems_box: VBoxContainer
var join_field: LineEdit
const RETROARCH_SYSTEMS := ["nes", "snes", "gb", "gbc", "gba", "genesis", "segacd", "n64", "psx"]


func setup(core_node: Node, accent_color: Color) -> void:
	core = core_node
	accent = accent_color
	add_theme_constant_override("separation", 48)


func show_game(g: Dictionary) -> void:
	game = g
	for c in get_children():
		c.queue_free()
	var info: Array = Style.system_info(str(g.get("system", "")))

	var cover := PanelContainer.new()
	cover.custom_minimum_size = Vector2(360, 460)
	cover.size_flags_vertical = Control.SIZE_SHRINK_BEGIN
	cover.add_theme_stylebox_override("panel", Style.box(info[2], 20, 22))
	cover.clip_children = CanvasItem.CLIP_CHILDREN_AND_DRAW
	var art := Style.cover_texture(g.get("cover"))
	var big := Style.label("" if art != null else info[0], 88, info[3], true)
	big.size_flags_vertical = Control.SIZE_SHRINK_END
	cover.add_child(big)
	if art != null:
		cover.add_theme_stylebox_override("panel", Style.box(info[2], 20, 0))
		Style.add_cover(cover, g.get("cover"))
	add_child(cover)

	var scroll := ScrollContainer.new()
	scroll.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	scroll.follow_focus = true
	scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	add_child(scroll)
	var pad := MarginContainer.new()  # room for the focus outline
	pad.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	for side in ["left", "top", "right", "bottom"]:
		pad.add_theme_constant_override("margin_" + side, 8)
	scroll.add_child(pad)
	var col := VBoxContainer.new()
	col.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	col.add_theme_constant_override("separation", 22)
	pad.add_child(col)
	col.add_child(Style.label("Library  /  " + str(info[1]), 16, Style.MUTED))
	var title := Style.label(str(g.get("title", "")), 48, Style.TEXT, true)
	title.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	col.add_child(title)
	if str(g.get("system", "")) == "xbox360":
		var exp := Style.label("Experimental: Xbox 360 emulation on Linux is early. Many games won't start or run slowly yet.", 16, Style.WARN)
		exp.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		col.add_child(exp)
	var count := int(g.get("play_count", 0))
	col.add_child(Style.label("Played %d time%s" % [count, "" if count == 1 else "s"] if count > 0 else "Not played yet", 18, Style.MUTED))

	var buttons := HBoxContainer.new()
	buttons.add_theme_constant_override("separation", 12)
	col.add_child(buttons)
	play_button = Style.primary_button("   Play   ", accent)
	play_button.pressed.connect(func() -> void: start(false))
	buttons.add_child(play_button)
	var safe := Button.new()
	safe.text = "Safe mode"
	safe.tooltip_text = "Start with default settings, without changing yours"
	safe.pressed.connect(func() -> void: start(true))
	buttons.add_child(safe)
	var fav := Button.new()
	fav.text = "★ Favorite" if g.get("favorite", false) else "☆ Favorite"
	fav.pressed.connect(func() -> void:
		game["favorite"] = not game.get("favorite", false)
		core.set_favorite(str(game.get("path", "")), game["favorite"])
		fav.text = "★ Favorite" if game["favorite"] else "☆ Favorite")
	buttons.add_child(fav)
	var back_button := Button.new()
	back_button.text = "Back"
	back_button.pressed.connect(func() -> void: back.emit())
	buttons.add_child(back_button)

	problems_box = VBoxContainer.new()
	col.add_child(problems_box)

	if str(g.get("system", "")) in RETROARCH_SYSTEMS:
		var online := HBoxContainer.new()
		online.add_theme_constant_override("separation", 10)
		col.add_child(online)
		online.add_child(Style.label("Online with a friend:", 17, Style.TEXT_2))
		var host := Button.new()
		host.text = "Host"
		host.pressed.connect(func() -> void: start(false, ["--host-online"]))
		online.add_child(host)
		join_field = LineEdit.new()
		join_field.placeholder_text = "Friend's address"
		join_field.custom_minimum_size.x = 220
		join_field.add_theme_stylebox_override("normal", Style.box(Style.RAISED, 12, 10))
		join_field.add_theme_stylebox_override("focus", Style.focus_ring(accent, 14))
		online.add_child(join_field)
		var join := Button.new()
		join.text = "Join"
		join.pressed.connect(func() -> void: start(false, ["--join", join_field.text.strip_edges()]))
		online.add_child(join)

	if str(g.get("system", "")) in RETROARCH_SYSTEMS:
		_game_settings(col)
		_save_states(col)

	var keys := PanelContainer.new()
	keys.add_theme_stylebox_override("panel", Style.box(Style.SURFACE, 14, 18))
	col.add_child(keys)
	var list := VBoxContainer.new()
	list.add_theme_constant_override("separation", 6)
	keys.add_child(list)
	list.add_child(Style.label("HOTKEYS IN GAME", 14, Style.MUTED, true))
	for line in core.hotkeys():
		list.add_child(Style.label(str(line), 17, Style.TEXT_2))


const CHOICES := {
	"aspect": ["core", "4:3", "16:9", "full"], "smooth": [false, true],
	"integer": [false, true], "runahead": [0, 1, 2],
}
const LABELS := {"aspect": "Shape", "smooth": "Smooth pixels", "integer": "Pixel-perfect", "runahead": "Lag reduction"}
var setting_buttons: Dictionary = {}


func _value_text(key: String, v) -> String:
	if typeof(v) == TYPE_BOOL:
		return "On" if v else "Off"
	if key == "runahead":
		return "Off" if int(v) == 0 else "%d frame%s" % [int(v), "" if int(v) == 1 else "s"]
	return "Console" if str(v) == "core" else ("Fill screen" if str(v) == "full" else str(v))


func _game_settings(col: VBoxContainer) -> void:
	var path := str(game.get("path", ""))
	var r: Dictionary = core.run_json(["game-settings", path])
	var eff: Dictionary = r.get("effective", {})
	var box := VBoxContainer.new()
	box.add_theme_constant_override("separation", 8)
	col.add_child(box)
	box.add_child(Style.label("PICTURE FOR THIS GAME", 14, Style.MUTED, true))
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 10)
	box.add_child(row)
	setting_buttons.clear()
	for key in ["aspect", "smooth", "integer", "runahead"]:
		var b := Button.new()
		var current = eff.get(key, CHOICES[key][0])
		b.text = "%s: %s" % [LABELS[key], _value_text(key, current)]
		b.add_theme_font_size_override("font_size", 16)
		b.set_meta("value", current)
		b.pressed.connect(func() -> void: _cycle(key, b))
		row.add_child(b)
		setting_buttons[key] = b


func _cycle(key: String, b: Button) -> void:
	var options: Array = CHOICES[key]
	var idx := options.find(b.get_meta("value"))
	var next = options[(idx + 1) % options.size()]
	var text := str(next)
	if typeof(next) == TYPE_BOOL:
		text = "on" if next else "off"
	core.run_json(["game-settings", str(game.get("path", "")), key, text])
	b.set_meta("value", next)
	b.text = "%s: %s" % [LABELS[key], _value_text(key, next)]


func _save_states(col: VBoxContainer) -> void:
	var r: Dictionary = core.run_json(["states", str(game.get("path", ""))])
	var states: Array = r.get("states", [])
	if states.is_empty():
		return
	var box := VBoxContainer.new()
	box.add_theme_constant_override("separation", 8)
	col.add_child(box)
	box.add_child(Style.label("SAVE STATES", 14, Style.MUTED, true))
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 14)
	box.add_child(row)
	for st in states.slice(0, 4):
		var b := Button.new()
		b.custom_minimum_size = Vector2(170, 0)
		var when := Time.get_datetime_string_from_unix_time(int(st.get("modified", 0)), true).substr(0, 16)
		b.text = "Slot %d\n%s" % [int(st.get("slot", 0)), when]
		var thumb := Style.cover_texture(st.get("thumbnail"))
		if thumb != null:
			b.icon = thumb
			b.expand_icon = true
			b.vertical_icon_alignment = VERTICAL_ALIGNMENT_TOP
			b.custom_minimum_size = Vector2(170, 150)
		var slot := int(st.get("slot", 0))
		b.pressed.connect(func() -> void: start(false, ["--state", str(slot)]))
		row.add_child(b)


## Returns true when the game was started.
func start(safe: bool, extra: Array = []) -> bool:
	for c in problems_box.get_children():
		c.queue_free()
	var problems: Array = core.launch_problems(str(game.get("path", "")), safe, extra)
	if not problems.is_empty():
		problems_box.add_child(Style.label("This game can't start yet:", 18, Style.WARN, true))
		for p in problems:
			var l := Style.label("•  " + str(p), 17, Style.TEXT_2)
			l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
			problems_box.add_child(l)
		return false
	if core.game_running:
		return false
	core.launch(str(game.get("path", "")), safe, extra)  # runs in the background; main shows "Playing"
	return true


func focus_first() -> void:
	if play_button != null:
		play_button.grab_focus()
