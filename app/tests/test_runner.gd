extends SceneTree
## Headless UI tests: godot --headless --path app -s res://tests/test_runner.gd
## Uses canned core answers from tests/fake, so no emulators or games are needed.

var failures := 0
var checks := 0


func _initialize() -> void:
	OS.set_environment("DECKPLAY_UI_FAKE", ProjectSettings.globalize_path("res://tests/fake"))
	run()


func check(ok: bool, what: String) -> void:
	checks += 1
	if ok:
		print("  ok   ", what)
	else:
		failures += 1
		printerr("  FAIL ", what)


func frames(n: int = 2) -> void:
	for i in n:
		await process_frame


func action(name: String) -> InputEventAction:
	var e := InputEventAction.new()
	e.action = name
	e.pressed = true
	return e


func last_call(main: Node) -> Array:
	var calls: Array = main.core.calls
	return calls[calls.size() - 1] if not calls.is_empty() else []


func run() -> void:
	var main: Control = load("res://scenes/main.tscn").instantiate()
	root.add_child(main)
	await frames(3)

	print("Home")
	check(main.current == "home", "starts on Home when setup is done")
	var home = main.screens["home"]
	check(home.play_button != null and home.play_button.has_focus(), "Play button has controller focus")
	check(home.first_tile != null, "recently played row shows tiles")
	check(home.steam_hint != null and home.steam_hint.text.begins_with("2 new games"), "Home reminds about games not in Steam yet")

	print("Library")
	main._unhandled_input(action("tab_next"))
	await frames()
	check(main.current == "library", "R1 switches to Library")
	var lib = main.screens["library"]
	check(lib.tiles.size() == 5, "all 5 games shown (got %d)" % lib.tiles.size())
	check(lib.tiles[0].has_focus(), "first game tile has focus")
	lib.set_filter("nes")
	check(lib.tiles.size() == 2, "NES filter shows 2 games (got %d)" % lib.tiles.size())
	check(lib.system_buttons.size() == 6, "sidebar lists All, Favorites + 4 consoles")
	lib.set_filter("")
	var with_cover: Dictionary = main.core.library["games"][0]
	with_cover["cover"] = ProjectSettings.globalize_path("res://tests/fake/art/cover.png")
	lib.refresh()
	await frames(2)
	var tex_found := false
	for n in lib.tiles[0].find_children("*", "TextureRect", true, false):
		tex_found = tex_found or n.texture != null
	check(tex_found, "a game with cover art shows it on its tile")
	with_cover.erase("cover")
	lib.refresh()
	await frames(2)
	main.core.fake_overrides["steam-sync"] = {"ok": false, "error": "Steam is running. Switch to Desktop Mode, exit Steam"}
	lib.sync_steam()
	await frames(3)
	check(main.overlay.visible and main.overlay_title.text == "Couldn't add to Steam", "Steam sync explains when Steam must be closed")
	main.overlay_button.pressed.emit()
	main.core.fake_overrides["steam-sync"] = {"ok": true, "accounts": [{"account": "1", "total_deckplay": 5}]}
	lib.sync_steam()
	await frames(3)
	check(main.overlay_text.text.begins_with("5 games"), "Steam sync reports how many games were added")
	main.overlay_button.pressed.emit()
	await frames()

	print("Game page")
	lib.tiles[0].pressed.emit()
	await frames()
	check(main.current == "game", "choosing a tile opens the game page")
	var game = main.screens["game"]
	check(game.play_button.has_focus(), "Play has focus on the game page")
	var started: bool = game.start(false)
	check(started and last_call(main)[0] == "launch", "Play launches through the core")
	check(main.overlay.visible and main.overlay_title.text == "Playing", "Playing screen shows while the game runs")
	await frames(3)
	check(not main.overlay.visible, "DeckPlay comes back when the game closes")
	check(game.play_button.has_focus(), "focus returns to Play after the game")

	main.core.fake_game_result = {"exit_code": 1, "output": "core crashed: bad ROM"}
	game.start(false)
	await frames(3)
	check(main.overlay.visible and main.overlay_title.text == "The game closed with an error", "a crash is explained")
	check(main.overlay_text.text.contains("bad ROM"), "the error details are shown")
	main._unhandled_input(action("tab_next"))
	check(main.current == "game", "tabs are blocked while a message is open")
	main.overlay_button.pressed.emit()
	await frames()
	check(not main.overlay.visible, "OK closes the message")
	main.core.fake_game_result = {"exit_code": 0, "output": ""}
	check(game.join_field != null, "NES games offer online play")
	check(game.setting_buttons.size() == 4 and game.setting_buttons["aspect"].text == "Shape: 4:3", "per-game picture settings show the preset")
	game.setting_buttons["aspect"].pressed.emit()
	check(last_call(main) == ["game-settings", main.screens["game"].game["path"], "aspect", "16:9"] and game.setting_buttons["aspect"].text == "Shape: 16:9", "pressing a setting switches to the next value and saves it")
	game.setting_buttons["smooth"].pressed.emit()
	check(last_call(main)[3] == "on", "on/off settings are saved as on/off")
	var state_buttons: Array = game.find_children("*", "Button", true, false).filter(func(b): return b.text.begins_with("Slot 3"))
	check(state_buttons.size() == 1, "save states are listed on the game page")
	state_buttons[0].pressed.emit()
	await frames(3)
	check(main.core.calls.any(func(c): return c[0] == "launch" and "--state" in c and "3" in c), "Load starts the game from that slot")
	game.join_field.text = "192.168.1.20"
	game.start(false, ["--join", "192.168.1.20"])
	await frames(3)
	check(main.core.calls.any(func(c): return c.size() > 3 and c[0] == "launch" and "--join" in c), "Join passes the friend's address")

	main.core.fake_overrides["launch"] = {"ok": false, "problems": ["PS3 firmware isn't installed."]}
	started = game.start(false)
	await frames()
	check(not started, "a game with problems doesn't start")
	check(game.problems_box.get_child_count() == 2, "the problem is shown in plain words")
	main.core.fake_overrides.erase("launch")
	main._unhandled_input(action("ui_cancel"))
	await frames()
	check(main.current == "library", "B goes back to where you came from")

	print("Add & sync")
	main._unhandled_input(action("tab_next"))
	await frames(3)
	check(main.current == "sync", "R1 reaches Add & sync")
	var sync = main.screens["sync"]
	check(sync.wifi_button.has_focus(), "Wi-Fi transfer button has focus")
	await sync.toggle_wifi()
	check(sync.wifi_label.text.begins_with("http://") and main.core.transfer_running, "Wi-Fi transfer shows the address to open")
	check(sync.qr_rect.texture != null and sync.qr_rect.texture.get_width() == (7 + 8) * 6, "a QR code is shown for the address")
	check(sync.usb_box.get_child_count() == 1, "the USB stick is offered for import")
	sync.usb_box.get_child(0).pressed.emit()
	await frames(4)
	check(main.overlay_title.text == "Import done" and main.overlay_text.text.contains("mixed.chd"), "import reports copied and skipped games")
	main.overlay_button.pressed.emit()
	check(sync.cloud_box.get_child_count() == 2, "Google Drive and Dropbox offered when not connected")
	main.core.fake_overrides["cloud"] = {"ok": false, "error": "Couldn't connect to Google Drive: cancelled"}
	await sync.cloud_action(["connect", "gdrive"])
	check(main.overlay.visible and main.overlay_text.text.contains("cancelled"), "a failed sign-in is explained")
	main.overlay_button.pressed.emit()
	main.core.fake_overrides.erase("cloud")

	print("Setup")
	main._unhandled_input(action("tab_next"))
	await frames()
	check(main.current == "setup", "R1 again reaches BIOS & firmware")
	check(not main.core.transfer_running, "leaving the tab stops the Wi-Fi transfer")
	var setup = main.screens["setup"]
	await frames()
	check(setup.rows.get_child_count() == 6, "PS3, Vita, Switch, PS2, found PSX and missing Sega CD rows (got %d)" % setup.rows.get_child_count())
	check(setup.switch_button != null and setup.switch_button.text == "Install (Flathub)", "Switch offers installing Ryujinx from Flathub")
	check(setup.summary.text.begins_with("Checked 1204 files"), "summary counts both folders (%s)" % setup.summary.text)
	await frames(3)
	var calls_before: int = main.core.calls.size()
	var ps3_button: Button = setup.rows.get_child(0).get_child(0).get_child(2)
	ps3_button.pressed.emit()
	await frames(3)
	var downloads: Array = main.core.calls.slice(calls_before).filter(func(c): return c[0] == "firmware-download")
	check(downloads.size() == 1 and downloads[0][1] == "ps3", "Download from Sony asks the core for PS3 firmware")

	main.core.fake_overrides["selftest"] = {"ok": true, "checks": [
		{"name": "retroarch installed", "ok": true, "detail": "/app/bin/retroarch"},
		{"name": "RPCS3 starts", "ok": true, "detail": "RPCS3 v0.0.43"}]}
	for i in 50:
		if not setup.busy:
			break
		await frames(1)
	setup.run_selftest()
	await frames(4)
	check(setup.rows.get_child_count() == 2 and setup.summary.text == "Everything works.", "Check my install shows each result")

	print("Settings")
	main._unhandled_input(action("tab_next"))
	await frames(3)
	check(main.current == "settings", "R1 reaches Settings")
	var settings = main.screens["settings"]
	check(settings.network_toggle.has_focus() and not settings.network_toggle.button_pressed, "Decky in-game buttons start off and have focus")
	settings.network_toggle.button_pressed = true
	check(last_call(main) == ["settings", "retroarch_network_commands", "on"], "turning it on saves the setting")
	check(settings.backups_box.get_child_count() == 2, "backups listed with Restore buttons")
	settings.ra_user.text = "DeckFan"
	settings.ra_pass.text = "secret"
	main.core.fake_overrides["achievements"] = {"ok": true, "username": "DeckFan"}
	await settings.sign_in()
	check(main.overlay_text.text.contains("Signed in as DeckFan"), "RetroAchievements sign-in works")
	check(not main.core.calls.any(func(c): return "secret" in c), "the password never appears in a command")
	check(OS.get_environment("DECKPLAY_RA_PASSWORD") == "", "the password is cleared afterwards")
	main.overlay_button.pressed.emit()
	main.core.fake_overrides.erase("achievements")
	await frames(2)
	await settings.show_versions()
	check(main.overlay.visible and main.overlay_text.text.contains("single file"), "rollback explains when it isn't available")
	main.overlay_button.pressed.emit()
	main._unhandled_input(action("tab_next"))
	await frames(2)
	check(main.current == "home", "R1 wraps around to Home")

	print("Favorites and search")
	main.show_screen("library")
	await frames(3)
	var lib2 = main.screens["library"]
	lib2.search.text = "pocket"
	lib2.search.text_changed.emit("pocket")
	check(lib2.tiles.size() == 1, "search finds Pocket Quest (got %d)" % lib2.tiles.size())
	lib2.search.text = ""
	lib2.search.text_changed.emit("")
	check(lib2.system_buttons.has("*"), "Favorites filter exists")
	await frames(2)
	lib2.tiles[0].grab_focus()
	main._unhandled_input(action("favorite"))
	await frames(2)
	check(main.core.calls.any(func(c): return c[0] == "favorite" and c[2] == "on"), "Y marks the focused game as favorite")

	print("Empty library")
	main.core.library = {"games": [], "recent": [], "systems": {}}
	main.show_screen("home")
	await frames()
	check(home.play_button != null and home.play_button.text == "Check again", "empty library explains where games go")

	print("Core service missing")
	var empty := DirAccess.create_temp("deckplay-empty")
	OS.set_environment("DECKPLAY_UI_FAKE", empty.get_current_dir())
	var broken: Control = load("res://scenes/main.tscn").instantiate()
	root.add_child(broken)
	await frames(3)
	check(broken.overlay.visible and broken.overlay_title.text.begins_with("DeckPlay couldn't start"), "a missing core gives a clear message, not a crash")
	check(broken.overlay_button.has_focus(), "the message can be dismissed with the controller")

	print("\n%d checks, %d failed" % [checks, failures])
	quit(1 if failures > 0 else 0)
