"""Read-only base roster with a per-user manual portrait layer."""
from __future__ import annotations

from datetime import date
from pathlib import Path
from uuid import uuid4

from .config import BASE_DIR, HEROES_PATH, load_json, save_json, user_dir, write_atomic


def load_heroes() -> list[dict]:
    heroes = {h["name"]: h for h in load_json(HEROES_PATH, {}).get("heroes", [])}
    for name, entry in load_json(user_dir() / "learned_heroes.json", {}).items():
        if name in heroes:
            heroes[name].update(portrait=entry["portrait"], updated=entry["updated"])
        else:
            heroes[name] = entry
    return list(heroes.values())


def portrait_path(relative: str) -> Path:
    path = Path(relative)
    if path.parent == Path("data/templates/heroes"):
        learned = user_dir() / "templates" / "heroes" / path.name
        if learned.is_file():
            return learned
    return BASE_DIR / path


def save_portrait(name: str, hero: dict | None, png: bytes) -> dict:
    path = user_dir() / "learned_heroes.json"
    records = load_json(path, {})
    if hero is None:
        hero = {
            "id": "user_" + uuid4().hex, "name": name, "aliases": [],
            "role": "待补充", "difficulty": 2, "tier": "B", "power": 70,
            "schools": {}, "weak_to": [], "summary": "用户标注的英雄，尚未录入攻略。",
            "source": "用户标注",
        }
    filename = hero["id"] + ".png"
    write_atomic(user_dir() / "templates" / "heroes" / filename, png)
    saved = dict(hero, portrait="data/templates/heroes/" + filename, updated=date.today().isoformat())
    records[saved["name"]] = saved
    save_json(path, records)
    return saved
