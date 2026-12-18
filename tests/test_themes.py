from pathlib import Path
from unittest.mock import Mock

import pytest
import numpy as np

from app import config
from app.desktop.controller import Agent
from app.overlay.render import render_error, render_guide, render_loading, render_ready, render_result
from app.runtime import Runtime
from tools.build_release import collect_release_files


def test_two_themes_only_in_package():
    files = collect_release_files(Path(__file__).resolve().parents[1])
    assert {f.arcname for f in files if f.arcname.startswith("static/") and f.arcname.endswith(".png")} == {
        "static/favicon.png", "static/elf-04.png", "static/elf-07.png"
    }


def test_theme_migration_and_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    path = config.user_dir() / "settings.json"
    config.save_json(path, {"llm": {"model": "test"}, "theme": "01"})
    runtime = Runtime()
    assert runtime.theme == "04"
    for value in ["03", "10", 7, None, []]:
        with pytest.raises(ValueError):
            runtime.save_settings({"theme": value})
    runtime.save_settings({"theme": "07"})
    assert Runtime().theme == "07"
    assert config.get_settings()["llm"]["model"] == "test"


def test_desktop_switch_keeps_hidden_guide_and_selection(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    agent = Agent.__new__(Agent)
    agent.runtime = Runtime()
    agent.hud = Mock(visible=False, theme="04")
    agent.last_game_hwnd = 0
    agent.capture_key, agent.toggle_key, agent.quit_key = "F8", "F9", "Ctrl+Alt+Q"
    rec = agent.runtime.advisor.recommend(["枯樱石灵", "疾影剑卫"], [], [])
    agent._set_draft(rec, render_result(rec))
    agent._select_hero("枯樱石灵")
    agent._treasures = [("月色指环", "效果")]
    agent._select_hero("theme")
    assert agent.runtime.theme == "07"
    assert agent.hud.last_source.info["theme"] == "07"
    assert agent._selected == "枯樱石灵"
    assert agent._treasures == [("月色指环", "效果")]
    agent._select_hero("back")
    assert agent.hud.last_source.info["theme"] == "07"
    agent.runtime.save_settings({"theme": "04"})
    agent._sync_theme()
    assert agent.hud.last_source.info["theme"] == "04"
    agent.hud.show.assert_not_called()


def test_themed_states_and_illustration_position():
    rec = Runtime().advisor.recommend(["枯樱石灵", "疾影剑卫", "刀锋酋长"], [], [])
    for theme in ("04", "07"):
        guide = render_guide(rec["recommendations"][0], theme=theme)
        expanded = render_guide(rec["recommendations"][0], theme=theme, expanded=True)
        assert expanded.height > guide.height
        for image in [render_ready("", theme=theme), render_loading(theme=theme),
                      render_error("提示", theme=theme), render_result(rec, theme=theme), guide]:
            assert image.width == 620 and image.info["theme"] == theme
            assert "theme" in [a[-1] for a in image.info["actions"]]
            y = 25 if theme == "04" else image.height - 47
            art = image.crop((499, y, 595, y + 39))
            assert np.asarray(art).std(axis=(0, 1)).max() > 5
