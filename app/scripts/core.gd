extends Node
## Bridge to the deckplay-core service. The UI never reads or writes game files itself:
## it asks the core (`deckplay-core --json ...`) and shows the answer.
##
## DECKPLAY_CORE   = command to run (default "deckplay-core", on PATH inside the Flatpak)
## DECKPLAY_UI_FAKE = folder of canned JSON answers, for tests and design work

signal library_changed

var core_cmd := "deckplay-core"
var fake_dir := ""
var library: Dictionary = {"games": [], "recent": [], "systems": {}}
var calls: Array = []  # every command the UI ran, newest last (tests read this)
var fake_overrides: Dictionary = {}  # tests: command name -> answer, checked before fake files


func _init() -> void:
	var env_cmd := OS.get_environment("DECKPLAY_CORE")
	if env_cmd != "":
		core_cmd = env_cmd
	fake_dir = OS.get_environment("DECKPLAY_UI_FAKE")


func is_fake() -> bool:
	return fake_dir != ""


func run_json(args: Array) -> Dictionary:
	calls.append(args.duplicate())
	if is_fake():
		return _fake(args)
	var output: Array = []
	var full: Array = ["--json"]
	full.append_array(args)
	var code := OS.execute(core_cmd, PackedStringArray(full), output, false)
	var text := "" if output.is_empty() else str(output[0])
	var parsed = JSON.parse_string(text)
	if typeof(parsed) != TYPE_DICTIONARY:
		return {"ok": false, "error": "DeckPlay's core service didn't answer (exit %d)" % code}
	parsed["exit_code"] = code
	return parsed


func _fake(args: Array) -> Dictionary:
	if fake_overrides.has(str(args[0])):
		return fake_overrides[str(args[0])]
	var path := fake_dir.path_join(str(args[0]) + ".json")
	if not FileAccess.file_exists(path):
		return {"ok": true}
	var parsed = JSON.parse_string(FileAccess.get_file_as_string(path))
	if typeof(parsed) == TYPE_DICTIONARY:
		return parsed
	return {"ok": false, "error": "bad fake data in " + path}


## Same as run_json, on a worker thread so the screen never freezes (scans, downloads).
func run_json_async(args: Array) -> Dictionary:
	if is_fake():
		await get_tree().process_frame
		return run_json(args)
	calls.append(args.duplicate())
	var thread := Thread.new()
	thread.start(_execute.bind(args))
	while thread.is_alive():
		await get_tree().process_frame
	return thread.wait_to_finish()


func _execute(args: Array) -> Dictionary:
	var output: Array = []
	var full: Array = ["--json"]
	full.append_array(args)
	var code := OS.execute(core_cmd, PackedStringArray(full), output, false)
	var parsed = JSON.parse_string("" if output.is_empty() else str(output[0]))
	if typeof(parsed) != TYPE_DICTIONARY:
		return {"ok": false, "error": "DeckPlay's core service didn't answer (exit %d)" % code}
	parsed["exit_code"] = code
	return parsed


## Is the core service there and answering? Shown as a clear message if not.
func health() -> Dictionary:
	var st := run_json(["status"])
	if st.has("error") or not st.has("root"):
		return {"ok": false, "error": str(st.get("error", "No answer from deckplay-core"))}
	return {"ok": true}


func refresh_library() -> void:
	var data := run_json(["library"])
	if data.has("games"):
		library = data
	library_changed.emit()


func status() -> Dictionary:
	return run_json(["status"])


func hotkeys() -> Array:
	var data := run_json(["hotkeys"])
	return data.get("hotkeys", [])


## Check a game can start; returns [] when fine, else plain-language problems.
func launch_problems(path: String, safe: bool = false, extra: Array = []) -> Array:
	var args: Array = ["launch", path, "--dry-run"]
	if safe:
		args.append("--safe")
	args.append_array(extra)
	var plan := run_json(args)
	if plan.get("ok", false):
		return []
	if plan.has("problems"):
		return plan["problems"]
	return [str(plan.get("error", "Unknown problem"))]


signal game_started(path: String)
signal game_finished(result: Dictionary)

var game_running := false
var fake_game_result: Dictionary = {"exit_code": 0, "output": ""}


## Start the game; the UI stays responsive and gets game_finished when it closes,
## with the exit code and the last lines of output (to explain a crash).
func launch(path: String, safe: bool = false, extra: Array = []) -> bool:
	if game_running:
		return false
	var args: Array = ["launch", path]
	if safe:
		args.append("--safe")
	args.append_array(extra)
	calls.append(args.duplicate())
	game_running = true
	game_started.emit(path)
	var started := Time.get_ticks_msec()
	var result: Dictionary
	if is_fake():
		await get_tree().process_frame
		result = fake_game_result.duplicate()
	else:
		var thread := Thread.new()
		thread.start(_play.bind(args))
		while thread.is_alive():
			await get_tree().process_frame
		result = thread.wait_to_finish()
	result["seconds"] = (Time.get_ticks_msec() - started) / 1000.0
	game_running = false
	refresh_library()
	game_finished.emit(result)
	return true


func _play(args: Array) -> Dictionary:
	var output: Array = []
	var code := OS.execute(core_cmd, PackedStringArray(args), output, true)
	var text := "" if output.is_empty() else str(output[0])
	var lines := text.strip_edges().split("\n")
	return {"exit_code": code, "output": "\n".join(lines.slice(max(0, lines.size() - 6)))}


func scan_bios(folder: String) -> Dictionary:
	return await run_json_async(["scan", folder, "--install"])


func download_firmware(target: String) -> Dictionary:
	return await run_json_async(["firmware-download", target, "--yes"])


func steam_sync() -> Dictionary:
	return await run_json_async(["steam-sync"])


func import_from(path: String) -> Dictionary:
	return await run_json_async(["import", path])


func cloud(args: Array) -> Dictionary:
	var full: Array = ["cloud"]
	full.append_array(args)
	return await run_json_async(full)


var transfer_pid := -1
var transfer_running := false


## Starts the Wi-Fi upload page; returns {"url", "qr"} ({} if it didn't start).
func start_transfer(root: String) -> Dictionary:
	stop_transfer(root)
	calls.append(["transfer"])
	if is_fake():
		transfer_running = true
		return {"url": "http://192.168.1.20:8765/abc123/", "qr": ["1110111", "1010101", "1110111", "0000000", "1101011", "0110110", "1011101"]}
	transfer_pid = OS.create_process(core_cmd, PackedStringArray(["transfer"]))
	if transfer_pid <= 0:
		return {}
	var state := root.path_join(".transfer.json")
	for i in 100:  # up to ~5 s for the server to start
		await get_tree().create_timer(0.05).timeout
		if FileAccess.file_exists(state):
			var info = JSON.parse_string(FileAccess.get_file_as_string(state))
			if typeof(info) == TYPE_DICTIONARY and int(info.get("pid", -1)) == transfer_pid:
				transfer_running = true
				return info
	return {}


func stop_transfer(root: String) -> void:
	transfer_running = false
	if transfer_pid > 0:
		OS.kill(transfer_pid)
		transfer_pid = -1
		DirAccess.remove_absolute(root.path_join(".transfer.json"))


func _notification(what: int) -> void:
	if what == NOTIFICATION_PREDELETE and transfer_pid > 0:
		OS.kill(transfer_pid)


func set_favorite(path: String, on: bool) -> void:
	run_json(["favorite", path, "on" if on else "off"])
	refresh_library()


## The password goes to the core through the environment (never on a command line,
## never stored); only the token RetroAchievements returns is kept.
func achievements_login(user: String, password: String, hardcore: bool) -> Dictionary:
	var args: Array = ["achievements", "login", user]
	if hardcore:
		args.append("--hardcore")
	OS.set_environment("DECKPLAY_RA_PASSWORD", password)
	var r: Dictionary = await run_json_async(args)
	OS.unset_environment("DECKPLAY_RA_PASSWORD")
	return r


func selftest() -> Dictionary:
	return await run_json_async(["selftest"])


func mark_setup_done() -> void:
	run_json(["setup-done"])
