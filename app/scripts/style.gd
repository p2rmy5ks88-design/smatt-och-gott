extends RefCounted
## Colors, sizes and the Godot Theme, matching the mockups (dark ground, one accent,
## thick focus outline so the controller selection is always visible).

const BG := Color("0D1015")
const SURFACE := Color("161A21")
const RAISED := Color("1E232C")
const BORDER := Color("262C36")
const FOOTER := Color("12161C")
const TEXT := Color("F2F4F7")
const TEXT_2 := Color("C7CDD6")
const MUTED := Color("9AA3B2")
const OK := Color("5FD39A")
const WARN := Color("FFB020")
const DEFAULT_ACCENT := Color("4CC2FF")
const BODY_FONT := preload("res://fonts/Inter-Variable.ttf")      # SIL OFL 1.1
const HEADING_FONT := preload("res://fonts/SpaceGrotesk-Bold.ttf")  # SIL OFL 1.1

const SYSTEMS := {
	"nes": ["NES", "NES", Color("3B1E1E"), Color("7A3A3A")],
	"snes": ["SNES", "Super Nintendo", Color("2A2A33"), Color("5B5B70")],
	"n64": ["N64", "Nintendo 64", Color("1F2B22"), Color("3F6347")],
	"gb": ["GB", "Game Boy", Color("262A1E"), Color("566040")],
	"gbc": ["GBC", "Game Boy Color", Color("2A2033"), Color("5E4778")],
	"gba": ["GBA", "Game Boy Advance", Color("1E2A47"), Color("3C5592")],
	"nds": ["DS", "Nintendo DS", Color("2A2A2A"), Color("5E5E5E")],
	"gc": ["GC", "GameCube", Color("2B2147"), Color("5A469A")],
	"wii": ["Wii", "Wii", Color("23272E"), Color("525C6B")],
	"psx": ["PSX", "PlayStation", Color("2A2620"), Color("5E5443")],
	"ps2": ["PS2", "PlayStation 2", Color("1B2333"), Color("38507A")],
	"psp": ["PSP", "PSP", Color("1E2E2B"), Color("3E6B62")],
	"psvita": ["Vita", "PS Vita", Color("1E2433"), Color("44527A")],
	"ps3": ["PS3", "PlayStation 3", Color("2A1E3F"), Color("4A3870")],
	"genesis": ["MD", "Mega Drive / Genesis", Color("2E1F1F"), Color("6A4242")],
	"segacd": ["SCD", "Sega CD", Color("2B2424"), Color("605050")],
	"xbox360": ["360", "Xbox 360", Color("1C2B1E"), Color("3D6B44")],
	"switch": ["NSW", "Nintendo Switch", Color("3A1D20"), Color("7A3A41")],
}


static func system_info(system: String) -> Array:
	if SYSTEMS.has(system):
		return SYSTEMS[system]
	return [system.to_upper(), system.to_upper(), RAISED, BORDER]


static func box(color: Color, radius: int, pad: int = 0) -> StyleBoxFlat:
	var s := StyleBoxFlat.new()
	s.bg_color = color
	s.set_corner_radius_all(radius)
	s.set_content_margin_all(pad)
	return s


static func focus_ring(accent: Color, radius: int = 18) -> StyleBoxFlat:
	var s := StyleBoxFlat.new()
	s.draw_center = false
	s.border_color = accent
	s.set_border_width_all(4)
	s.set_corner_radius_all(radius)
	s.set_expand_margin_all(6)
	return s


static func build_theme(accent: Color) -> Theme:
	var t := Theme.new()
	t.default_font = BODY_FONT
	t.default_font_size = 18
	t.set_color("font_color", "Label", TEXT)

	t.set_stylebox("normal", "Button", box(RAISED, 14, 14))
	t.set_stylebox("hover", "Button", box(RAISED.lightened(0.06), 14, 14))
	t.set_stylebox("pressed", "Button", box(RAISED.darkened(0.2), 14, 14))
	t.set_stylebox("disabled", "Button", box(SURFACE, 14, 14))
	t.set_stylebox("focus", "Button", focus_ring(accent))
	for c in ["font_color", "font_hover_color", "font_focus_color", "font_pressed_color"]:
		t.set_color(c, "Button", TEXT)
	t.set_color("font_disabled_color", "Button", MUTED)
	t.set_font_size("font_size", "Button", 18)

	t.set_stylebox("panel", "PanelContainer", box(SURFACE, 14, 16))
	t.set_stylebox("panel", "Panel", box(SURFACE, 14))
	t.set_constant("separation", "HBoxContainer", 16)
	t.set_constant("separation", "VBoxContainer", 12)
	t.set_constant("h_separation", "GridContainer", 18)
	t.set_constant("v_separation", "GridContainer", 20)
	return t


static func label(text: String, size: int = 18, color: Color = TEXT, bold: bool = false) -> Label:
	var l := Label.new()
	l.text = text
	l.add_theme_font_size_override("font_size", size)
	l.add_theme_color_override("font_color", color)
	if bold:
		l.add_theme_font_override("font", HEADING_FONT)
	return l


static func primary_button(text: String, accent: Color) -> Button:
	var b := Button.new()
	b.text = text
	b.add_theme_stylebox_override("normal", box(accent, 14, 16))
	b.add_theme_stylebox_override("hover", box(accent.lightened(0.1), 14, 16))
	b.add_theme_stylebox_override("pressed", box(accent.darkened(0.15), 14, 16))
	for c in ["font_color", "font_hover_color", "font_focus_color", "font_pressed_color"]:
		b.add_theme_color_override(c, BG)
	b.add_theme_font_size_override("font_size", 20)
	return b


## A cover image from disk, or null. Cached so scrolling the library stays smooth.
static var _covers: Dictionary = {}


static func cover_texture(path) -> Texture2D:
	if path == null or str(path) == "":
		return null
	var p := str(path)
	if _covers.has(p):
		return _covers[p]
	var img := Image.load_from_file(p) if FileAccess.file_exists(p) else null
	var tex: Texture2D = ImageTexture.create_from_image(img) if img != null else null
	_covers[p] = tex
	return tex


## Puts the cover (if any) behind a system-colored panel's content.
static func add_cover(panel: Control, path) -> void:
	var tex := cover_texture(path)
	if tex == null:
		return
	var rect := TextureRect.new()
	rect.texture = tex
	rect.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	rect.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_COVERED
	rect.mouse_filter = Control.MOUSE_FILTER_IGNORE
	rect.set_anchors_preset(Control.PRESET_FULL_RECT)
	rect.clip_contents = true
	panel.add_child(rect)
	panel.move_child(rect, 0)


## A QR code (rows of "1"/"0") as a crisp texture with the quiet zone scanners need.
static func qr_texture(rows: Array, scale: int = 6) -> Texture2D:
	if rows.is_empty():
		return null
	var n: int = rows.size()
	var border := 4
	var img := Image.create((n + border * 2) * scale, (n + border * 2) * scale, false, Image.FORMAT_RGB8)
	img.fill(Color.WHITE)
	for y in n:
		var row := str(rows[y])
		for x in row.length():
			if row[x] == "1":
				img.fill_rect(Rect2i((x + border) * scale, (y + border) * scale, scale, scale), Color.BLACK)
	return ImageTexture.create_from_image(img)
