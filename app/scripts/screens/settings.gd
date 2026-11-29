extends ScrollContainer
## Settings: Decky in-game buttons, hotkeys, backups, Steam, versions, about.

const Style = preload("res://scripts/style.gd")

signal message(title: String, text: String)

var core: Node
var accent: Color
var hints: Array = [["A", "Select"], ["B", "Back"], ["L1/R1", "Switch tab"]]
var col: VBoxContainer
var network_toggle: CheckButton
var backups_box: VBoxContainer
var first_control: Control
var ra_user: LineEdit
var ra_pass: LineEdit
var ra_hardcore: CheckButton
var art_key: LineEdit


func setup(core_node: Node, accent_color: Color) -> void:
	core = core_node
	accent = accent_color
	follow_focus = true
	horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	var pad := MarginContainer.new()
	pad.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	for side in ["left", "top", "right", "bottom"]:
		pad.add_theme_constant_override("margin_" + side, 10)
	add_child(pad)
	col = VBoxContainer.new()
	col.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	col.add_theme_constant_override("separation", 18)
	pad.add_child(col)


func _section(title: String, text: String = "") -> VBoxContainer:
	var panel := PanelContainer.new()
	panel.add_theme_stylebox_override("panel", Style.box(Style.SURFACE, 16, 20))
	col.add_child(panel)
	var box := VBoxContainer.new()
	box.add_theme_constant_override("separation", 10)
	panel.add_child(box)
	box.add_child(Style.label(title, 21, Style.TEXT, true))
	if text != "":
		var l := Style.label(text, 16, Style.MUTED)
		l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		box.add_child(l)
	return box


func _button(parent: Control, text: String, action: Callable) -> Button:
	var b := Button.new()
	b.text = text
	b.size_flags_horizontal = Control.SIZE_SHRINK_BEGIN
	b.pressed.connect(action)
	parent.add_child(b)
	return b


func refresh() -> void:
	for c in col.get_children():
		c.queue_free()
	var values: Dictionary = core.run_json(["settings"]).get("settings", {})

	var decky := _section("Decky panel", "Lets the DeckPlay panel in the Quick Access menu (•••) save, load and quit RetroArch games. "
		+ "When on, RetroArch also accepts these commands from other devices on your Wi-Fi.")
	network_toggle = CheckButton.new()
	network_toggle.button_pressed = bool(values.get("retroarch_network_commands", false))
	network_toggle.text = "In-game buttons in the Decky panel:  " + ("On" if network_toggle.button_pressed else "Off")
	network_toggle.toggled.connect(func(on: bool) -> void:
		network_toggle.text = "In-game buttons in the Decky panel:  " + ("On" if on else "Off")
		var r: Dictionary = core.run_json(["settings", "retroarch_network_commands", "on" if on else "off"])
		if not r.get("ok", false):
			message.emit("Settings", str(r.get("error", "Couldn't change the setting"))))
	decky.add_child(network_toggle)
	first_control = network_toggle

	var ra := _section("RetroAchievements", "Sign in once: achievements work in RetroArch consoles and PS2. "
		+ "Your password is only sent to retroachievements.org, never stored.")
	var acc: Dictionary = core.run_json(["achievements", "status"])
	if acc.get("signed_in", false):
		ra.add_child(Style.label("Signed in as " + str(acc.get("username", "")), 17, Style.OK, true))
		_button(ra, "Sign out", func() -> void:
			core.run_json(["achievements", "logout"])
			refresh()
			focus_first())
	else:
		ra_user = _field(ra, "Username", false)
		ra_pass = _field(ra, "Password", true)
		ra_hardcore = CheckButton.new()
		ra_hardcore.text = "Hardcore mode (no save states, more points):  Off"
		ra_hardcore.toggled.connect(func(on: bool) -> void:
			ra_hardcore.text = "Hardcore mode (no save states, more points):  " + ("On" if on else "Off"))
		ra.add_child(ra_hardcore)
		_button(ra, "Sign in", sign_in)

	var art := _section("Cover art", "Covers come from SteamGridDB. Create a free account at steamgriddb.com, "
		+ "then Preferences → API → copy your key here. Covers also show in Steam after \"Add to Steam\".")
	art_key = _field(art, "SteamGridDB API key", true)
	art_key.text = str(values.get("steamgriddb_key", ""))
	_button(art, "Get cover art", get_covers)

	var pre := _section("Community presets", "Recommended picture settings per console and game, shared by DeckPlay users "
		+ "on GitHub. Your own choices on a game page always win.")
	_button(pre, "Update presets", func() -> void:
		var r: Dictionary = await core.run_json_async(["presets"])
		message.emit("Community presets", "%d presets ready." % int(r.get("presets", 0)) if r.get("ok", false) else str(r.get("error", ""))))

	var keys := _section("Hotkeys", "Hold Select and press:")
	for line in core.hotkeys():
		keys.add_child(Style.label(str(line), 17, Style.TEXT_2))

	var backups := _section("Save backups", "Made automatically before updates, cloud syncs and rollbacks. The newest 5 are kept. Restoring first backs up what you have now.")
	_button(backups, "Back up now", backup_now)
	backups_box = VBoxContainer.new()
	backups.add_child(backups_box)
	_list_backups()

	var steam := _section("Steam library", "Games added with \"Add to Steam library\" can be removed again here. Steam must be closed (Desktop Mode → Steam → Exit).")
	_button(steam, "Remove DeckPlay games from Steam", func() -> void:
		var r: Dictionary = await core.run_json_async(["steam-sync", "--remove"])
		message.emit("Steam library", "DeckPlay games removed. Start Steam again." if r.get("ok", false) else str(r.get("error", ""))))

	var versions := _section("DeckPlay version", "If an update breaks something, go back to an earlier version. Your saves are backed up first.")
	_button(versions, "Show earlier versions", show_versions)

	var about := _section("About", "DeckPlay is free software (GPL-3.0). Every bundled emulator keeps its own license; "
		+ "two cores (Snes9x, Genesis Plus GX) allow non-commercial use only, so DeckPlay is always free. "
		+ "DeckPlay includes no games, BIOS files, firmware or keys.")
	about.add_child(Style.label("Licenses: docs/LICENSES.md in the DeckPlay repository", 15, Style.MUTED))


func _field(parent: Control, placeholder: String, secret: bool) -> LineEdit:
	var f := LineEdit.new()
	f.placeholder_text = placeholder + "  (Steam + X for keyboard)"
	f.secret = secret
	f.custom_minimum_size.x = 420
	f.size_flags_horizontal = Control.SIZE_SHRINK_BEGIN
	f.add_theme_stylebox_override("normal", Style.box(Style.RAISED, 12, 12))
	f.add_theme_stylebox_override("focus", Style.focus_ring(accent, 14))
	parent.add_child(f)
	return f


func get_covers() -> void:
	var key := art_key.text.strip_edges()
	if key == "":
		message.emit("Cover art", "Paste your SteamGridDB API key first.")
		return
	core.run_json(["settings", "steamgriddb_key", key])
	message.emit("Cover art", "Downloading covers… this can take a minute for a big library.")
	var r: Dictionary = await core.run_json_async(["artwork"])
	if r.get("ok", false):
		core.refresh_library()
		message.emit("Cover art", "%d cover%s downloaded." % [int(r.get("downloaded", 0)), "" if int(r.get("downloaded", 0)) == 1 else "s"])
	else:
		message.emit("Cover art", str(r.get("error", "Something went wrong")))


func sign_in() -> void:
	var user := ra_user.text.strip_edges()
	if user == "" or ra_pass.text == "":
		message.emit("RetroAchievements", "Enter your username and password.")
		return
	var r: Dictionary = await core.achievements_login(user, ra_pass.text, ra_hardcore.button_pressed)
	ra_pass.text = ""
	if r.get("ok", false):
		message.emit("RetroAchievements", "Signed in as %s. Achievements are on." % str(r.get("username", user)))
		refresh()
	else:
		message.emit("RetroAchievements", str(r.get("error", "Sign-in failed")))


func _list_backups() -> void:
	for c in backups_box.get_children():
		c.queue_free()
	var list: Array = core.run_json(["backup", "--list"]).get("backups", [])
	if list.is_empty():
		backups_box.add_child(Style.label("No backups yet.", 16, Style.TEXT_2))
	for i in range(list.size() - 1, -1, -1):
		var name := str(list[i])
		var row := HBoxContainer.new()
		backups_box.add_child(row)
		var l := Style.label(name.trim_prefix("deckplay-").trim_suffix(".tar.gz"), 16, Style.TEXT_2)
		l.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		row.add_child(l)
		_button(row, "Restore", func() -> void:
			var r: Dictionary = await core.run_json_async(["restore", name])
			message.emit("Restore", "Saves restored." if r.get("restored") else str(r.get("error", "Restore failed")))
			_list_backups())


func backup_now() -> void:
	var r: Dictionary = await core.run_json_async(["backup"])
	message.emit("Backup", "Saved." if r.get("backup") else "Nothing to back up yet.")
	_list_backups()


func show_versions() -> void:
	var r: Dictionary = await core.run_json_async(["versions"])
	if not r.get("ok", false):
		message.emit("Earlier versions", str(r.get("error", "Not available")))
		return
	var lines: Array = []
	for v in r.get("versions", []).slice(0, 5):
		lines.append("%s  %s" % [str(v.get("date", "")), str(v.get("subject", ""))])
	message.emit("Earlier versions", "\n".join(lines) + "\n\nTo go back, run in Desktop Mode:\nflatpak run --command=deckplay-core "
		+ "io.github.p2rmy5ks88_design.DeckPlay rollback <version> --yes")


func focus_first() -> void:
	if first_control != null and is_instance_valid(first_control):
		first_control.grab_focus()
