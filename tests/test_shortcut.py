"""Desktop shortcut fields and safe dry-run behavior."""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools.create_shortcut import (
    build_shortcut,
    icon_cache_path,
    install_icon,
    main,
)


class ShortcutSpecTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "agent.py").write_text("print('x')\n", encoding="utf-8")
        brand = self.root / "assets" / "brand"
        brand.mkdir(parents=True)
        (brand / "app.ico").write_bytes(b"ico")
        self.pythonw = self.root / "pythonw.exe"
        self.pythonw.write_bytes(b"exe")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_source_shortcut_uses_pythonw_and_quoted_agent(self) -> None:
        spec = build_shortcut(root=self.root, pythonw=self.pythonw)
        self.assertEqual(spec.target, self.pythonw)
        self.assertEqual(spec.arguments, f'"{self.root / "agent.py"}"')
        self.assertEqual(spec.working_directory, self.root)
        self.assertEqual(spec.icon, self.root / "assets" / "brand" / "app.ico")
        self.assertEqual(spec.name, "选技大乱斗助手.lnk")

    def test_packaged_exe_shortcut_has_no_arguments(self) -> None:
        exe = self.root / "dist" / "XuanJiHelper" / "XuanJiHelper.exe"
        exe.parent.mkdir(parents=True)
        exe.write_bytes(b"exe")
        spec = build_shortcut(root=self.root, pythonw=self.pythonw, packaged_exe=exe)
        self.assertEqual(spec.target, exe)
        self.assertEqual(spec.arguments, "")
        self.assertEqual(spec.working_directory, exe.parent)

    def test_packaged_shortcut_requires_only_exe(self):
        (self.root / "agent.py").unlink()
        exe = self.root / "XuanJiHelper.exe"
        with self.assertRaises(FileNotFoundError):
            build_shortcut(root=self.root, packaged_exe=exe)
        exe.touch()
        self.assertEqual(build_shortcut(root=self.root, packaged_exe=exe).icon, exe)

    def test_dry_run_does_not_create_a_desktop_file(self) -> None:
        target = self.root / "desktop"
        target.mkdir()
        self.assertEqual(
            main(
                [
                    "--dry-run",
                    "--desktop",
                    str(target),
                    "--pythonw",
                    str(self.pythonw),
                ]
            ),
            0,
        )
        self.assertEqual(list(target.iterdir()), [])

    def test_missing_agent_is_rejected(self) -> None:
        (self.root / "agent.py").unlink()
        with self.assertRaises(FileNotFoundError):
            build_shortcut(root=self.root)

    def test_icon_cache_falls_back_when_localappdata_has_spaces(self) -> None:
        with mock.patch.dict(
            os.environ,
            {
                "LOCALAPPDATA": str(self.root / "with space"),
                "PUBLIC": str(self.root / "public"),
            },
        ):
            cache = icon_cache_path()
        self.assertEqual(cache, self.root / "public" / "XuanJiHelper" / "app.ico")
        self.assertNotIn(" ", str(cache))

    def test_install_icon_copies_to_space_free_destination(self) -> None:
        source = self.root / "assets" / "brand" / "app.ico"
        destination = self.root / "cache" / "app.ico"
        result = install_icon(source, destination=destination)
        self.assertEqual(result, destination)
        self.assertEqual(destination.read_bytes(), source.read_bytes())

    def test_powershell_uses_plain_command_not_encoded_command(self) -> None:
        source = Path(__file__).resolve().parent.parent / "tools" / "create_shortcut.py"
        text = source.read_text(encoding="utf-8")
        self.assertNotIn("-EncodedCommand", text)
        self.assertNotIn("-ExecutionPolicy", text)
        self.assertIn('"-Command"', text)


if __name__ == "__main__":
    unittest.main()
