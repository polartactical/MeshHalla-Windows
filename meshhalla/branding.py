"""Shared MeshHalla mark and high-contrast desktop checkbox indicators.

The mark follows the MeshHalla Android ic_meshhalla_badge.xml vector (108 x 108),
with the same monogram, node positions and palette. Rendering at the desired
physical pixel size avoids font-dependent glyphs and requires no extra assets.
"""
from pathlib import Path

from PIL import Image, ImageDraw

MARK_BACKGROUND = "#101619"
MESH_STROKE = "#267D72"
MESH_NODE = "#39C6A5"
MONOGRAM = "#F0FAF7"
CHECK_BACKGROUND = "#080C10"
CHECK_WHITE = "#FFFFFF"

_MESH_NODES = ((26, 46), (40, 29), (65, 27), (82, 46),
               (74, 74), (53, 83), (33, 73))
_MESH_EDGES = (
    (*_MESH_NODES, _MESH_NODES[0]),
    ((26, 46), (53, 83)), ((40, 29), (82, 46)),
    ((65, 27), (33, 73)), ((74, 74), (26, 46)),
)
_MONOGRAM_PATHS = (
    ((33, 70), (33, 39), (44, 54), (55, 39), (55, 70)),
    ((55, 54.5), (75, 54.5)), ((75, 39), (75, 70)),
)


def _stroke(draw, points, scale, color, width):
    """Draw a polyline with the round caps/joins of the Android vector."""
    pixels = [(round(x * scale), round(y * scale)) for x, y in points]
    thickness = max(1, round(width * scale))
    draw.line(pixels, fill=color, width=thickness, joint="curve")
    radius = thickness / 2
    for x, y in pixels:
        draw.ellipse((x-radius, y-radius, x+radius, y+radius), fill=color)


def logo_image(size):
    """Render the original MH mesh emblem to a transparent RGBA image."""
    canvas = Image.new("RGBA", (432, 432), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)
    scale = 4
    draw.rounded_rectangle((0, 0, 431, 431), radius=88, fill=MARK_BACKGROUND)
    for points in _MESH_EDGES:
        _stroke(draw, points, scale, MESH_STROKE, 1.8)
    for x, y in _MESH_NODES:
        radius = 3.3
        draw.ellipse(((x-radius)*scale, (y-radius)*scale,
                      (x+radius)*scale, (y+radius)*scale), fill=MESH_NODE)
    # Dark outline keeps the white MH legible where mesh edges cross it.
    for points in _MONOGRAM_PATHS:
        _stroke(draw, points, scale, MARK_BACKGROUND, 8.6)
    for points in _MONOGRAM_PATHS:
        _stroke(draw, points, scale, MONOGRAM, 5.2)
    return canvas.resize((size, size), Image.Resampling.LANCZOS)


def write_icon(path):
    """Generate the executable's multi-resolution Windows icon on demand."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    logo_image(256).save(path, format="ICO", sizes=[
        (16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)
    ])


def check_image(size, state="off", disabled=False):
    """Black square, a white check/dash iff selected/mixed, and a clear outline.

    The transparent margin provides spacing from the text. Explicit state
    images avoid Tk theme variations in checkbox indicator colors.
    """
    if state not in ("off", "selected", "alternate"):
        raise ValueError("Invalid checkbox state")
    scale = 4
    gap = max(3, round(size * .30))
    image = Image.new("RGBA", ((size+gap)*scale, size*scale), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    edge = "#596B78" if disabled else ("#5FE0CC" if state != "off" else "#A1B6C6")
    mark = "#BDCCD5" if disabled else CHECK_WHITE
    inset = scale
    extent = size*scale - inset - 1
    draw.rounded_rectangle((inset, inset, extent, extent), radius=2*scale,
                           fill=CHECK_BACKGROUND, outline=edge, width=max(scale, round(size*.08*scale)))
    if state == "selected":
        _stroke(draw, ((size*.26, size*.51), (size*.43, size*.69), (size*.76, size*.32)),
                scale, mark, max(2, size*.14))
    elif state == "alternate":
        _stroke(draw, ((size*.29, size*.50), (size*.71, size*.50)),
                scale, mark, max(2, size*.14))
    return image.resize((size+gap, size), Image.Resampling.LANCZOS)


def replace_indicator(layout, name):
    """Preserve the native ttk label/focus/padding layout; only swap its indicator."""
    result = []
    for element, options in layout:
        opts = dict(options)
        if "children" in opts:
            opts["children"] = replace_indicator(opts["children"], name)
        result.append((name if element.endswith(".indicator") else element, opts))
    return result


def install_checkbutton_style(root, style):
    """Register a state-aware indicator for every ttk.Checkbutton in the app."""
    from PIL import ImageTk
    size = max(16, round(12 * float(root.tk.call("tk", "scaling"))))
    images = {
        (state, disabled): ImageTk.PhotoImage(check_image(size, state, disabled), master=root)
        for disabled in (False, True) for state in ("off", "selected", "alternate")
    }
    element = "MeshHalla.Checkbutton.indicator"
    # State matching is ordered: disabled combinations first, then enabled.
    style.element_create(
        element, "image", images["off", False],
        ("disabled", "selected", images["selected", True]),
        ("disabled", "alternate", images["alternate", True]),
        ("disabled", images["off", True]),
        ("selected", images["selected", False]),
        ("alternate", images["alternate", False]),
        sticky="w",
    )
    style.layout("TCheckbutton", replace_indicator(style.layout("TCheckbutton"), element))
    # Tk photos must remain referenced while the elements exist.
    return images
