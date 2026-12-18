import numpy as np
from unittest.mock import Mock

from app.vision.ocr import RapidOcrNameMatcher
from app.vision.pipeline import book_runs


def test_narrow_book_requires_even_spacing():
    icons = np.zeros((140, 1500, 3), dtype=np.uint8)
    for i in range(8):
        x = 370 + i * 95
        icons[60:100, x:x + (30 if i == 0 else 48), 2] = 200
    assert len(book_runs(icons, 40, 40, 24, 8)) == 8
    icons[:, :420] = 0
    icons[60:100, 50:80, 2] = 200
    assert len(book_runs(icons, 40, 40, 24, 8)) == 7


def test_skin_confirmation_is_strict():
    matcher = RapidOcrNameMatcher(["枯樱石灵"])
    matcher._ocr_crop = Mock(return_value=("枯樱石灵", .99))
    skin = np.zeros((250, 400, 3), dtype=np.uint8)
    skin[80:90, 120:280] = (10, 150, 250)
    assert matcher.skin_name(skin) is None
    skin[170:195, 40:60] = skin[170:195, 340:360] = (255, 210, 20)
    assert matcher.skin_name(skin) == "枯樱石灵"
    for pair in [("枝樱石灵", .98), ("枯樱石灵", .46), ("战场补给箱", .99)]:
        matcher._ocr_crop.return_value = pair
        assert matcher.skin_name(skin) is None


def test_selection_requires_two_observations_and_first_stage_books():
    from app.live.sampler import LiveSampler
    from app.live.frame import SourceState

    source, matcher, callback = Mock(), Mock(), Mock()
    layout = {"rois": {"nameplates": [0, 1, 0, 1]}}
    sampler = LiveSampler(source, layout, None, None, callback, ocr_matcher=matcher)
    sampler._follow_until = float("inf")
    source.grab.return_value.image = np.zeros((20, 20, 3))
    state = SourceState(found=True, foreground=True, client_w=2196)
    matcher.exact_label.return_value = "皮肤选择"
    matcher.skin_name.side_effect = ["枯樱石灵", None, "刀锋酋长", "刀锋酋长"]
    for _ in range(3):
        assert sampler._follow_choice(state)
        callback.assert_not_called()
    assert sampler._follow_choice(state)
    callback.assert_called_once_with("SELECTED", {"hero": "刀锋酋长"})
    names = ["战场补给箱", "月色指环", "传承之书"]
    sampler.treasure_names = set(names)
    matcher.detect_plates.return_value = [(0, 0, 10, 10)] * 5
    matcher.exact_label.side_effect = ["宝物选择", *names, None, "随机"]
    assert sampler._follow_choice(state)
    callback.assert_called_once()
    matcher.exact_label.side_effect = ["宝物选择", *names, "特权解锁", "随机"]
    assert sampler._follow_choice(state)
    callback.assert_called_with("TREASURES", {"hero": "刀锋酋长", "names": names})
    matcher.exact_label.side_effect = ["宝物选择", "刀锋酋长"]
    assert sampler._follow_choice(state)
    callback.assert_called_with("TREASURES", {"hero": "刀锋酋长", "names": []})
    assert sampler._picked == "刀锋酋长"
    assert not sampler._follow_choice(state)


def test_random_hero_after_skipping_skin_uses_own_name_only():
    from app.live.sampler import LiveSampler
    from app.live.frame import SourceState

    source, matcher, callback = Mock(), Mock(), Mock()
    sampler = LiveSampler(source, {}, None, None, callback, ocr_matcher=matcher)
    sampler._follow_until = float("inf")
    state = SourceState(found=True, foreground=True)
    matcher.exact_label.side_effect = ["宝物选择", "野狼猎手", "宝物选择", "野狼猎手", "英雄选择"]
    assert sampler._follow_choice(state)
    callback.assert_not_called()
    assert sampler._follow_choice(state)
    callback.assert_called_once_with("SELECTED", {"hero": "野狼猎手"})
    assert not sampler._follow_choice(state)
    assert sampler._picked is None


def test_uploaded_draft_without_panel_uses_book_strip():
    from PIL import Image
    from app.runtime import Runtime
    from pathlib import Path

    sample = Path(__file__).resolve().parents[1] / "samples/window_draft.png"
    result = Runtime().analyze(Image.open(sample))
    assert [h["name"] for h in result["heroes"]] == ["守财奴", "狂暴战将", "精灵牧师"]
    assert len(result["schools"]["enabled"]) == 8
