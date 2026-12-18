"""Single launcher and one-hero warning regression tests."""
from __future__ import annotations

import os
import unittest
from pathlib import Path

import agent

ROOT = Path(__file__).resolve().parent.parent


class LauncherTest(unittest.TestCase):
    def test_only_one_launcher(self) -> None:
        self.assertTrue((ROOT / "启动助手.bat").exists())
        self.assertFalse((ROOT / "启动浮窗.bat").exists())
        self.assertFalse((ROOT / "启动网页版.bat").exists())
        self.assertFalse((ROOT / "打开设置.bat").exists())

    def test_launcher_starts_overlay_directly(self) -> None:
        text = (ROOT / "启动助手.bat").read_text(encoding="utf-8")
        self.assertIn("agent.py --port 8777", text)
        self.assertNotIn("run.py", text)
        self.assertNotIn("choice", text)
        self.assertNotIn(":menu", text)
        self.assertNotIn("（", text)

    def test_launcher_uses_crlf_for_cmd(self) -> None:
        raw = (ROOT / "启动助手.bat").read_bytes()
        self.assertGreater(raw.count(b"\r\n"), 0)
        self.assertEqual(raw.count(b"\n"), raw.count(b"\r\n"))

    def test_relaunch_restores_hidden_or_raises_visible_without_toggling(self):
        from unittest.mock import Mock
        first = Mock(debug_enabled=False)
        first.hud.visible = False
        agent.Agent.reveal(first)
        first._restore_hud_after_debug.assert_called_once()
        first.hud.visible = True
        agent.Agent.reveal(first)
        first.hud.root.lift.assert_called()
        first.hud.toggle.assert_not_called()

    def test_relaunch_signals_first_instance_once(self):
        from app.desktop.entry import acquire_single_instance, wake_requested, kernel32
        name = r"Local\XuanJiTest" + str(os.getpid())
        handle = acquire_single_instance(name)
        try:
            self.assertFalse(wake_requested(handle))
            self.assertIsNone(acquire_single_instance(name))
            self.assertTrue(wake_requested(handle))
            self.assertFalse(wake_requested(handle))
        finally:
            kernel32.CloseHandle(handle)

    def test_hero_warning_for_one_hero(self) -> None:
        self.assertEqual(agent.hero_warning([{"name": "森林游侠"}]), "")
        self.assertIn("1", agent.hero_warning([{"name": None}]))


if __name__ == "__main__":
    unittest.main()
