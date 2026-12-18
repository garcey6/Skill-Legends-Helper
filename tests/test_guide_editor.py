"""Direct-start HUD and guide-editor deep-link regression tests."""
from __future__ import annotations

import unittest
import queue
from types import SimpleNamespace
from urllib.request import Request, urlopen
from pathlib import Path
from unittest import mock

import agent
from app.desktop import controller
from app.config import guide_editor_url

ROOT = Path(__file__).resolve().parent.parent


class GuideEditorUrlTest(unittest.TestCase):
    def test_url_targets_the_guide_modal(self) -> None:
        self.assertEqual(
            guide_editor_url("http://127.0.0.1:8777/"),
            "http://127.0.0.1:8777/?open=guides",
        )

    def test_agent_opens_the_guide_editor_after_server_starts(self) -> None:
        instance = agent.Agent.__new__(agent.Agent)
        instance.httpd = object()
        instance.server_url = "http://127.0.0.1:8777"
        with mock.patch.object(controller.webbrowser, "open") as open_url:
            instance.open_guide_editor()
        open_url.assert_called_once_with("http://127.0.0.1:8777/?open=guides")

    def test_agent_does_not_open_a_missing_server(self) -> None:
        instance = agent.Agent.__new__(agent.Agent)
        instance.httpd = None
        instance.server_url = ""
        with mock.patch.object(controller.webbrowser, "open") as open_url:
            instance.open_guide_editor()
        open_url.assert_not_called()


class GuideEditorWiringTest(unittest.TestCase):
    def test_exit_stops_each_resource_once(self) -> None:
        desktop = agent.Agent.__new__(agent.Agent)
        desktop._closed = False
        desktop.hotkeys = mock.Mock()
        desktop.httpd = mock.Mock()
        desktop.live_sampler = mock.Mock()
        desktop.debug_overlay = None
        desktop.hud = mock.Mock()
        desktop.quit()
        desktop.shutdown()
        self.assertFalse(desktop.running)
        desktop.hotkeys.stop.assert_called_once()
        desktop.httpd.shutdown.assert_called_once()
        desktop.httpd.server_close.assert_called_once()
        desktop.live_sampler.stop.assert_called_once()
        desktop.hud.close.assert_called_once()

    def test_hud_has_a_settings_button(self) -> None:
        text = (ROOT / "app" / "overlay" / "hud.py").read_text(encoding="utf-8")
        self.assertIn("settings_command", text)
        from app.overlay.render import render_ready
        self.assertIn("settings", [a[-1] for a in render_ready("").info["actions"]])

    def test_agent_passes_the_button_callback(self) -> None:
        text = (ROOT / "app/desktop/controller.py").read_text(encoding="utf-8")
        self.assertIn("settings_command=self.open_guide_editor", text)
        self.assertIn("guide_editor_url(self.server_url)", text)

    def test_web_console_honors_the_open_guides_query(self) -> None:
        text = (ROOT / "static" / "app.js").read_text(encoding="utf-8")
        self.assertIn('params.get("open") === "guides"', text)
        self.assertIn("await openGuides()", text)


def test_desktop_and_console_share_one_runtime(tmp_path, monkeypatch):
    from app.runtime import Runtime

    monkeypatch.setenv("APPDATA", str(tmp_path))
    desktop = agent.Agent.__new__(agent.Agent)
    desktop.args = SimpleNamespace(no_server=False, port=0)
    desktop.events = queue.Queue()
    desktop.runtime = Runtime()
    desktop.start_server()
    try:
        assert desktop.httpd.runtime is desktop.runtime
        with urlopen(Request(desktop.server_url + "/api/overlay/capture", data=b"{}"), timeout=5) as response:
            assert response.status == 200
        assert desktop.events.get_nowait() == "capture"
        address = tmp_path / "SkillLegendsHelper" / "server_url.txt"
        assert address.read_text("utf8") == desktop.server_url
    finally:
        desktop.httpd.shutdown()
        desktop.httpd.server_close()


if __name__ == "__main__":
    unittest.main()
