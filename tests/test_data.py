import json
import unittest
from pathlib import Path

from PIL import Image

from app.kb.guides import load_guides
from app.kb.recommend import Advisor

ROOT = Path(__file__).resolve().parent.parent


class GameDataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.advisor = Advisor()

    def test_counts(self):
        self.assertEqual(len(self.advisor.heroes), 62)
        self.assertEqual(len(self.advisor.cards.get("cards", [])), 156)
        self.assertEqual(len(self.advisor.schools), 13)

    def test_announcement_heroes(self):
        wolf, _ = self.advisor.resolve_hero("野狼猎手")
        soul, _ = self.advisor.resolve_hero("部落战魂")
        self.assertIn("20+胜利场次*10", wolf["talent"])
        self.assertIn("60金币", wolf["talent"])
        self.assertIn("眩晕2秒", wolf["ultimate"])
        self.assertIn("无法普攻、闪避、释放大招", wolf["ultimate"])
        self.assertIn("增加1点", soul["talent"])
        self.assertIn("50%", soul["talent"])
        self.assertIn("不减少玩家伤害", soul["talent"])
        self.assertIn("200+玩家伤害*40", soul["ultimate"])
        fields = ("hp", "attack", "attack_speed", "energy_regen", "dodge", "crit")
        self.assertEqual(wolf["stats"], dict(zip(fields, (1200, 26, 2.2, 9, 15, 17))))
        self.assertEqual(soul["stats"], dict(zip(fields, (1200, 21, 2.4, 10, 17, 14))))
        for hero, power in ((wolf, 79.8), (soul, 77.8)):
            self.assertEqual(hero["power"], power)
            self.assertEqual(hero["tier"], "B")
            self.assertEqual(hero["tier_source"], "面板估算")
            guide = self.advisor.guides[hero["name"]].body
            self.assertIn(hero["talent"], guide)
            self.assertIn(hero["ultimate"], guide)
            card = self.advisor.recommend([hero["name"]], list(hero["schools"]), [])["recommendations"][0]
            self.assertEqual(card["breakdown"]["base"], power)
            self.assertNotIn("面板待补", "".join(card["risks"]))
            self.assertNotIn("面板待补", guide)
            self.assertIn("无推荐流派", guide)
            self.assertEqual(hero["schools"], {})
            self.assertEqual(card["breakdown"]["environment"], 55)
            self.assertNotIn("建议换人", "".join(card["build"]["steps"]))
            self.assertTrue(card["build"]["steps"])

    def test_no_school_hints_in_close_draft(self):
        from unittest.mock import patch
        from PIL import ImageDraw
        from app.overlay.render import render_result

        result = self.advisor.recommend(["野狼猎手", "部落战魂"], list(self.advisor.school_by_id)[:8], [])
        self.assertNotIn("主系", result["verdict"])
        with patch.object(ImageDraw.ImageDraw, "text", autospec=True) as draw:
            self.assertEqual(render_result(result).width, 620)
        labels = [call.args[2] for call in draw.call_args_list]
        self.assertNotIn("优先围绕主系抓取", labels)
        self.assertNotIn("暂无卡牌数据", labels)

    def test_announcement_changes_reach_the_guide_and_draft(self):
        adv = self.advisor
        joker, _ = adv.resolve_hero("鬼牌·希科")
        self.assertEqual(joker["name"], "鬼牌希科")
        self.assertEqual(joker["stats"]["hp"], 1100)
        self.assertIn("1100", adv.guides["鬼牌希科"].body)
        sword = adv.hero_by_name["疾影剑卫"]
        self.assertIn("每过2秒", sword["talent"])
        self.assertIn("20+自身周期技能数*10", sword["talent"])
        self.assertNotIn("3秒", sword["summary"].replace(" ", ""))
        mage = adv.hero_by_name["星界法师"]
        self.assertIn("能量扩张", mage["talent"])
        self.assertIn("每次施加易伤时，回复2点能量", mage["talent"])
        self.assertIn("vulnerable", mage["schools"])
        for text in (mage["summary"], adv.guides["星界法师"].body):
            self.assertNotIn("受到魔法伤害", text)
            self.assertNotIn("敌方法伤", text)
        tiger = adv.hero_by_name["白虎射手"]
        self.assertNotIn("ultimate", tiger["schools"])
        self.assertIn("释放大招", tiger["talent"])
        card = adv.recommend(["白虎射手"], ["basic", "haste", "ultimate"], [])["recommendations"][0]
        self.assertEqual(card["build"]["schools"], ["普攻流", "急速流"])

    def test_school_metadata(self):
        by_name = {s["name"]: s for s in self.advisor.schools}
        self.assertEqual(by_name["中毒流"]["faction_id"], 7)
        self.assertIn("0.7", by_name["中毒流"]["mechanics"])
        self.assertEqual(by_name["精灵流"]["faction_id"], 11)

    def test_hero_stats_and_skills(self):
        hero, _ = self.advisor.resolve_hero("神秘法师")
        self.assertEqual(hero["stats"]["hp"], 1100)
        self.assertEqual(hero["stats"]["energy_regen"], 15)
        self.assertIn("大招", hero["talent"])
        self.assertIn("法球", hero["ultimate"])
        mirror, _ = self.advisor.resolve_hero("魔镜")
        self.assertEqual(mirror["stats"]["attack"], 26)
        self.assertEqual(mirror["stats"]["attack_speed"], 0)

    def test_cards_are_rendered(self):
        cards = {c["id"]: c for c in self.advisor.cards["cards"]}
        self.assertIn("中毒", cards[102]["desc"])
        self.assertEqual(cards[102]["factions"], ["普攻流", "中毒流"])
        self.assertTrue(cards[110]["scaled_values"])
        self.assertIn("12", cards[110]["desc"])

    def test_core_cards(self):
        hero, _ = self.advisor.resolve_hero("神秘法师")
        cards = self.advisor.core_cards(hero)
        self.assertGreaterEqual(len(cards), 5)
        names = [c["name"] for c in cards]
        self.assertTrue(any(c["rarity"] == 3 for c in cards))
        self.assertTrue(any(c["name"] in {"先发制人", "双子精灵", "弦月圣痕"} for c in cards))
        hero_schools = set(hero["schools"])
        for card in cards:
            self.assertTrue(set(card["factions"]) & {self.advisor.school_by_id[s]["name"] for s in hero_schools})

    def test_art_and_skill_icons(self):
        for hero in self.advisor.heroes:
            for key, size in (("art", (300, 300)), ("talent_icon", (128, 128)), ("ultimate_icon", (128, 128))):
                value = hero.get(key)
                self.assertTrue(value, "%s missing %s" % (hero["name"], key))
                path = ROOT / value
                self.assertTrue(path.exists(), "%s missing file %s" % (hero["name"], path))
                with Image.open(path) as image:
                    self.assertEqual(image.size, size)
                    if hero["name"] in ("野狼猎手", "部落战魂") and key != "art":
                        self.assertEqual(image.mode, "RGBA")
                        self.assertEqual(image.getpixel((0, 0))[3], 0)
                        self.assertEqual(image.getpixel((64, 64))[3], 255)
                        self.assertIn(hero["id"], value)
            with Image.open(ROOT / hero["art"]) as image:
                self.assertEqual(image.mode, "RGB")
            with Image.open(ROOT / hero["talent_icon"]) as image:
                self.assertEqual(image.mode, "RGBA")

    def test_asset_name_aliases(self):
        for name, alias in (("渣客鼠王", "渣克鼠王"), ("炼金术士", "炼金术师"), ("月隐猎手", "月影猎手")):
            hero, _ = self.advisor.resolve_hero(alias)
            self.assertIsNotNone(hero)
            self.assertEqual(hero["name"], name)

    def test_guide_migrated(self):
        guides = load_guides()
        self.assertIn("熊猫武士", guides)
        self.assertNotIn("熊猫", guides)

    def test_json_files_exist(self):
        for name in ("heroes.json", "cards.json", "schools.json", "rules.json"):
            path = ROOT / "data" / name
            self.assertTrue(path.exists(), name)
            json.loads(path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
