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

	print("Library")
	main._unhandled_input(action("tab_next"))
	await frames()
	check(main.current == "library", "R1 switches to Library")
	var lib = main.screens["library"]
	check(lib.tiles.size() == 5, "all 5 games shown (got %d)" % lib.tiles.size())
	check(lib.tiles[0].has_focus(), "first game tile has focus")
	lib.set_filter("nes")
	check(lib.tiles.size() == 2, "NES filter shows 2 games (got %d)" % lib.tiles.size())
	check(lib.system_buttons.size() == 5, "sidebar lists All + 4 consoles")
	lib.set_filter("")

	print("Game page")
	lib.tiles[0].pressed.emit()
	await frames()
	check(main.current == "game", "choosing a tile opens the game page")
	var game = main.screens["game"]
	check(game.play_button.has_focus(), "Play has focus on the game page")
	var started: bool = game.start(false)
	check(started and last_call(main)[0] == "launch", "Play launches through the core")
	main.core.fake_overrides["launch"] = {"ok": false, "problems": ["PS3 firmware isn't installed."]}
	started = game.start(false)
	await frames()
	check(not started, "a game with problems doesn't start")
	check(game.problems_box.get_child_count() == 2, "the problem is shown in plain words")
	main.core.fake_overrides.erase("launch")
	main._unhandled_input(action("ui_cancel"))
	await frames()
	check(main.current == "library", "B goes back to where you came from")

	print("Setup")
	main._unhandled_input(action("tab_next"))
	await frames()
	check(main.current == "setup", "R1 again reaches BIOS & firmware")
	var setup = main.screens["setup"]
	await frames()
	check(setup.rows.get_child_count() == 4, "PS3, Vita, found PSX and missing Sega CD rows (got %d)" % setup.rows.get_child_count())
	check(setup.summary.text.begins_with("Checked 1204 files"), "summary counts both folders (%s)" % setup.summary.text)
	var calls_before: int = main.core.calls.size()
	var ps3_button: Button = setup.rows.get_child(0).get_child(0).get_child(2)
	ps3_button.pressed.emit()
	await frames(3)
	var downloads: Array = main.core.calls.slice(calls_before).filter(func(c): return c[0] == "firmware-download")
	check(downloads.size() == 1 and downloads[0][1] == "ps3", "Download from Sony asks the core for PS3 firmware")

	print("Empty library")
	main.core.library = {"games": [], "recent": [], "systems": {}}
	main.show_screen("home")
	await frames()
	check(home.play_button != null and home.play_button.text == "Check again", "empty library explains where games go")

	print("\n%d checks, %d failed" % [checks, failures])
	quit(1 if failures > 0 else 0)
