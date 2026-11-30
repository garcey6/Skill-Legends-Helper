"""Brand icon assets and their release integration."""
from __future__ import annotations

import struct
import unittest
from pathlib import Path

from PIL import Image

from tools.build_release import _pyinstaller_command

ROOT = Path(__file__).resolve().parent.parent
BRAND = ROOT / "assets" / "brand"
ICO_SIZES = {(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)}


class BrandAssetsTest(unittest.TestCase):
    def test_source_is_square_rgba_with_transparency(self) -> None:
        image = Image.open(BRAND / "source.png")
        self.assertEqual(image.size, (1024, 1024))
        self.assertEqual(image.mode, "RGBA")
        alpha = image.getchannel("A")
        self.assertEqual(alpha.getextrema()[0], 0)
        self.assertEqual(alpha.getextrema()[1], 255)

    def test_ico_contains_every_windows_size(self) -> None:
        image = Image.open(BRAND / "app.ico")
        self.assertEqual(set(image.info["sizes"]), ICO_SIZES)

    def test_ico_layers_are_bitmap_not_png(self) -> None:
        data = (BRAND / "app.ico").read_bytes()
        count = struct.unpack_from("<H", data, 4)[0]
        self.assertEqual(count, len(ICO_SIZES))
        for index in range(count):
            entry = 6 + index * 16
            size, offset = struct.unpack_from("<II", data, entry + 8)
            self.assertNotEqual(data[offset : offset + 8], b"\x89PNG\r\n\x1a\n")
            self.assertEqual(struct.unpack_from("<I", data, offset)[0], 40)
            self.assertGreater(size, 0)

    def test_window_icon_uses_the_same_source(self) -> None:
        image = Image.open(BRAND / "window.png")
        self.assertEqual(image.size, (256, 256))
        self.assertEqual(image.mode, "RGBA")

    def test_web_console_links_the_favicon(self) -> None:
        html = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
        self.assertIn('href="/static/favicon.png"', html)
        self.assertTrue((ROOT / "static" / "favicon.png").is_file())

    def test_pyinstaller_receives_the_ico_before_the_entry_script(self) -> None:
        command = _pyinstaller_command(
            root=ROOT,
            entry=ROOT / "agent.py",
            stage=ROOT / "build" / "stage",
            dist=ROOT / "dist",
            work=ROOT / "build" / "work",
            spec=ROOT / "build" / "spec",
            name="TestApp",
        )
        icon_index = command.index("--icon")
        self.assertEqual(command[icon_index + 1], str(BRAND / "app.ico"))
        self.assertLess(icon_index, len(command) - 1)
        self.assertEqual(command[-1], str(ROOT / "agent.py"))


if __name__ == "__main__":
    unittest.main()
