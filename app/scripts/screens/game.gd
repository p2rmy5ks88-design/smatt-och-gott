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
	var big := Style.label(info[0], 88, info[3], true)
	big.size_flags_vertical = Control.SIZE_SHRINK_END
	cover.add_child(big)
	add_child(cover)

	var col := VBoxContainer.new()
	col.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	col.add_theme_constant_override("separation", 22)
	add_child(col)
	col.add_child(Style.label("Library  /  " + str(info[1]), 16, Style.MUTED))
	var title := Style.label(str(g.get("title", "")), 48, Style.TEXT, true)
	title.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	col.add_child(title)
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

	var keys := PanelContainer.new()
	keys.add_theme_stylebox_override("panel", Style.box(Style.SURFACE, 14, 18))
	col.add_child(keys)
	var list := VBoxContainer.new()
	list.add_theme_constant_override("separation", 6)
	keys.add_child(list)
	list.add_child(Style.label("HOTKEYS IN GAME", 14, Style.MUTED, true))
	for line in core.hotkeys():
		list.add_child(Style.label(str(line), 17, Style.TEXT_2))


## Returns true when the game was started.
func start(safe: bool) -> bool:
	for c in problems_box.get_children():
		c.queue_free()
	var problems: Array = core.launch_problems(str(game.get("path", "")), safe)
	if not problems.is_empty():
		problems_box.add_child(Style.label("This game can't start yet:", 18, Style.WARN, true))
		for p in problems:
			var l := Style.label("•  " + str(p), 17, Style.TEXT_2)
			l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
			problems_box.add_child(l)
		return false
	if core.game_running:
		return false
	core.launch(str(game.get("path", "")), safe)  # runs in the background; main shows "Playing"
	return true


func focus_first() -> void:
	if play_button != null:
		play_button.grab_focus()
