extends HBoxContainer
## First-run setup, BIOS & firmware step: find the user's own BIOS dumps, offer
## PS3 / Vita firmware straight from Sony (only when a button is pressed).

const Style = preload("res://scripts/style.gd")

signal finished

var core: Node
var accent: Color
var hints: Array = [["A", "Select"], ["B", "Back"]]
var rows: VBoxContainer
var summary: Label
var first_button: Button
var switch_button: Button

const FIRMWARE := [["ps3", "PlayStation 3", ["ps3"]], ["psvita", "PlayStation Vita", ["psvita", "psvita-font"]]]


func setup(core_node: Node, accent_color: Color) -> void:
	core = core_node
	accent = accent_color
	add_theme_constant_override("separation", 40)

	var left := VBoxContainer.new()
	left.custom_minimum_size.x = 420
	left.add_theme_constant_override("separation", 16)
	add_child(left)
	left.add_child(Style.label("SETUP", 15, accent, true))
	left.add_child(Style.label("BIOS & firmware", 40, Style.TEXT, true))
	var intro := Style.label("Some consoles need files from the real console. Plug in a USB stick or SD card "
		+ "with the BIOS files you dumped, or copy them into ~/DeckPlay/bios. "
		+ "File names don't matter: DeckPlay recognises them.", 18, Style.TEXT_2)
	intro.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	intro.custom_minimum_size.x = 420
	left.add_child(intro)
	summary = Style.label("", 17, Style.TEXT)
	summary.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	summary.custom_minimum_size.x = 420
	left.add_child(summary)
	var actions := HBoxContainer.new()
	left.add_child(actions)
	first_button = Button.new()
	first_button.text = "Scan again"
	first_button.pressed.connect(scan)
	actions.add_child(first_button)
	var check := Button.new()
	check.text = "Check my install"
	check.pressed.connect(run_selftest)
	actions.add_child(check)
	var done := Style.primary_button("Done", accent)
	done.pressed.connect(func() -> void:
		core.mark_setup_done()
		finished.emit())
	actions.add_child(done)
	var note := Style.label("Downloads come straight from Sony's servers, only when you press the button. "
		+ "DeckPlay never includes or shares BIOS or firmware files.", 14, Style.MUTED)
	note.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	note.custom_minimum_size.x = 420
	left.add_child(note)

	rows = VBoxContainer.new()
	rows.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	rows.add_theme_constant_override("separation", 10)
	add_child(rows)


func refresh() -> void:
	scan()


var busy := false


func scan() -> void:
	if busy:
		return
	busy = true
	summary.text = "Checking your folders and drives…"
	for c in rows.get_children():
		c.queue_free()
	var st: Dictionary = core.status()
	var folders: Array = [st.get("bios", "")]
	folders.append_array(st.get("storage", []))
	var found := {}
	var missing := {}
	var checked := 0
	for f in folders:
		if str(f) == "":
			continue
		var r: Dictionary = await core.scan_bios(str(f))
		checked += int(r.get("scanned", 0))
		var fd: Dictionary = r.get("found", {})
		for s in fd:
			found[s] = fd[s]
		for m in r.get("missing_required", []):
			missing[m.get("system", "")] = m
	for s in found:
		missing.erase(s)
	summary.text = "Checked %d files · %d console%s ready" % [checked, found.size(), "" if found.size() == 1 else "s"]

	var fw: Dictionary = st.get("firmware", {})
	for entry in FIRMWARE:
		var ok := bool(fw.get(entry[0], false))
		_row(entry[1], "Firmware installed" if ok else "Firmware not installed yet", ok,
			"" if ok else "Download from Sony", entry[2])
	_switch_row()
	var ps2_ok := bool(st.get("ps2_bios", false))
	_row("PlayStation 2", "BIOS found" if ps2_ok else "Copy your PS2 BIOS (.bin) into ~/DeckPlay/bios/ps2", ps2_ok, "", [])
	for s in found:
		var files: Array = []
		for item in found[s]:
			files.append(str(item.get("file", "")))
		_row(Style.system_info(s)[1], "Found: " + ", ".join(files), true, "", [])
	for s in missing:
		_row(Style.system_info(s)[1], "Missing: needed to play these games", false, "", [])
	busy = false


func _switch_row() -> void:
	var sw: Dictionary = core.run_json(["switch", "status"])
	var installed := bool(sw.get("installed", false))
	var keys: Array = sw.get("keys", [])
	var detail := ""
	if not installed:
		detail = "Uses Ryujinx from Flathub (DeckPlay doesn't include it). Install it, then put your own prod.keys in ~/DeckPlay/bios/switch."
	elif keys.is_empty():
		detail = "Ryujinx installed. Copy prod.keys (and title.keys) from your own Switch into ~/DeckPlay/bios/switch."
	else:
		detail = "Ryujinx installed, keys found. Open Ryujinx once to install your Switch firmware (Tools → Install firmware)."
	var panel := PanelContainer.new()
	panel.add_theme_stylebox_override("panel", Style.box(Style.SURFACE, 14, 14))
	rows.add_child(panel)
	var h := HBoxContainer.new()
	panel.add_child(h)
	var ok := installed and not keys.is_empty()
	h.add_child(Style.label("✓" if ok else "!", 22, Style.OK if ok else Style.WARN, true))
	var text := VBoxContainer.new()
	text.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	text.add_theme_constant_override("separation", 2)
	h.add_child(text)
	text.add_child(Style.label("Nintendo Switch", 18, Style.TEXT, true))
	var d := Style.label(detail, 15, Style.MUTED)
	d.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	text.add_child(d)
	var b := Style.primary_button("Open Ryujinx" if installed else "Install (Flathub)", accent)
	b.add_theme_font_size_override("font_size", 16)
	b.pressed.connect(func() -> void:
		if installed:
			core.run_json(["switch", "open"])
			return
		b.disabled = true
		d.text = "Installing Ryujinx from Flathub… this can take a few minutes."
		var r: Dictionary = await core.run_json_async(["switch", "install", "--yes"])
		b.disabled = false
		if r.get("ok", false):
			scan()
		else:
			d.text = "Install failed: " + str(r.get("error", "unknown error")))
	h.add_child(b)
	switch_button = b


func _row(title: String, detail: String, ok: bool, action: String, targets: Array) -> void:
	var panel := PanelContainer.new()
	panel.add_theme_stylebox_override("panel", Style.box(Style.SURFACE, 14, 14))
	rows.add_child(panel)
	var h := HBoxContainer.new()
	panel.add_child(h)
	h.add_child(Style.label("✓" if ok else "!", 22, Style.OK if ok else Style.WARN, true))
	var text := VBoxContainer.new()
	text.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	text.add_theme_constant_override("separation", 2)
	h.add_child(text)
	text.add_child(Style.label(title, 18, Style.TEXT, true))
	var d := Style.label(detail, 15, Style.MUTED)
	d.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	text.add_child(d)
	if action != "":
		var b := Style.primary_button(action, accent)
		b.add_theme_font_size_override("font_size", 16)
		b.pressed.connect(func() -> void: _download(targets, d, b))
		h.add_child(b)


func _download(targets: Array, detail: Label, button: Button) -> void:
	button.disabled = true
	detail.text = "Downloading from Sony…"
	await get_tree().process_frame
	for t in targets:
		var r: Dictionary = await core.download_firmware(str(t))
		if not r.get("ok", false):
			detail.text = "Download failed: " + str(r.get("error", "unknown error"))
			button.disabled = false
			return
	scan()


func run_selftest() -> void:
	if busy:
		return
	busy = true
	summary.text = "Checking emulators… (about 10 seconds)"
	for c in rows.get_children():
		c.queue_free()
	var r: Dictionary = await core.selftest()
	var checks: Array = r.get("checks", [])
	for c in checks:
		_row(str(c.get("name", "")), str(c.get("detail", "")), bool(c.get("ok", false)), "", [])
	if checks.is_empty():
		_row("Install check", str(r.get("error", "No answer")), false, "", [])
	summary.text = "Everything works." if r.get("ok", false) else "Something isn't working: see the list. Reinstalling DeckPlay usually fixes it."
	busy = false


func focus_first() -> void:
	first_button.grab_focus()
