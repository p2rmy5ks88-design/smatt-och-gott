extends HBoxContainer
## "Add & sync": Wi-Fi transfer, import from USB / SD card, cloud saves.

const Style = preload("res://scripts/style.gd")

signal message(title: String, text: String)

var core: Node
var accent: Color
var hints: Array = [["A", "Select"], ["B", "Back"], ["L1/R1", "Switch tab"]]
var root_dir := ""
var wifi_button: Button
var wifi_label: Label
var qr_rect: TextureRect
var usb_box: VBoxContainer
var cloud_label: Label
var cloud_box: HBoxContainer
var first_button: Button
var busy := false


func setup(core_node: Node, accent_color: Color) -> void:
	core = core_node
	accent = accent_color
	add_theme_constant_override("separation", 24)
	var wifi := _card("Send from phone or PC", "Same Wi-Fi network. Open the address below in a browser and pick the console.")
	wifi_label = Style.label("", 22, accent, true)
	wifi_label.autowrap_mode = TextServer.AUTOWRAP_ARBITRARY
	wifi.add_child(wifi_label)
	qr_rect = TextureRect.new()
	qr_rect.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
	qr_rect.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
	qr_rect.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	qr_rect.custom_minimum_size = Vector2(0, 0)
	wifi.add_child(qr_rect)
	wifi_button = Button.new()
	wifi_button.text = "Start Wi-Fi transfer"
	wifi_button.pressed.connect(toggle_wifi)
	wifi.add_child(wifi_button)
	first_button = wifi_button

	var usb := _card("Import from USB or SD card", "Games are sorted into the right console by file type. Nothing is overwritten.")
	usb_box = VBoxContainer.new()
	usb.add_child(usb_box)

	var cl := _card("Cloud saves", "Your saves and save states, synced with your own cloud account. A backup is made before every sync.")
	cloud_label = Style.label("", 17, Style.TEXT_2)
	cloud_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	cl.add_child(cloud_label)
	cloud_box = HBoxContainer.new()
	cloud_box.add_theme_constant_override("separation", 10)
	cl.add_child(cloud_box)


func _card(title: String, text: String) -> VBoxContainer:
	var panel := PanelContainer.new()
	panel.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	panel.size_flags_vertical = Control.SIZE_SHRINK_BEGIN
	panel.add_theme_stylebox_override("panel", Style.box(Style.SURFACE, 16, 22))
	add_child(panel)
	var col := VBoxContainer.new()
	col.add_theme_constant_override("separation", 14)
	panel.add_child(col)
	col.add_child(Style.label(title, 22, Style.TEXT, true))
	var l := Style.label(text, 16, Style.MUTED)
	l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	col.add_child(l)
	return col


func refresh() -> void:
	var st: Dictionary = core.status()
	root_dir = str(st.get("root", ""))
	for c in usb_box.get_children():
		c.queue_free()
	var drives: Array = st.get("storage", [])
	if drives.is_empty():
		usb_box.add_child(Style.label("No USB stick or SD card found. Plug one in, then switch tabs to check again.", 16, Style.TEXT_2))
	for d in drives:
		var b := Button.new()
		b.text = "Import from " + str(d).get_file()
		b.pressed.connect(func() -> void: import_from(str(d)))
		usb_box.add_child(b)
	refresh_cloud()


func refresh_cloud() -> void:
	for c in cloud_box.get_children():
		c.queue_free()
	var r: Dictionary = await core.cloud(["status"])
	if r.get("connected", false):
		var last = r.get("last_sync")
		cloud_label.text = "Connected to %s. %s" % [str(r.get("providers", {}).get(r.get("provider", ""), r.get("provider", ""))),
			"Last sync: " + Time.get_datetime_string_from_unix_time(int(last), true) if last != null else "Not synced yet."]
		_cloud_button("Sync now", ["sync"], true)
		_cloud_button("Disconnect", ["disconnect"], false)
	else:
		cloud_label.text = "Not connected. Signing in opens a browser: easiest in Desktop Mode."
		_cloud_button("Google Drive", ["connect", "gdrive"], true)
		_cloud_button("Dropbox", ["connect", "dropbox"], false)


func _cloud_button(text: String, args: Array, primary: bool) -> void:
	var b: Button = Style.primary_button(text, accent) if primary else Button.new()
	if not primary:
		b.text = text
	b.add_theme_font_size_override("font_size", 17)
	b.pressed.connect(func() -> void: cloud_action(args))
	cloud_box.add_child(b)


func cloud_action(args: Array) -> void:
	if busy:
		return
	busy = true
	cloud_label.text = "Working… (sign in in the browser if it opened)" if args[0] == "connect" else "Working…"
	var r: Dictionary = await core.cloud(args)
	busy = false
	if not r.get("ok", false):
		message.emit("Cloud saves", str(r.get("error", "Something went wrong")))
	elif args[0] == "sync":
		message.emit("Saves synced", "Your saves are up to date on this Deck and in the cloud.")
	refresh_cloud()


func toggle_wifi() -> void:
	if core.transfer_running:
		core.stop_transfer(root_dir)
		wifi_label.text = ""
		qr_rect.texture = null
		qr_rect.custom_minimum_size = Vector2(0, 0)
		wifi_button.text = "Start Wi-Fi transfer"
		return
	wifi_button.disabled = true
	var info: Dictionary = await core.start_transfer(root_dir)
	wifi_button.disabled = false
	var url := str(info.get("url", ""))
	if url == "":
		message.emit("Wi-Fi transfer", "The transfer page didn't start. Run Check my install under BIOS & firmware.")
		return
	wifi_label.text = url
	qr_rect.texture = Style.qr_texture(info.get("qr", []))
	qr_rect.custom_minimum_size = Vector2(220, 220) if qr_rect.texture != null else Vector2(0, 0)
	wifi_button.text = "Stop Wi-Fi transfer"


func import_from(path: String) -> void:
	if busy:
		return
	busy = true
	message.emit("Importing…", "Copying games from " + path.get_file() + ". This can take a while for big games.")
	var r: Dictionary = await core.import_from(path)
	busy = false
	if not r.get("ok", false):
		message.emit("Import failed", str(r.get("error", "Unknown problem")))
		return
	var text := "%d game%s copied." % [int(r.get("copied", 0)), "" if int(r.get("copied", 0)) == 1 else "s"]
	if int(r.get("already_there", 0)) > 0:
		text += " %d were already in DeckPlay." % int(r.get("already_there", 0))
	var skipped: Array = r.get("skipped_ambiguous", [])
	if not skipped.is_empty():
		text += "\n\nNot sure which console these are for, so they weren't copied:\n" + "\n".join(skipped.slice(0, 5))
	core.refresh_library()
	message.emit("Import done", text)


func leaving() -> void:
	if core.transfer_running:
		toggle_wifi()


func focus_first() -> void:
	first_button.grab_focus()
