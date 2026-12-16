import csv
import json
from collections import Counter
from pathlib import Path

import pytest

from tools.build_release import collect_release_files
from tools.build_treasures import build

DATA = Path(__file__).resolve().parents[1] / "data"


def test_treasure_catalog_matches_screenshots():
    with (DATA / "source/treasures.csv").open(encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    assert len(rows) == len({r["image"] for r in rows}) == 295
    assert len({r["sha256"] for r in rows}) == 293
    catalog = build(rows)
    assert catalog == json.loads((DATA / "treasures.json").read_text("utf-8"))
    effects = {t["name"]: t["effects"] for t in catalog["treasures"]}
    assert len(effects) == 113
    assert Counter(s for stages in effects.values() for s in stages) == {"1": 98, "2": 108, "3": 87}
    available = {t["name"]: t["available_stages"] for t in catalog["treasures"]}
    assert available == {name: sorted(stages) for name, stages in effects.items()}
    assert Counter(map(len, available.values())) == {1: 6, 2: 34, 3: 73}
    assert available["治疗药水"] == ["3"]
    assert available["愚人金块"] == ["2"]
    assert available["尸骨项链"] == ["1", "2"]
    assert effects["治疗药水"] == {"3": "回复12点玩家生命。"}
    assert "15金币" in effects["邪恶力量药剂"]["2"]
    assert "20金币" in effects["邪恶力量药剂"]["1"]
    assert "前4次" in effects["商店老板的信物"]["3"]
    assert "data/treasures.json" in {f.arcname for f in collect_release_files()}


def test_reject_conflicts_and_invalid_stages():
    row = dict(name="金币礼盒", stage="1", effect="获得300金币。")
    with pytest.raises(ValueError):
        build([row, dict(row, effect="获得400金币。")])
    with pytest.raises(ValueError):
        build([dict(row, stage="4")])
