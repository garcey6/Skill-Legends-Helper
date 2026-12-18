from types import SimpleNamespace
from unittest.mock import Mock

from app.overlay.hud import Hud
from app.overlay.render import render_ready


def point(x, y):
    return SimpleNamespace(x=x, y=y, x_root=x, y_root=y)


def window():
    hud = Hud.__new__(Hud)
    hud.root = Mock()
    hud.root.winfo_rootx.return_value = hud.root.winfo_rooty.return_value = 0
    hud.canvas = Mock()
    hud._highlight = Mock()
    hud.scale = 1
    hud._scroll_offset = 0
    hud.last_source = render_ready("")
    hud.settings_command = Mock()
    hud.action_command = Mock()
    hud._dragging = False
    hud._pressed = None
    return hud


def test_body_and_buttons_never_drag():
    hud = window()
    for x, y in [(80, 75), (450, 18), (581, 16)]:
        hud._drag_start(point(x, y))
        assert not hud._dragging
        hud._drag_end(point(5, 85))
    hud.action_command.assert_not_called()
    hud.settings_command.assert_not_called()
    hud._drag_start(point(199, 18))
    assert hud._dragging
    hud._drag_end(point(450, 18))
    hud.settings_command.assert_not_called()


def test_fixed_toolbar_with_scale_and_scroll():
    hud = window()
    hud._scroll_offset = 240
    hud.scale = 1.25
    for left, top, right, bottom, action in hud.last_source.info["actions"]:
        event = point(round((left + right)*0.625), round((top + bottom)*0.625))
        assert hud._action_at(event.x, event.y) == action
        hud._drag_start(event)
        hud._drag_end(event)
    hud.settings_command.assert_called_once()
    assert [call.args[0] for call in hud.action_command.call_args_list] == ["theme", "toggle", "quit"]


def test_idle_keeps_toolbar_clickable_through_tk_bindings(tmp_path, monkeypatch):
    from app.desktop import controller
    from app.runtime import Runtime

    monkeypatch.setenv("APPDATA", str(tmp_path))
    browser = Mock()
    monkeypatch.setattr(controller.webbrowser, "open", browser)
    agent = controller.Agent.__new__(controller.Agent)
    agent.runtime = Runtime()
    agent._live_has_result = False
    agent.httpd = object()
    agent.server_url = "http://127.0.0.1:8777"
    agent.last_game_hwnd = None
    agent.capture_key, agent.toggle_key, agent.quit_key = "Alt+C", "Alt+X", "Ctrl+Alt+Q"
    hud = agent.hud = Hud(settings_command=agent.open_guide_editor)
    hud.action_command = agent._select_hero

    def click(x):
        for event in ("<ButtonPress-1>", "<ButtonRelease-1>"):
            hud.canvas.event_generate(event, x=x, y=20)
        hud.root.update()

    try:
        hud.show_ready(agent.server_url)
        hud.root.update()
        agent._handle_live("IDLE", None)
        click(365)
        assert agent.runtime.theme == "07"
        assert hud.last_source.info["theme"] == "07"
        agent._handle_live("IDLE", None)
        click(465)
        browser.assert_called_once_with("http://127.0.0.1:8777/?open=guides")
        click(365)
        assert hud.last_source.info["theme"] == "04"
    finally:
        hud.close()
