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
func launch_problems(path: String, safe: bool = false) -> Array:
	var args: Array = ["launch", path, "--dry-run"]
	if safe:
		args.append("--safe")
	var plan := run_json(args)
	if plan.get("ok", false):
		return []
	if plan.has("problems"):
		return plan["problems"]
	return [str(plan.get("error", "Unknown problem"))]


## Start the game without blocking the UI. Returns the process id, or -1.
func launch(path: String, safe: bool = false) -> int:
	var args: Array = ["launch", path]
	if safe:
		args.append("--safe")
	calls.append(args.duplicate())
	if is_fake():
		return 0
	return OS.create_process(core_cmd, PackedStringArray(args))


func scan_bios(folder: String) -> Dictionary:
	return run_json(["scan", folder, "--install"])


func download_firmware(target: String) -> Dictionary:
	return run_json(["firmware-download", target, "--yes"])


func mark_setup_done() -> void:
	run_json(["setup-done"])
