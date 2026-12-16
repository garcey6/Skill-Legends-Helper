"""用户编辑只影响当前用户目录，内置文件可从只读安装目录加载。"""
import json

import pytest
from PIL import Image

from app import config
from app.kb import guides
from app.kb.recommend import Advisor
from app.vision import imageops
from app.vision.recognizer import Recognizer


@pytest.fixture
def profile(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    return tmp_path / "SkillLegendsHelper"


def test_settings_migrate_on_write_only(profile, tmp_path, monkeypatch):
    legacy = tmp_path / "data"
    legacy.mkdir()
    monkeypatch.setattr(config, "DATA_DIR", legacy)
    old = legacy / "settings.json"
    old.write_text('{"llm":{"model":"custom"}}', encoding="utf8")
    assert config.get_settings()["llm"]["model"] == "custom"
    assert not profile.exists()
    config.save_settings({"llm": {"model": "updated"}})
    assert config.get_settings()["llm"]["model"] == "updated"
    assert (profile / "settings.json").is_file()
    assert "updated" not in old.read_text("utf8")


def test_invalid_edit_cannot_destroy_previous_guide(profile, tmp_path, monkeypatch):
    bundled = tmp_path / "bundled"
    bundled.mkdir()
    monkeypatch.setattr(guides, "GUIDE_DIR", bundled)
    original = bundled / "神秘法师.md"
    original.write_text("---\nhero: 神秘法师\n---\n内置", encoding="utf8")
    guides.save_guide("神秘法师", "个人方案")
    assert "个人方案" in guides.load_guides()["神秘法师"].body
    assert "内置" in original.read_text("utf8")
    assert "内置" in guides.load_guides(bundled_only=True)["神秘法师"].body
    for malformed in ("---\ntitle: 坏文档\n---\n正文", "---\nhero: 魔镜\n---\n写错人"):
        with pytest.raises(ValueError):
            guides.save_guide("神秘法师", malformed)
    assert "个人方案" in guides.load_guides()["神秘法师"].body


def test_learning_is_persistent_and_does_not_replace_game_tables(profile):
    rec = Recognizer()
    tables = config.HEROES_PATH.read_bytes()
    portrait = imageops.image_to_data_url(Image.new("RGB", (147, 224), "navy"))
    for name in ["神秘法师", "训练样本"]:
        saved = rec.learn_hero(name, portrait)
        assert (profile / "templates" / "heroes" / (saved["id"] + ".png")).is_file()
        assert name in dict(Recognizer().hero_templates)
        assert Advisor().hero_by_name[name]["portrait"] == saved["portrait"]
    assert config.HEROES_PATH.read_bytes() == tables
    assert len(json.loads((profile / "learned_heroes.json").read_text("utf8"))) == 2


def test_window_position_is_user_local(profile):
    from app.overlay.hud import Hud

    hud = Hud.__new__(Hud)
    hud.last_position = (111, 222)
    hud._save_position()
    assert (profile / "overlay_position.json").is_file()
    assert hud._load_position() == (111, 222)


def test_manual_learning_cannot_expand_ocr_names(profile):
    from app.replay import load_assets
    from tools.live_recognize import load_assets as load_tool_assets

    rec = Recognizer()
    rec.learn_hero("训练样本", imageops.image_to_data_url(Image.new("RGB", (147, 224))))
    for load in (load_assets, load_tool_assets):
        assets = load(use_ocr=False)
        assert "训练样本" in assets["advisor"].hero_by_name
        assert "训练样本" not in assets["cache"].names
        assert len(assets["cache"].names) == 62
        assert {"野狼猎手", "部落战魂"} <= set(assets["cache"].names)
        matcher = assets["cache"].for_width(1800).glyph_matcher
        assert set(matcher.missing_glyphs) == set("野狼魂")
        assert matcher.coverage == 155 / 158


def test_standalone_server_writes_actual_url(profile):
    from unittest.mock import patch
    from app import server

    with patch.object(server.AssistantServer, "serve_forever") as serve:
        server.main(port=0, open_browser=False)
    serve.assert_called_once()
    url = (profile / "server_url.txt").read_text("utf8")
    assert url.startswith("http://127.0.0.1:") and int(url.rsplit(":", 1)[1]) > 0
