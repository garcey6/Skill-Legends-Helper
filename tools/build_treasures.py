"""从已核对的宝物截图清单生成离线图鉴，每个宝物仅在清单指定的阶段出现。"""
import csv
import json
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data"
STAGES = [
    {"id": "1", "name": "第一阶段", "round": None, "timing": "选完英雄后立即选取"},
    {"id": "2", "name": "第二阶段", "round": 5, "timing": "第5回合"},
    {"id": "3", "name": "第三阶段", "round": 10, "timing": "第10回合"},
]


def build(rows):
    treasures = {}
    stages = {s["id"] for s in STAGES}
    for row in rows:
        name, stage, effect = (row[k].strip() for k in ("name", "stage", "effect"))
        if not name or stage not in stages or not effect:
            raise ValueError(f"宝物记录不完整或阶段无效 {name} / {stage}")
        effects = treasures.setdefault(name, {})
        if effects.setdefault(stage, effect) != effect:
            raise ValueError(f"宝物效果冲突 {name} / {stage}")
    return {
        "choices": {"normal": 3, "pass": 4},
        "stages": STAGES,
        "treasures": [{"name": name, "available_stages": sorted(effects), "effects": dict(sorted(effects.items()))}
                      for name, effects in treasures.items()],
    }


if __name__ == "__main__":
    with (DATA / "source/treasures.csv").open(encoding="utf-8-sig", newline="") as file:
        catalog = build(csv.DictReader(file))
    (DATA / "treasures.json").write_text(
        json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    print(f"已生成 {len(catalog['treasures'])} 种宝物")
