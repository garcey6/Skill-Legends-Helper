"""Shared application state for one desktop session or standalone web server."""
from __future__ import annotations

from threading import Lock

from .kb.guides import Guide, save_guide
from .kb.recommend import Advisor
from .vision.recognizer import Recognizer


class Runtime:
    def __init__(self) -> None:
        self.advisor = Advisor()
        self.recognizer = Recognizer()
        self._write_lock = Lock()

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
