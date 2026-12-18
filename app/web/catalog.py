"""Build the API catalog from the same snapshot used for recommendations."""
from __future__ import annotations

from .. import __version__
from ..config import BASE_DIR, HEROES_PATH, SAMPLES_DIR, get_settings, load_json
from ..kb.recommend import Advisor
from ..runtime import Runtime


def school_summary(school: dict) -> dict:
    sid = school["id"]
    return {
        "id": sid, "name": school["name"], "short": school.get("short", school["name"]),
        "color": school.get("color", "#9aa4b2"), "icon": f"/data/templates/schools/{sid}.png",
        "summary": school.get("summary", ""),
    }


def hero_detail(adv: Advisor, name: str) -> dict | None:
    detail = adv.hero_detail(name)
    if detail:
        for key in ("portrait", "art", "talent_icon", "ultimate_icon"):
            if detail.get(key):
                detail[key] = "/" + detail[key]
    return detail


def status(runtime: Runtime) -> dict:
    adv = runtime.advisor
    portrait_count = len(runtime.recognizer.hero_templates)
    settings = get_settings()
    return {
        "ok": True,
        "version": __version__,
        "theme": runtime.theme,
        "heroes": len(adv.heroes),
        "portraits": portrait_count,
        "schools": len(adv.schools),
        "guides": len(adv.guides),
        "sample": (SAMPLES_DIR / "draft_001.png").exists(),
        "llm": {
            "enabled": bool(settings["llm"].get("enabled")),
            "key_set": bool(settings["llm"].get("api_key")),
            "model": settings["llm"].get("model", ""),
        },
    }


def catalog(adv: Advisor) -> dict:
    schools = [school_summary(s) for s in adv.schools]
    heroes = [
        {
            "name": h["name"],
            "aliases": h.get("aliases", []),
            "tier": h.get("tier", "?"),
            "role": h.get("role", ""),
            "power": h.get("power"),
            "portrait": "/" + h["portrait"] if h.get("portrait") else "",
            "art": "/" + h["art"] if h.get("art") else "",
            "has_guide": h["name"] in adv.guides,
        }
        for h in adv.heroes
    ]
    return {"ok": True, "schools": schools, "heroes": heroes}


def art_check() -> dict:
    data = load_json(HEROES_PATH, {}) or {}
    heroes = data.get("heroes", [])
    counts = {"art": 0, "talent_icon": 0, "ultimate_icon": 0}
    missing = []
    for hero in heroes:
        for key in counts:
            rel = hero.get(key)
            if rel and (BASE_DIR / rel).is_file():
                counts[key] += 1
            else:
                missing.append({"hero": hero.get("name"), "key": key, "path": rel or ""})
    return {
        "ok": bool(heroes) and not missing,
        "version": __version__,
        "heroes": len(heroes),
        **counts,
        "missing": missing[:30],
    }


def heroes(adv: Advisor) -> dict:
    heroes = [hero_detail(adv, hero["name"]) for hero in adv.heroes]
    schools = [
        {
            **school_summary(school),
            "faction_id": school.get("faction_id"),
            "mechanics": school.get("mechanics", ""),
            "ban_impact": school.get("ban_impact", ""),
            "card_count": school.get("card_count", 0),
        }
        for school in adv.schools
    ]
    return {
        "ok": True,
        "heroes": heroes,
        "schools": schools,
        "meta": {
            "heroes": len(heroes),
            "cards": len(adv.cards.get("cards", [])),
            "guides": len(adv.guides),
            "version": __version__,
            "art": sum(1 for h in adv.heroes if h.get("art") and (BASE_DIR / h["art"]).is_file()),
            "talent_icons": sum(1 for h in adv.heroes if h.get("talent_icon") and (BASE_DIR / h["talent_icon"]).is_file()),
            "ultimate_icons": sum(1 for h in adv.heroes if h.get("ultimate_icon") and (BASE_DIR / h["ultimate_icon"]).is_file()),
            "tier_note": "强度来自社区参考或面板估算，野狼猎手和部落战魂无推荐流派。",
        },
    }
