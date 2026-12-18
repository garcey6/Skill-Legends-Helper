from types import SimpleNamespace
from unittest.mock import Mock

from app.desktop.controller import Agent
from app.kb.recommend import Advisor
from app.overlay.hud import Hud
from app.overlay.render import render_result, render_guide


def draft():
    adv = Advisor()
    return adv.recommend(["神秘法师", "森林游侠", "部落战魂"], list(adv.school_by_id)[:8], [])


def test_pick_any_rank_and_back_after_scroll():
    rec = draft()
    view = render_result(rec)
    hud = Hud.__new__(Hud)
    hud.scale = 1.25
    hud.last_source = view
    for card in rec["recommendations"]:
        name = card["name"]
        x, y, right, bottom, _ = next(r for r in view.info["actions"] if r[-1] == name)
        hud._scroll_offset = round(y * hud.scale) - 60
        assert hud._action_at(round((x + 5) * hud.scale), 66) == name
        guide = render_guide(card)
        assert guide.width == 620
        assert guide.info["actions"][0][-1] == "back"


def test_selection_survives_watching_and_same_draft_and_resets_for_new_round():
    agent = Agent.__new__(Agent)
    agent.runtime = SimpleNamespace(advisor=Advisor())
    agent.capture_key, agent.toggle_key = "F8", "F9"
    agent.hud = Mock(visible=True)
    agent.last_game_hwnd = 1
    agent._live_has_result = True
    agent._live_ready_since = None
    agent._maybe_debug = Mock()
    rec = draft()
    view = render_result(rec)
    agent._set_draft(rec, view)
    last = rec["recommendations"][-1]["name"]
    agent._select_hero(last)
    guide = agent.hud.show.call_args.args[0]
    agent._handle_live("WATCHING", None)
    agent._set_draft(rec, view)
    assert agent.hud.show.call_args.args[0] is guide
    agent._select_hero("back")
    assert agent.hud.show.call_args.args[0] is view
    agent._select_hero(last)
    new = agent.runtime.advisor.recommend(["魔镜"], [], [])
    agent._set_draft(new, render_result(new))
    assert agent._selected is None
    agent._select_hero(last)
    assert agent._selected is None
    agent._handle_live("SELECTED", {"hero": "野狼猎手"})
    assert agent.runtime.live_view["selected"]["name"] == "野狼猎手"
    agent.hud.visible = False
    agent._handle_live("IDLE", None)
    assert agent.hud.last_source is None
    assert agent.runtime.live_view is None
