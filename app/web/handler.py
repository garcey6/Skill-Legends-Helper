"""HTTP parsing, routing and response handling for the local console."""
from __future__ import annotations

import json
import mimetypes
import sys
import time
import traceback
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from typing import Any, Dict
from urllib.parse import parse_qs, unquote, urlparse

from .. import __version__
from ..config import ART_DIR, DATA_DIR, STATIC_DIR, SAMPLES_DIR, TEMPLATE_DIR, get_settings, load_json, user_dir
from ..kb.guides import coverage
from ..llm import generate_comment
from ..vision import imageops
from . import catalog
from .editor import GUIDE_TEMPLATE

MAX_BODY = 24 * 1024 * 1024


def _json_bytes(data: Any) -> bytes:
    return json.dumps(data, ensure_ascii=False).encode("utf-8")


def _mask_key(key: str) -> str:
    key = key or ""
    if len(key) <= 10:
        return ("*" * len(key)) if key else ""
    return key[:4] + "*" * 8 + key[-4:]


class Handler(BaseHTTPRequestHandler):
    server_version = "XuanJiAssistant/" + __version__
    protocol_version = "HTTP/1.1"

    # ------------------------------------------------------------- utilities
    def log_message(self, fmt: str, *args: Any) -> None:
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    def _send(self, status: int, body: bytes, content_type: str = "application/json; charset=utf-8") -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _json(self, data: Any, status: int = 200) -> None:
        self._send(status, _json_bytes(data))

    def _error(self, message: str, status: int = 400) -> None:
        self._json({"ok": False, "error": message}, status)

    def _body(self) -> Dict[str, Any]:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            return {}
        if length > MAX_BODY:
            self.close_connection = True
            raise ValueError("上传内容过大")
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8-sig"))
        except (ValueError, UnicodeDecodeError):
            raise ValueError("请求体不是合法的 JSON")
        if not isinstance(data, dict):
            raise ValueError("请求体必须是对象")
        return data

    # ------------------------------------------------------------------- GET
    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            if path in ("/", "/index.html"):
                return self._serve_file(STATIC_DIR / "index.html")
            if path == "/library":
                return self._serve_file(STATIC_DIR / "library.html")
            if path.startswith("/static/"):
                return self._serve_file(STATIC_DIR / unquote(path[len("/static/"):]))
            if path.startswith("/data/templates/heroes/"):
                filename = unquote(path.rsplit("/", 1)[1])
                portraits = user_dir() / "templates" / "heroes"
                if Path(filename).name == filename and filename.endswith(".png") and (portraits / filename).is_file():
                    return self._serve_file(portraits / filename)
            if path.startswith("/data/templates/"):
                rel = unquote(path[len("/data/templates/"):])
                return self._serve_file(TEMPLATE_DIR / rel)
            if path.startswith("/data/art/"):
                rel = unquote(path[len("/data/art/"):])
                return self._serve_file(ART_DIR / rel)
            runtime = self.server.runtime
            if path == "/api/live":
                view = runtime.live_view
                if view and [view["revision"]] == parse_qs(parsed.query).get("revision"):
                    return self._json({"ok": True, "unchanged": True, "theme": runtime.theme})
                return self._json({"ok": True, "view": view, "theme": runtime.theme})
            if path == "/api/status":
                return self._json({**catalog.status(runtime), "desktop": bool(self.server.overlay_trigger)})
            if path == "/api/art-check":
                return self._json(catalog.art_check())
            if path == "/api/catalog":
                return self._json(catalog.catalog(runtime.advisor))
            if path == "/api/heroes":
                return self._json(catalog.heroes(runtime.advisor))
            if path == "/api/hero":
                return self._hero(parsed.query)
            if path == "/api/cards":
                return self._json({"ok": True, **runtime.advisor.cards})
            if path == "/api/treasures":
                return self._json({"ok": True, **load_json(DATA_DIR / "treasures.json", {})})
            if path == "/api/rules":
                return self._json({"ok": True, "rules": load_json(DATA_DIR / "rules.json", {})})
            if path == "/api/guides":
                return self._guides(parsed.query)
            if path == "/api/guide":
                return self._guide(parsed.query)
            if path == "/api/settings":
                return self._settings_get()
            if path == "/api/health":
                return self._json({"ok": True, "time": time.time()})
            self._error("Not found", 404)
        except Exception as exc:  # pragma: no cover - defensive
            traceback.print_exc()
            self._error("服务器错误：%s" % exc, 500)

    def _serve_file(self, path: Path) -> None:
        try:
            resolved = path.resolve()
            allowed = any(
                resolved == root.resolve() or root.resolve() in resolved.parents
                for root in (STATIC_DIR, TEMPLATE_DIR, ART_DIR, user_dir() / "templates" / "heroes")
            )
            if not allowed or not resolved.is_file():
                self._error("File not found", 404)
                return
            body = resolved.read_bytes()
            ctype = "text/javascript" if resolved.suffix == ".js" else mimetypes.guess_type(str(resolved))[0]
            ctype = ctype or "application/octet-stream"
            if ctype.startswith("text/") or ctype in ("application/javascript",):
                ctype += "; charset=utf-8"
            self._send(200, body, ctype)
        except OSError:
            self._error("File not found", 404)

    def _hero(self, query: str) -> None:
        name = (parse_qs(query).get("name") or [""])[0].strip()
        detail = catalog.hero_detail(self.server.runtime.advisor, name)
        if detail is None:
            return self._error("未收录该英雄", 404)
        self._json({"ok": True, "hero": detail})

    def _guides(self, query: str) -> None:
        if parse_qs(query).get("hero"):
            return self._guide(query)
        adv = self.server.runtime.advisor
        rows = coverage(adv.heroes, adv.guides)
        self._json({"ok": True, "heroes": rows, "template": GUIDE_TEMPLATE})

    def _guide(self, query: str) -> None:
        hero = (parse_qs(query).get("hero") or [""])[0].strip()
        guide = self.server.runtime.advisor.guides.get(hero)
        if not guide:
            return self._json({"ok": True, "hero": hero, "content": "", "exists": False, "template": GUIDE_TEMPLATE})
        content = Path(guide.path).read_text(encoding="utf-8")
        self._json({"ok": True, "hero": hero, "content": content, "exists": True})

    def _settings_get(self) -> None:
        settings = get_settings()
        llm = dict(settings.get("llm", {}))
        llm["api_key"] = ""
        llm["api_key_masked"] = _mask_key(settings.get("llm", {}).get("api_key", ""))
        llm["api_key_set"] = bool(settings.get("llm", {}).get("api_key"))
        self._json({"ok": True, "llm": llm, "theme": settings["theme"]})

    # ------------------------------------------------------------------ POST
    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            # Drain even unused bodies so keep-alive requests stay in sync.
            body = self._body()
            if path == "/api/analyze":
                return self._analyze(body)
            if path == "/api/sample":
                return self._sample()
            if path == "/api/recommend":
                return self._recommend(body)
            if path == "/api/learn-hero":
                return self._learn_hero(body)
            if path == "/api/comment":
                return self._comment(body)
            if path == "/api/guide":
                return self._save_guide(body)
            if path == "/api/settings":
                return self._settings_post(body)
            if path == "/api/overlay/capture":
                callback = self.server.overlay_trigger
                if callback is None:
                    raise ValueError("浮窗助手未启动，请先运行 启动助手.bat")
                callback()
                return self._json({"ok": True})
            self._error("Not found", 404)
        except ValueError as exc:
            self._error(str(exc), 400)
        except Exception as exc:  # pragma: no cover - defensive
            traceback.print_exc()
            self._error("服务器错误：%s" % exc, 500)

    def do_PUT(self) -> None:
        self.do_POST()

    def _analyze(self, body: dict) -> None:
        data_url = body.get("image") or ""
        if not data_url:
            raise ValueError("缺少图片数据")
        raw = imageops.decode_data_url(data_url)
        image = imageops.open_image(raw)
        if image.width < 640 or image.height < 360:
            raise ValueError("图片分辨率过低，请上传完整游戏截图")
        result = self.server.runtime.analyze(image, debug=bool(body.get("debug")))
        result["ok"] = True
        self._json(result)

    def _sample(self) -> None:
        rec = self.server.runtime.recognizer
        path = SAMPLES_DIR / "draft_001.png"
        if not path.exists():
            raise ValueError("示例截图不存在")
        result = rec.analyze(imageops.open_image(path.read_bytes()), debug=False)
        result["ok"] = True
        self._json(result)

    def _recommend(self, body: dict) -> None:
        result = self.server.runtime.recommend_draft(body)
        self._json({"ok": True, **result})

    def _comment(self, body: dict) -> None:
        result = self.server.runtime.recommend_draft(body)
        self._json({"ok": True, "comment": generate_comment(get_settings(), result)})

    def _learn_hero(self, body: dict) -> None:
        name = (body.get("name") or "").strip()
        portrait = body.get("portrait") or ""
        if not name or not portrait:
            raise ValueError("缺少英雄名称或头像")
        hero = self.server.runtime.learn_hero(name, portrait)
        self._json({"ok": True, "hero": {"name": hero["name"], "id": hero["id"], "portrait": "/" + hero.get("portrait", "")}})

    def _save_guide(self, body: dict) -> None:
        hero = (body.get("hero") or "").strip()
        content = body.get("content") or ""
        if not hero:
            raise ValueError("缺少英雄名称")
        if len(content) > 200_000:
            raise ValueError("攻略内容过长")
        guide = self.server.runtime.save_guide(hero, content)
        self._json({"ok": True, "hero": guide.hero, "title": guide.title, "sections": len(guide.sections)})

    def _settings_post(self, body: dict) -> None:
        llm = body.get("llm") or {}
        if not isinstance(llm, dict):
            raise ValueError("llm 必须是对象")
        payload: Dict[str, Any] = {}
        if "enabled" in llm:
            payload["enabled"] = bool(llm["enabled"])
        if "base_url" in llm:
            payload["base_url"] = str(llm["base_url"]).strip()
        if "model" in llm:
            payload["model"] = str(llm["model"]).strip()
        if "api_key" in llm and str(llm["api_key"]).strip():
            payload["api_key"] = str(llm["api_key"]).strip()
        if llm.get("clear_api_key"):
            payload["api_key"] = ""
        changes = {"llm": payload}
        if "theme" in body:
            changes["theme"] = body["theme"]
        settings = self.server.runtime.save_settings(changes)
        self._json(
            {
                "ok": True,
                "theme": settings["theme"],
                "llm": {
                    "enabled": settings["llm"].get("enabled"),
                    "base_url": settings["llm"].get("base_url"),
                    "model": settings["llm"].get("model"),
                    "api_key_set": bool(settings["llm"].get("api_key")),
                    "api_key_masked": _mask_key(settings["llm"].get("api_key", "")),
                },
            }
        )
