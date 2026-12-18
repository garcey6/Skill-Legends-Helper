import base64
import http.client
import json
import threading
import tempfile
from unittest.mock import patch
from urllib.parse import urlencode
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from app.server import create_server

ROOT = Path(__file__).resolve().parent.parent
SAMPLE = ROOT / "samples" / "draft_001.png"


class ApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        profile = tempfile.TemporaryDirectory()
        cls.addClassCleanup(profile.cleanup)
        env = patch.dict("os.environ", {"APPDATA": profile.name})
        env.start()
        cls.addClassCleanup(env.stop)
        cls.httpd, port = create_server(port=0)
        cls.port = port
        cls.base = "http://127.0.0.1:%d" % port
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.thread.join(timeout=3)

    def _request(self, method, path, payload=None):
        data = None
        headers = {}
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(self.base + path, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def test_status(self):
        status, data = self._request("GET", "/api/status")
        self.assertEqual(status, 200)
        self.assertTrue(data["ok"])
        from app import __version__
        self.assertEqual(data["version"], __version__)
        self.assertEqual(data["schools"], 13)
        self.assertGreaterEqual(data["guides"], 8)

    def test_art_check_is_independent_of_theme(self):
        status, data = self._request("GET", "/api/art-check")
        self.assertEqual(status, 200)
        self.assertNotIn("theme", data)

    def test_theme_settings_and_live_sync(self):
        status, _ = self._request("POST", "/api/settings", {"theme": "09"})
        self.assertEqual(status, 400)
        for theme in ("07", "04"):
            status, data = self._request("POST", "/api/settings", {"theme": theme})
            self.assertEqual(status, 200)
            self.assertEqual(data["theme"], theme)
            for path in ("/api/status", "/api/live", "/api/settings"):
                self.assertEqual(self._request("GET", path)[1]["theme"], theme)

    def test_sample_and_recommend(self):
        status, sample = self._request("POST", "/api/sample", {})
        self.assertEqual(status, 200)
        self.assertEqual([h["name"] for h in sample["heroes"]], ["森林游侠", "神秘法师", "魔镜"])
        payload = {
            "heroes": [h["name"] for h in sample["heroes"]],
            "enabled": [s["id"] for s in sample["schools"]["enabled"]],
            "banned": [s["id"] for s in sample["schools"]["banned"]],
        }
        status, rec = self._request("POST", "/api/recommend", payload)
        self.assertEqual(status, 200)
        self.assertEqual(rec["recommendations"][0]["name"], "神秘法师")
        self.assertEqual(len(rec["recommendations"][0]["evidence"]), 3)

    def test_analyze_base64(self):
        raw = base64.b64encode(SAMPLE.read_bytes()).decode("ascii")
        status, data = self._request("POST", "/api/analyze", {"image": "data:image/png;base64," + raw})
        self.assertEqual(status, 200)
        self.assertEqual(len(data["schools"]["enabled"]), 8)
        self.assertTrue(data["image"]["preview"].startswith("data:image/jpeg;base64,"))

    def test_recommend_validation(self):
        status, data = self._request("POST", "/api/recommend", {"heroes": ["神秘法师"], "enabled": ["basic"]})
        self.assertEqual(status, 400)
        self.assertIn("8", data["error"])

    def test_static_index(self):
        with urllib.request.urlopen(self.base + "/", timeout=10) as resp:
            body = resp.read().decode("utf-8")
        self.assertIn("选技大乱斗", body)
        self.assertIn("/static/app.js", body)
        self.assertIn("/library", body)

    def test_console_and_library_load_shared_module(self):
        for page, script in (("/", "app"), ("/library", "library")):
            with urllib.request.urlopen(self.base + page, timeout=10) as resp:
                self.assertIn(f'type="module" src="/static/{script}.js"', resp.read().decode())
            with urllib.request.urlopen(self.base + f"/static/{script}.js", timeout=10) as resp:
                self.assertIn('from "./shared.js"', resp.read().decode())
        with urllib.request.urlopen(self.base + "/static/shared.js", timeout=10) as resp:
            self.assertIn("javascript", resp.headers.get_content_type())

    def test_library_page_and_data(self):
        with urllib.request.urlopen(self.base + "/library", timeout=10) as resp:
            body = resp.read().decode("utf-8")
        self.assertIn("英雄图鉴", body)
        self.assertIn("/static/library.js", body)

        status, data = self._request("GET", "/api/heroes")
        self.assertEqual(status, 200)
        self.assertEqual(len(data["heroes"]), 62)
        self.assertEqual(len(data["schools"]), 13)
        self.assertEqual(data["meta"]["cards"], 156)
        hero = next(h for h in data["heroes"] if h["name"] == "神秘法师")
        self.assertTrue(hero["core_cards"])
        self.assertEqual(len(hero["stats"]), 6)
        self.assertTrue(hero["art"].startswith("/data/art/heroes/"))
        self.assertTrue(hero["talent_icon"].startswith("/data/art/skills/"))

        with urllib.request.urlopen(self.base + hero["art"], timeout=10) as resp:
            self.assertEqual(resp.status, 200)
            self.assertEqual(resp.headers.get_content_type(), "image/png")

        status, cards = self._request("GET", "/api/cards")
        self.assertEqual(status, 200)
        self.assertEqual(len(cards["cards"]), 156)
        self.assertTrue(cards["cards"][0]["desc"])

        status, rules = self._request("GET", "/api/rules")
        self.assertEqual(status, 200)
        self.assertTrue(rules["rules"]["attributes"])

        status, art = self._request("GET", "/api/art-check")
        self.assertEqual(status, 200)
        self.assertTrue(art["ok"])
        self.assertEqual(art["heroes"], 62)
        self.assertEqual(art["missing"], [])
        for name in ("野狼猎手", "部落战魂"):
            hero = next(h for h in data["heroes"] if h["name"] == name)
            self.assertTrue(hero["has_guide"])
            self.assertGreater(hero["power"], 70)
            self.assertEqual(len(hero["stats"]), 6)
            for key in ("art", "talent_icon", "ultimate_icon"):
                self.assertTrue(hero[key].startswith("/data/art/"))
                with urllib.request.urlopen(self.base + hero[key], timeout=5) as image:
                    self.assertEqual(image.headers.get_content_type(), "image/png")
            self.assertEqual(hero["schools"], [])
            self.assertEqual(hero["core_cards"], [])
        self.assertEqual(art["art"], 62)
        self.assertEqual(art["talent_icon"], 62)
        self.assertEqual(art["ultimate_icon"], 62)
        self.assertEqual(data["meta"]["art"], 62)

    def test_treasure_stages(self):
        status, data = self._request("GET", "/api/treasures")
        self.assertEqual(status, 200)
        self.assertEqual(data["choices"], {"normal": 3, "pass": 4})
        self.assertEqual([s["round"] for s in data["stages"]], [None, 5, 10])
        gems = next(t for t in data["treasures"] if t["name"] == "鲜血宝石")
        for stage, amount in enumerate((500, 600, 700), 1):
            self.assertIn(str(amount) + "金币", gems["effects"][str(stage)])

    def test_overlay_trigger_requires_agent(self):
        status, data = self._request("POST", "/api/overlay/capture", {})
        self.assertEqual(status, 400)
        self.assertIn("浮窗", data["error"])
        calls = []
        with patch.object(self.httpd, "overlay_trigger", lambda: calls.append(1)):
            status, data = self._request("POST", "/api/overlay/capture", {})
            self.assertEqual(status, 200)
            self.assertTrue(data["ok"])
            self.assertEqual(calls, [1])

    def test_invalid_drafts_cannot_fill_in_missing_schools(self):
        for endpoint in ("/api/recommend", "/api/comment"):
            status, error = self._request("POST", endpoint, {"heroes": ["魔镜"], "enabled": ["basic"] * 8})
            self.assertEqual(status, 400)
            self.assertIn("流派", error["error"])

    def test_guide_read_is_confined_to_registered_heroes(self):
        status, data = self._request("GET", "/api/guide?hero=../../README")
        self.assertEqual(status, 200)
        self.assertFalse(data["exists"])

    def test_saved_guide_reaches_desktop_runtime_and_editor(self):
        from app.runtime import Runtime
        runtime = Runtime()
        server, port = create_server(port=0, runtime=runtime)
        self.addCleanup(server.server_close)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        self.addCleanup(worker.join, 3)
        self.addCleanup(server.shutdown)
        guide = "## 一句话结论\n优先确认精灵存活。\n\n## 开局抓牌顺序\n- 先补能量。"
        with patch.object(self, "base", f"http://127.0.0.1:{port}"):
            status, _ = self._request("POST", "/api/guide", {"hero": "神秘法师", "content": guide})
            self.assertEqual(status, 200)
            status, result = self._request("GET", "/api/guide?" + urlencode({"hero": "神秘法师"}))
            self.assertIn(guide, result["content"])
            status, rows = self._request("GET", "/api/guides")
            self.assertEqual(len(rows["heroes"]), 62)
            card = runtime.advisor.recommend(["神秘法师"], ["ultimate"], [])["recommendations"][0]
            self.assertIn("先补能量。", card["build"]["steps"])
            self.assertIn("优先确认精灵存活。", card["reasons"])

    def test_keep_alive_body_drain(self):
        """A POST with an ignored body must not poison the next request."""
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        try:
            conn.request("POST", "/api/sample", body=b"{}", headers={"Content-Type": "application/json"})
            response = conn.getresponse()
            sample = json.loads(response.read().decode("utf-8"))
            self.assertEqual(response.status, 200)
            self.assertEqual(len(sample["heroes"]), 3)

            payload = json.dumps(
                {
                    "heroes": [h["name"] for h in sample["heroes"]],
                    "enabled": [s["id"] for s in sample["schools"]["enabled"]],
                    "banned": [s["id"] for s in sample["schools"]["banned"]],
                }
            ).encode("utf-8")
            conn.request("POST", "/api/recommend", body=payload, headers={"Content-Type": "application/json"})
            response = conn.getresponse()
            data = json.loads(response.read().decode("utf-8"))
            self.assertEqual(response.status, 200)
            self.assertEqual(data["recommendations"][0]["name"], "神秘法师")
        finally:
            conn.close()


if __name__ == "__main__":
    unittest.main()
