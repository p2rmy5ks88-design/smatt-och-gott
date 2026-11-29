extends VBoxContainer
## Home: "Continue playing" for the last game, then recently played.

const Style = preload("res://scripts/style.gd")
const Tile = preload("res://scripts/tile.gd")

signal open_game(game: Dictionary)
signal play_game(game: Dictionary)

var core: Node
var accent: Color
var hints: Array = [["A", "Play"], ["B", "Back"]]
var play_button: Button
var first_tile: Button
var steam_hint: Label


func setup(core_node: Node, accent_color: Color) -> void:
	core = core_node
	accent = accent_color
	add_theme_constant_override("separation", 32)
	core.library_changed.connect(refresh)


func refresh() -> void:
	for c in get_children():
		c.queue_free()
	play_button = null
	first_tile = null
	steam_hint = null
	var recent: Array = core.library.get("recent", [])
	var games: Array = core.library.get("games", [])
	if games.is_empty():
		_empty_state()
		return
	var last: Dictionary = recent[0] if not recent.is_empty() else games[0]
	_hero(last, not recent.is_empty())

	var st: Dictionary = core.status()
	var new_games := int(st.get("steam", {}).get("new_games", 0))
	if new_games > 0:
		var hint := Style.label("%d new game%s not in your Steam library yet: Library → Add to Steam (in Desktop Mode, with Steam closed)."
			% [new_games, "" if new_games == 1 else "s"], 16, Style.WARN)
		hint.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		add_child(hint)
		steam_hint = hint
	var heading := Style.label("Recently played" if recent.size() > 1 else "Your games", 20, Style.TEXT, true)
	add_child(heading)
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 20)
	add_child(row)
	var list: Array = recent.slice(1, 7) if recent.size() > 1 else games.slice(0, 6)
	for g in list:
		var t := Tile.new()
		t.setup(g)
		t.chosen.connect(func(game: Dictionary) -> void: open_game.emit(game))
		row.add_child(t)
		if first_tile == null:
			first_tile = t


func _hero(game: Dictionary, played: bool) -> void:
	var info: Array = Style.system_info(str(game.get("system", "")))
	var hero := HBoxContainer.new()
	hero.add_theme_constant_override("separation", 32)
	add_child(hero)

	var cover := PanelContainer.new()
	cover.custom_minimum_size = Vector2(520, 292)
	cover.add_theme_stylebox_override("panel", Style.box(info[2], 20, 24))
	cover.clip_children = CanvasItem.CLIP_CHILDREN_AND_DRAW
	var art := Style.cover_texture(game.get("cover"))
	var big := Style.label("" if art != null else info[0], 96, info[3], true)
	big.size_flags_vertical = Control.SIZE_SHRINK_END
	cover.add_child(big)
	if art != null:
		cover.add_theme_stylebox_override("panel", Style.box(info[2], 20, 0))
		Style.add_cover(cover, game.get("cover"))
	hero.add_child(cover)

	var text := VBoxContainer.new()
	text.alignment = BoxContainer.ALIGNMENT_CENTER
	text.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	text.add_theme_constant_override("separation", 14)
	hero.add_child(text)
	text.add_child(Style.label("CONTINUE PLAYING" if played else "START PLAYING", 15, accent, true))
	var title := Style.label(str(game.get("title", "")), 44, Style.TEXT, true)
	title.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	text.add_child(title)
	var count := int(game.get("play_count", 0))
	var meta: String = str(info[1]) + ("  ·  played %d time%s" % [count, "" if count == 1 else "s"] if count > 0 else "")
	text.add_child(Style.label(meta, 18, Style.MUTED))

	var buttons := HBoxContainer.new()
	buttons.add_theme_constant_override("separation", 12)
	text.add_child(buttons)
	play_button = Style.primary_button("  Play  ", accent)
	play_button.pressed.connect(func() -> void: play_game.emit(game))
	buttons.add_child(play_button)
	var details := Button.new()
	details.text = "Game details"
	details.pressed.connect(func() -> void: open_game.emit(game))
	buttons.add_child(details)


func _empty_state() -> void:
	add_child(Style.label("No games yet", 44, Style.TEXT, true))
	var tip := Style.label("Copy your games into the DeckPlay folder, one folder per console:\n"
		+ "~/DeckPlay/roms/nes, ~/DeckPlay/roms/ps3, ...\n"
		+ "They show up here automatically.", 20, Style.TEXT_2)
	add_child(tip)
	play_button = Button.new()
	play_button.text = "Check again"
	play_button.size_flags_horizontal = Control.SIZE_SHRINK_BEGIN
	play_button.pressed.connect(func() -> void: core.refresh_library())
	add_child(play_button)


func focus_first() -> void:
	if play_button != null:
		play_button.grab_focus()
	elif first_tile != null:
		first_tile.grab_focus()
