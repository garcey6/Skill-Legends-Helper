import json
from pathlib import Path

import pytest

from tools.index_wiki import index_snapshot
from app.kb.guides import Guide, load_guides
from app.kb.index import GuideIndex
from app.kb.recommend import Advisor

DATA = Path(__file__).resolve().parents[1] / "data"


def test_wiki_coverage():
    index = json.loads((DATA / "wiki_index.json").read_text("utf-8"))
    cards = json.loads((DATA / "cards.json").read_text("utf-8"))["cards"]
    assert set(index["skills"]) == {c["name"] for c in cards}
    assert len(set(index["skills"].values())) == 156
    assert len(set(index["mechanics"])) == 91
    assert index["skills"]["生命顽强"] == "skill-3"


def test_each_guide_reaches_recommendation():
    advisor = Advisor()
    plans = json.loads((DATA / "curated_plans.json").read_text("utf-8"))["plans"]
    assert len(plans) == len(advisor.guides) == 62
    cards = advisor.cards["cards"]
    openings = set()
    for plan in plans:
        name = plan["hero"]
        if name in ("野狼猎手", "部落战魂"):
            assert not plan["schools"] and not plan["focus"]
            for enabled in (list(advisor.school_by_id)[:8], list(advisor.school_by_id)[-8:]):
                card = advisor.recommend([name], enabled, [])["recommendations"][0]
                assert not card["build"]["schools"]
                assert card["build"]["steps"] == [plan["opening"]]
                assert plan["tactic"] in card["reasons"][0]
            openings.add(plan["opening"])
            continue
        main, secondary = plan["schools"]
        others = [s for s in advisor.school_by_id if s not in plan["schools"]]
        card = advisor.recommend([name], [main, secondary] + others[:6], others[6:])["recommendations"][0]
        assert plan["opening"] in card["build"]["steps"]
        assert any(plan["tactic"] in reason for reason in card["reasons"][:2])
        assert plan["opening"] in advisor.guides[name].body
        for c in cards:
            if c["name"] in plan["opening"]:
                assert set(c["faction_ids"]) <= {main, secondary}, name
        openings.add(plan["opening"])
        for missing, kept in [(main, secondary), (secondary, main)]:
            blocked = advisor.recommend([name], [kept] + others[:7], [missing] + others[7:])["recommendations"][0]
            assert plan["opening"] not in blocked["build"]["steps"]
            assert blocked["build"]["schools"] == [advisor.school_by_id[kept]["name"]]
            assert plan["rationale"][plan["schools"].index(kept)].split("。")[0] in blocked["build"]["steps"][0]
            assert not any(plan["tactic"] in r for r in blocked["reasons"])
            assert advisor.school_by_id[missing]["name"] not in blocked["build"]["schools"]
    assert len(openings) == 62


def test_search_deduplicates_terms_and_falls_back_to_global():
    guides = load_guides(bundled_only=True)
    idx = GuideIndex({"神秘法师": guides["神秘法师"]})
    expected = idx.search("能量回复 大招")
    assert expected
    assert idx.search("能量回复 大招 大招") == expected
    assert idx.search("不存在的词xyz", hero="未知") == []
    assert idx.search("能量回复 大招 大招", hero="神秘法师") == expected
    assert idx.search_any("能量回复 大招", hero="未知") == expected


def test_equal_scores_follow_original_section_order():
    guide = Guide("甲", "甲", {}, "", "", [("一", "冰冻"), ("二", "回复")])
    idx = GuideIndex({"甲": guide})
    for query in ("回复 冰冻", "冰冻 回复"):
        hits = idx.search(query)
        assert [hit["section"] for hit in hits] == ["一", "二"]
        assert hits[0]["score"] == hits[1]["score"]


def test_unconfirmed_schools_do_not_enable_guide():
    advisor = Advisor()
    card = advisor.recommend(["神秘法师"], [], [])["recommendations"][0]
    assert not card["build"]["schools"]
    assert "没有匹配" in card["build"]["steps"][0]
    assert not card["evidence"]

def test_incomplete_snapshot_cannot_replace_wiki_index():
    with pytest.raises(ValueError, match="百科结构"):
        index_snapshot(b"<html>unavailable</html>", {})


def test_guide_references_match_published_anchors():
    index = json.loads((DATA / "wiki_index.json").read_text("utf-8"))
    plans = json.loads((DATA / "curated_plans.json").read_text("utf-8"))["plans"]
    cards = json.loads((DATA / "cards.json").read_text("utf-8"))["cards"]
    guides = load_guides(bundled_only=True)
    for plan in plans:
        body = guides[plan["hero"]].body
        assert plan["mechanic"] in index["mechanics"]
        assert f"{index['url']}#{plan['mechanic']})" in body
        for c in cards:
            if c["id"] in plan["focus"] and c["rarity"] == 1:
                anchor = index["skills"][c["name"]]
                assert f"[{c['name']}]({index['url']}#{anchor})" in body


def test_reload_reuses_unchanged_index_and_picks_up_edits(monkeypatch):
    advisor = Advisor()
    initial = advisor.index
    advisor.reload()
    assert advisor.index is initial
    edited = load_guides()
    edited["神秘法师"].sections.append(("实测", "星河追击"))
    monkeypatch.setattr("app.kb.recommend.load_guides", lambda: edited)
    advisor.reload()
    assert advisor.index is not initial
    assert advisor.index.search("星河追击", hero="神秘法师")[0]["section"] == "实测"
