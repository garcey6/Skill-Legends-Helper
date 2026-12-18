"""Shared application state for one desktop session or standalone web server."""
from __future__ import annotations

from threading import Lock

import numpy as np

from . import config
from .recognition import load_assets
from .vision.imageops import image_to_data_url
from .vision.pipeline import recognize_rois

from .kb.guides import Guide, save_guide
from .kb.recommend import Advisor
from .vision.recognizer import Recognizer


class Runtime:
    def __init__(self) -> None:
        self.advisor = Advisor()
        self.recognizer = Recognizer()
        self.live_view = None
        self.theme = config.get_settings()["theme"]
        self._assets = None
        self._write_lock = Lock()

    def save_settings(self, changes: dict) -> dict:
        with self._write_lock:
            settings = config.save_settings(changes)
            self.theme = settings["theme"]
            return settings

    def analyze(self, image, debug=False):
        """Fall back to live nameplates and books on screenshots without the expanded panel."""
        result = self.recognizer.analyze(image, debug=debug)
        if result["diagnostics"]["panel_found"]:
            return result
        if self._assets is None:
            self._assets = load_assets(advisor=self.advisor)
        assets = self._assets
        layout = assets["layout"]
        bundle = assets["cache"].for_width(image.width)

        def crop(key):
            x, right, y, bottom = layout["rois"][key]
            return np.asarray(image.crop((round(x*image.width), round(y*image.height),
                                          round(right*image.width), round(bottom*image.height))).convert("RGB"))

        live = recognize_rois(crop("icons"), crop("nameplates"), image.size, layout,
                              bundle.school_matcher, bundle.glyph_matcher, bundle.ocr_matcher)
        candidates = live["heroes"]["candidates"]
        if live["schools"]["status"] != "ok" or not any(c["name"] for c in candidates):
            return result

        result["heroes"] = [dict(slot=i, name=c["name"], confidence=c["score"], portrait="")
                            for i, c in enumerate(candidates)]
        result["schools"] = {
            key: [self.advisor.school_by_id[assets["school_by_name"][name]] for name in live["schools"][key]]
            for key in ("enabled", "banned")
        }
        result["diagnostics"].update(matched_heroes=sum(bool(c["name"]) for c in candidates),
                                     schools=13, nameplates=len(candidates), method="books")
        result["image"]["preview"] = image_to_data_url(image.convert("RGB"), "JPEG", max_width=1400, quality=86)
        result["warnings"] = live["warnings"]
        return result

    def save_guide(self, name: str, content: str) -> Guide:
        with self._write_lock:
            if name not in self.advisor.hero_by_name:
                raise ValueError("未收录该英雄")
            guide = save_guide(name, content)
            # Readers finish with the old snapshot while the new index is built.
            self.advisor = Advisor()
            return guide

    def learn_hero(self, name: str, portrait: str) -> dict:
        with self._write_lock:
            recognizer = Recognizer()
            hero = recognizer.learn_hero(name, portrait)
            self.recognizer = recognizer
            self.advisor = Advisor()
            return hero

    def recommend_draft(self, body: dict) -> dict:
        heroes = body.get("heroes")
        enabled = body.get("enabled")
        banned = body.get("banned", [])
        advisor = self.advisor
        if not isinstance(heroes, list) or not heroes or not all(isinstance(h, str) and h.strip() for h in heroes):
            raise ValueError("请至少选择一个英雄")
        for group in (enabled, banned):
            if not isinstance(group, list) or not all(isinstance(s, str) and s in advisor.school_by_id for s in group):
                raise ValueError("流派列表无效")
        if len(enabled) != 8 or len(set(enabled)) != 8:
            raise ValueError("请选择 8 个不同的启用流派")
        remaining = [sid for sid in advisor.school_by_id if sid not in enabled]
        if banned and sorted(banned) != sorted(remaining):
            raise ValueError("禁用流派与启用流派不匹配")
        return advisor.recommend(heroes, enabled, banned or remaining)
