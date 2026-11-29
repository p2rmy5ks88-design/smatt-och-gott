extends Button
## A game tile: system-colored cover (real artwork later), title underneath.
## Focus outline comes from the theme.

const Style = preload("res://scripts/style.gd")

signal chosen(game: Dictionary)

var game: Dictionary = {}


func setup(g: Dictionary, size_px: Vector2 = Vector2(174, 174)) -> void:
	game = g
	var info: Array = Style.system_info(str(g.get("system", "")))
	custom_minimum_size = Vector2(size_px.x, size_px.y + 56)
	focus_mode = Control.FOCUS_ALL
	add_theme_stylebox_override("normal", StyleBoxEmpty.new())
	add_theme_stylebox_override("hover", StyleBoxEmpty.new())
	add_theme_stylebox_override("pressed", StyleBoxEmpty.new())
	tooltip_text = str(g.get("title", ""))

	var col := VBoxContainer.new()
	col.mouse_filter = Control.MOUSE_FILTER_IGNORE
	col.set_anchors_preset(Control.PRESET_FULL_RECT)
	col.add_theme_constant_override("separation", 8)
	add_child(col)

	var cover := PanelContainer.new()
	cover.mouse_filter = Control.MOUSE_FILTER_IGNORE
	cover.custom_minimum_size = size_px
	cover.add_theme_stylebox_override("panel", Style.box(info[2], 14, 14))
	cover.clip_children = CanvasItem.CLIP_CHILDREN_AND_DRAW
	col.add_child(cover)
	var has_cover := Style.cover_texture(g.get("cover")) != null
	var inner := VBoxContainer.new()
	inner.mouse_filter = Control.MOUSE_FILTER_IGNORE
	cover.add_child(inner)
	var star := Style.label("★" if g.get("favorite", false) else "", 22, Style.WARN, true)
	star.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	star.mouse_filter = Control.MOUSE_FILTER_IGNORE
	inner.add_child(star)
	var spacer := Control.new()
	spacer.size_flags_vertical = Control.SIZE_EXPAND_FILL
	spacer.mouse_filter = Control.MOUSE_FILTER_IGNORE
	inner.add_child(spacer)
	var sys := Style.label("" if has_cover else info[0], 32, info[3], true)
	sys.mouse_filter = Control.MOUSE_FILTER_IGNORE
	inner.add_child(sys)
	if has_cover:
		var art := TextureRect.new()
		art.texture = Style.cover_texture(g.get("cover"))
		art.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
		art.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_COVERED
		art.mouse_filter = Control.MOUSE_FILTER_IGNORE
		art.custom_minimum_size = size_px
		cover.add_child(art)
		cover.move_child(art, 0)
		cover.add_theme_stylebox_override("panel", Style.box(info[2], 14, 0))

	var title := Style.label(str(g.get("title", "")), 16)
	title.clip_text = true
	title.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
	title.custom_minimum_size.x = size_px.x
	title.mouse_filter = Control.MOUSE_FILTER_IGNORE
	col.add_child(title)

	pressed.connect(func() -> void: chosen.emit(game))
