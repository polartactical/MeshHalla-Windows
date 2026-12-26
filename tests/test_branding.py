import tempfile
import unittest
from unittest.mock import Mock, patch
from pathlib import Path

from PIL import Image

from meshhalla.branding import (
    logo_image, write_icon, check_image, replace_indicator, install_checkbutton_style,
)


def _pixels(image):
    return zip(*[iter(image.tobytes())]*4)


class BrandingTests(unittest.TestCase):
    def test_logo_sizes_and_original_palette(self):
        for size in (16, 46, 108, 256):
            with self.subTest(size=size):
                logo = logo_image(size)
                self.assertEqual(logo.size, (size, size))
                self.assertEqual(logo.mode, "RGBA")
                self.assertEqual(logo.getpixel((0, 0))[3], 0)
        logo = logo_image(108)
        self.assertTrue(any(r > 230 and g > 230 and b > 230 and a == 255
                            for r, g, b, a in _pixels(logo)))
        self.assertTrue(any(g > 155 and g > r + 55 and b > 100 and a == 255
                            for r, g, b, a in _pixels(logo)))

    def test_ico_contains_windows_icon_sizes(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "build" / "meshhalla.ico"
            write_icon(path)
            with Image.open(path) as ico:
                self.assertTrue({(16, 16), (32, 32), (48, 48), (256, 256)} <= ico.ico.sizes())

    def test_dark_checkbox_has_visible_white_mark_only_when_selected(self):
        for size in (16, 24, 32):
            off = check_image(size)
            on = check_image(size, "selected")
            mixed = check_image(size, "alternate")
            self.assertEqual(off.size, on.size)
            self.assertEqual(off.getpixel((size//2, size//2))[:3], (8, 12, 16))
            self.assertFalse(any(r >= 245 and g >= 245 and b >= 245 and a >= 245
                                for r, g, b, a in _pixels(off)))
            for img in (on, mixed):
                self.assertTrue(any(r >= 245 and g >= 245 and b >= 245 and a >= 245
                                    for r, g, b, a in _pixels(img)))
            self.assertNotEqual(off.tobytes(), on.tobytes())
            self.assertNotEqual(on.tobytes(), mixed.tobytes())
            self.assertNotEqual(on.tobytes(), check_image(size, "selected", True).tobytes())

    def test_replace_only_native_indicator_and_preserve_focus(self):
        layout = [("Checkbutton.padding", {"sticky": "nswe", "children": [
            ("Checkbutton.indicator", {"side": "left"}),
            ("Checkbutton.focus", {"children": [("Checkbutton.label", {"sticky": "w"})]})
        ]})]
        result = replace_indicator(layout, "MeshHalla.Checkbutton.indicator")
        self.assertEqual(result[0][1]["children"][0][0], "MeshHalla.Checkbutton.indicator")
        self.assertEqual(result[0][1]["children"][1], layout[0][1]["children"][1])
        self.assertEqual(layout[0][1]["children"][0][0], "Checkbutton.indicator")

    def test_indicator_states_registered_in_priority_order(self):
        root = Mock()
        root.tk.call.return_value = 2.0  # 150% Windows DPI scaling
        style = Mock()
        style.layout.return_value = [("Checkbutton.indicator", {"side": "left"})]
        with patch("PIL.ImageTk.PhotoImage", side_effect=lambda image, master: image):
            images = install_checkbutton_style(root, style)
        self.assertEqual(images["off", False].height, 24)
        args = style.element_create.call_args.args
        self.assertEqual(args[0:2], ("MeshHalla.Checkbutton.indicator", "image"))
        self.assertIs(args[2], images["off", False])
        self.assertEqual(args[3][:2], ("disabled", "selected"))
        self.assertIs(args[3][-1], images["selected", True])
        self.assertEqual(args[6][0], "selected")
        self.assertIs(args[6][-1], images["selected", False])
        self.assertEqual(style.layout.call_args.args[1][0][0],
                         "MeshHalla.Checkbutton.indicator")

    def test_tk_checkbutton_behavior_if_display_available(self):
        import tkinter as tk
        from tkinter import ttk
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"Tk display unavailable: {exc}")
        try:
            root.withdraw()
            style = ttk.Style(root)
            style.theme_use("clam")
            images = install_checkbutton_style(root, style)
            self.assertEqual(len(images), 6)
            self.assertIn("MeshHalla.Checkbutton.indicator",
                          repr(style.layout("TCheckbutton")))
            var = tk.BooleanVar(root, True)
            called = []
            check = ttk.Checkbutton(root, variable=var, command=lambda: called.append(var.get()))
            self.assertTrue(check.instate(["selected"]))
            check.invoke()
            self.assertFalse(var.get())
            self.assertFalse(check.instate(["selected"]))
            check.invoke()
            self.assertTrue(var.get())
            self.assertEqual(called, [False, True])
        finally:
            root.destroy()
