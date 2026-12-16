"""Connect read-only recognition assets to recommendation and replay."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional

from .config import DATA_DIR, HEROES_PATH, load_json
from .kb.recommend import Advisor
from .vision.assets import AssetCache

DEFAULT_LAYOUT = DATA_DIR / "recognize" / "layout.json"


def load_assets(
    *,
    layout_path: Path = DEFAULT_LAYOUT,
    base_dir: Optional[Path] = None,
    use_ocr: bool = True,
    advisor: Advisor | None = None,
) -> Dict[str, Any]:
    layout = json.loads(Path(layout_path).read_text(encoding="utf-8"))
    advisor = advisor or Advisor()
    names = [hero["name"] for hero in load_json(HEROES_PATH)["heroes"]]
    data_dir = Path(base_dir) if base_dir is not None else Path(layout_path).parent
    cache = AssetCache(layout, data_dir, names, use_ocr=use_ocr)
    return {
        "layout": layout,
        "advisor": advisor,
        "cache": cache,
        "school_by_name": {school["name"]: school["id"] for school in advisor.schools},
    }


def build_result(
    recognition: Dict[str, Any],
    advisor: Advisor,
    school_by_name: Dict[str, str],
    top_global: int = 5,
) -> Dict[str, Any]:
    """Attach the existing explainable recommendation to a recognition result."""
    schools = recognition.get("schools", {})
    heroes = recognition.get("heroes", {})
    names = [c.get("name") for c in heroes.get("candidates", []) if c.get("name")]
    enabled_names = list(schools.get("enabled") or [])
    banned_names = schools.get("banned") or []
    recommendation: Dict[str, Any] = {"mode": "none", "ranking": [], "global_top5": []}
    enabled_ids = [school_by_name[n] for n in enabled_names if n in school_by_name]
    banned_ids = [school_by_name[n] for n in banned_names if n in school_by_name]
    if schools.get("status") == "ok" and names and len(enabled_ids) == 8 and len(banned_ids) == 5:
        recommendation["mode"] = "full"
        recommendation["ranking"] = [
            {"name": hero["name"], "points": scored["score"]}
            for hero, scored in advisor.rank_candidates(names, enabled_ids, banned_ids)
        ]
    elif schools.get("status") == "partial" and names:
        # No banned set is known.  Do not invent one and do not apply ban
        # penalties; rank only against the confident enabled subset.
        ranked = []
        for name in names:
            hero, _matched = advisor.resolve_hero(name)
            if hero is None:
                continue
            scored = advisor.score_hero(hero, enabled_ids, [])
            ranked.append({"name": hero["name"], "points": round(float(scored["score"]), 1)})
        ranked.sort(key=lambda item: item["points"], reverse=True)
        recommendation = {"mode": "no_ban_penalty", "ranking": ranked, "global_top5": []}
    if not recommendation["global_top5"] and getattr(advisor, "heroes", None):
        top = sorted(advisor.heroes, key=lambda h: float(h.get("power", 0)), reverse=True)[:top_global]
        recommendation["global_top5"] = [[h["name"], round(float(h.get("power", 0)), 1)] for h in top]
    return {
        "session": recognition.get("session", {}),
        "schools": schools,
        "heroes": heroes,
        "recommendation": recommendation,
        "timings_ms": recognition.get("timings_ms", {}),
        "warnings": recognition.get("warnings", []),
    }
