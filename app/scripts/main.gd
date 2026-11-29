extends Control
## DeckPlay launcher root: top bar with tabs, the current screen, button hints.
## Controller: D-pad/stick moves focus, A selects, B goes back, L1/R1 switch tabs.

const Style = preload("res://scripts/style.gd")
const Core = preload("res://scripts/core.gd")
const HomeScreen = preload("res://scripts/screens/home.gd")
const LibraryScreen = preload("res://scripts/screens/library.gd")
const GameScreen = preload("res://scripts/screens/game.gd")
const SetupScreen = preload("res://scripts/screens/setup.gd")
const SyncScreen = preload("res://scripts/screens/sync.gd")
const SettingsScreen = preload("res://scripts/screens/settings.gd")

const TABS := ["home", "library", "sync", "setup", "settings"]
const TAB_LABELS := {"home": "Home", "library": "Library", "sync": "Add & sync", "setup": "BIOS & firmware", "settings": "Settings"}

var accent := Style.DEFAULT_ACCENT
var core: Node
var screens: Dictionary = {}
var current := ""
var previous := "home"
var tab_buttons: Dictionary = {}
var content: Control
var footer: HBoxContainer
var overlay: PanelContainer
var overlay_title: Label
var overlay_text: Label
var overlay_button: Button


func _ready() -> void:
	_register_inputs()
	theme = Style.build_theme(accent)
	core = Core.new()
	core.name = "Core"
	add_child(core)

	var bg := ColorRect.new()
	bg.color = Style.BG
	bg.set_anchors_preset(Control.PRESET_FULL_RECT)
	add_child(bg)

	var root := VBoxContainer.new()
	root.set_anchors_preset(Control.PRESET_FULL_RECT)
	root.add_theme_constant_override("separation", 0)
	add_child(root)
	root.add_child(_header())

	var margin := MarginContainer.new()
	margin.size_flags_vertical = Control.SIZE_EXPAND_FILL
	margin.add_theme_constant_override("margin_left", 48)
	margin.add_theme_constant_override("margin_right", 48)
	margin.add_theme_constant_override("margin_top", 32)
	margin.add_theme_constant_override("margin_bottom", 16)
	root.add_child(margin)
	content = Control.new()
	content.size_flags_vertical = Control.SIZE_EXPAND_FILL
	margin.add_child(content)
	root.add_child(_footer())

	_add_screen("home", HomeScreen.new())
	_add_screen("library", LibraryScreen.new())
	_add_screen("game", GameScreen.new())
	_add_screen("setup", SetupScreen.new())
	_add_screen("sync", SyncScreen.new())
	_add_screen("settings", SettingsScreen.new())
	screens["settings"].message.connect(func(t: String, x: String) -> void: _show_message(t, x))
	screens["sync"].message.connect(func(t: String, x: String) -> void: _show_message(t, x))
	screens["home"].open_game.connect(open_game)
	screens["home"].play_game.connect(func(g: Dictionary) -> void:
		open_game(g)
		screens["game"].start(false))
	screens["library"].open_game.connect(open_game)
	screens["library"].message.connect(func(t: String, x: String) -> void: _show_message(t, x))
	screens["game"].back.connect(go_back)
	screens["setup"].finished.connect(func() -> void: show_screen("home"))

	_build_overlay()
	core.game_started.connect(_on_game_started)
	core.game_finished.connect(_on_game_finished)

	var health: Dictionary = core.health()
	if not health.get("ok", false):
		_show_message("DeckPlay couldn't start its core service",
			"Reinstalling DeckPlay usually fixes this.\n\nDetails: " + str(health.get("error", "")), "Try again")
		overlay_button.pressed.connect(func() -> void: get_tree().reload_current_scene(), CONNECT_ONE_SHOT)
		return
	core.refresh_library()
	var st: Dictionary = core.status()
	show_screen("home" if st.get("setup_done", false) else "setup")


func _build_overlay() -> void:
	overlay = PanelContainer.new()
	overlay.set_anchors_preset(Control.PRESET_FULL_RECT)
	overlay.mouse_filter = Control.MOUSE_FILTER_STOP
	overlay.add_theme_stylebox_override("panel", Style.box(Color(Style.BG, 0.96), 0, 64))
	overlay.visible = false
	add_child(overlay)
	var col := VBoxContainer.new()
	col.alignment = BoxContainer.ALIGNMENT_CENTER
	col.add_theme_constant_override("separation", 20)
	overlay.add_child(col)
	overlay_title = Style.label("", 40, Style.TEXT, true)
	overlay_title.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	overlay_title.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	col.add_child(overlay_title)
	overlay_text = Style.label("", 18, Style.TEXT_2)
	overlay_text.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	overlay_text.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	col.add_child(overlay_text)
	overlay_button = Style.primary_button("OK", accent)
	overlay_button.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
	overlay_button.pressed.connect(_hide_overlay)
	col.add_child(overlay_button)


func _show_message(title: String, text: String, button: String = "OK") -> void:
	overlay_title.text = title
	overlay_text.text = text
	overlay_button.text = "  %s  " % button
	overlay_button.visible = true
	overlay.visible = true
	overlay_button.grab_focus()


func _hide_overlay() -> void:
	overlay.visible = false
	if current != "":
		screens[current].focus_first()


func _on_game_started(_path: String) -> void:
	overlay_title.text = "Playing"
	overlay_text.text = "DeckPlay comes back here when you quit the game.\nHold Select and press Start to quit."
	overlay_button.visible = false
	overlay.visible = true


func _on_game_finished(result: Dictionary) -> void:
	var code := int(result.get("exit_code", 0))
	if code != 0 and float(result.get("seconds", 99.0)) < 20.0:
		var details := str(result.get("output", "")).strip_edges()
		_show_message("The game closed with an error",
			"Try Safe mode on the game page. If it keeps happening, run Check my install under BIOS & firmware."
			+ ("\n\n" + details if details != "" else ""))
	else:
		_hide_overlay()


func _register_inputs() -> void:
	# L1 / R1 switch tabs (Q / E on a keyboard).
	for action in [["tab_prev", JOY_BUTTON_LEFT_SHOULDER, KEY_Q], ["tab_next", JOY_BUTTON_RIGHT_SHOULDER, KEY_E],
			["favorite", JOY_BUTTON_Y, KEY_F]]:
		if InputMap.has_action(action[0]):
			continue
		InputMap.add_action(action[0])
		var pad := InputEventJoypadButton.new()
		pad.button_index = action[1]
		InputMap.action_add_event(action[0], pad)
		var key := InputEventKey.new()
		key.physical_keycode = action[2]
		InputMap.action_add_event(action[0], key)


func _header() -> Control:
	var m := MarginContainer.new()
	m.add_theme_constant_override("margin_left", 48)
	m.add_theme_constant_override("margin_right", 48)
	m.add_theme_constant_override("margin_top", 24)
	var h := HBoxContainer.new()
	h.add_theme_constant_override("separation", 32)
	m.add_child(h)
	var logo := HBoxContainer.new()
	logo.add_theme_constant_override("separation", 0)
	logo.add_child(Style.label("Deck", 28, Style.TEXT, true))
	logo.add_child(Style.label("Play", 28, accent, true))
	h.add_child(logo)
	var tabs := HBoxContainer.new()
	tabs.add_theme_constant_override("separation", 8)
	h.add_child(tabs)
	tabs.add_child(Style.label("L1", 13, Style.MUTED, true))
	for t in TABS:
		var b := Button.new()
		b.text = TAB_LABELS[t]
		b.focus_mode = Control.FOCUS_NONE  # tabs change with L1/R1, focus stays in the content
		b.toggle_mode = true
		b.add_theme_stylebox_override("normal", Style.box(Color(0, 0, 0, 0), 999, 10))
		b.add_theme_stylebox_override("pressed", Style.box(Style.TEXT, 999, 10))
		b.add_theme_color_override("font_pressed_color", Style.BG)
		b.add_theme_color_override("font_color", Style.TEXT_2)
		b.pressed.connect(func() -> void: show_screen(t))
		tabs.add_child(b)
		tab_buttons[t] = b
	tabs.add_child(Style.label("R1", 13, Style.MUTED, true))
	return m


func _footer() -> Control:
	var p := PanelContainer.new()
	p.add_theme_stylebox_override("panel", Style.box(Style.FOOTER, 0, 18))
	footer = HBoxContainer.new()
	footer.add_theme_constant_override("separation", 28)
	p.add_child(footer)
	return p


func _add_screen(id: String, screen: Control) -> void:
	screen.name = id.capitalize()
	screen.set_anchors_preset(Control.PRESET_FULL_RECT)
	screen.visible = false
	screen.setup(core, accent)
	content.add_child(screen)
	screens[id] = screen


func show_screen(id: String) -> void:
	if current == "sync" and id != "sync":
		screens["sync"].leaving()  # never leave the upload page running in the background
	if current != "" and current != "game":
		previous = current
	current = id
	for s in screens:
		screens[s].visible = s == id
	for t in tab_buttons:
		tab_buttons[t].button_pressed = t == id
	if id != "game":
		screens[id].refresh()
	_update_hints(screens[id].hints)
	await get_tree().process_frame  # let new children enter the tree before focusing
	screens[id].focus_first()


func open_game(game: Dictionary) -> void:
	screens["game"].show_game(game)
	show_screen("game")


func go_back() -> void:
	if current == "game":
		show_screen(previous)
	elif current != "home":
		show_screen("home")


func _update_hints(hints: Array) -> void:
	for c in footer.get_children():
		c.queue_free()
	for pair in hints:
		var item := HBoxContainer.new()
		item.add_theme_constant_override("separation", 8)
		var key := PanelContainer.new()
		key.add_theme_stylebox_override("panel", Style.box(Style.TEXT, 12, 4))
		key.add_child(Style.label(" %s " % pair[0], 13, Style.BG, true))
		item.add_child(key)
		item.add_child(Style.label(str(pair[1]), 16, Style.TEXT_2))
		footer.add_child(item)
	var spacer := Control.new()
	spacer.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	footer.add_child(spacer)
	footer.add_child(Style.label("In game: hold Select + Start to quit", 16, Style.MUTED))


func _unhandled_input(event: InputEvent) -> void:
	if overlay != null and overlay.visible:
		return  # a game is running or a message is open
	if event.is_action_pressed("tab_next") or event.is_action_pressed("tab_prev"):
		var step := 1 if event.is_action_pressed("tab_next") else -1
		var idx := TABS.find(current)
		if idx == -1:
			idx = TABS.find(previous)
		show_screen(TABS[(idx + step + TABS.size()) % TABS.size()])
		get_viewport().set_input_as_handled()
	elif event.is_action_pressed("favorite") and current == "library":
		screens["library"].toggle_favorite_focused()
		get_viewport().set_input_as_handled()
	elif event.is_action_pressed("ui_cancel"):
		go_back()
		get_viewport().set_input_as_handled()
