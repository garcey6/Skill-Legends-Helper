"""Coordinate the HUD, hotkeys, live sampler and the shared offline runtime."""
from __future__ import annotations

import argparse
import os
import queue
import threading
import time
import traceback
import webbrowser
from typing import Any, Callable, Dict, List, Optional

from ..config import DATA_DIR, DEFAULT_THEME, guide_editor_url, load_json, user_dir
from ..live.sampler import LiveSampler
from ..live.stability import roi_overlap_rects
from ..live.win32src import WindowFrameSource
from ..overlay import capture
from ..overlay.debug import DebugOverlay
from ..overlay.hotkey import HotkeyManager, KeyWatcher, choose_hotkeys
from ..overlay.hud import Hud
from ..overlay.render import render_error, render_guide, render_loading, render_ready, render_result
from ..recognition import load_assets
from ..runtime import Runtime
from ..vision.assets import AssetCache, reference_width
from ..vision.debugframe import build_debug_frame

# A single unstable probe frame is normal (animations, cursor, menu fades).
# Keep the analysis card visible until the draft has really been gone for a
# while; otherwise the HUD alternates between result and "ready" cards.
LIVE_READY_GRACE_SECONDS = 4.0


def hero_warning(candidates: List[Dict[str, Any]]) -> str:
    missing = sum(1 for candidate in candidates if not candidate.get("name"))
    return "有 %d 个英雄未识别" % missing if missing else ""


class Agent:
    theme = DEFAULT_THEME
    _expanded = False

    def __init__(self, args: argparse.Namespace, *, wake_requested: Callable[[], bool] = lambda: False) -> None:
        self.wake_requested = wake_requested
        self.args = args
        self.hotkeys_cfg = choose_hotkeys(args)
        self.capture_key = self.hotkeys_cfg["capture"]
        self.toggle_key = self.hotkeys_cfg["toggle"]
        self.quit_key = self.hotkeys_cfg["quit"]
        self.debug_key = self.hotkeys_cfg.get("debug", "Alt+D")
        self.debug_enabled = bool(getattr(args, "debug", False))
        self.debug_overlay: Optional[DebugOverlay] = None
        self._debug_closing_from_toggle = False
        self._last_debug_result: Optional[Dict[str, Any]] = None
        self._last_debug_at = 0.0
        self.hud = Hud(
            alpha=args.alpha,
            scale=(args.hud_scale or None),
            capture_key=self.capture_key,
            toggle_key=self.toggle_key,
            quit_key=self.quit_key,
            settings_command=self.open_guide_editor,
        )
        self.runtime = Runtime()
        self.hud.theme = self.theme = self.runtime.theme
        self.hud.action_command = self._select_hero
        self._draft = None
        self._selected = None
        self._first_treasures = {t["name"]: t["effects"]["1"] for t in
                                 load_json(DATA_DIR / "treasures.json", {}).get("treasures", [])
                                 if "1" in t["available_stages"]}
        self.live_queue: "queue.Queue[Any]" = queue.Queue()
        self.live_sampler: Optional[LiveSampler] = None
        self.live_source: Optional[WindowFrameSource] = None
        self.live_layout: Dict[str, Any] = {}
        self.live_school_matcher = None
        self.live_glyph_matcher = None
        self.live_ocr_matcher = None
        self.live_asset_cache: Optional[AssetCache] = None
        self.live_assets = None
        self.live_school_by_name: Dict[str, str] = {}
        self._live_has_result = False
        self._live_ready_since: Optional[float] = None
        self._live_last_image = None
        self._auto_hud_hidden = False
        self._capture_gate = threading.Event()
        self.events: "queue.Queue[str]" = queue.Queue()
        self.hotkeys = HotkeyManager(
            self.events,
            capture=self.capture_key,
            toggle=self.toggle_key,
            quit_combo=self.quit_key,
            debug=self.debug_key,
        )
        self.watchers = {
            "capture": KeyWatcher(self.capture_key),
            "toggle": KeyWatcher(self.toggle_key),
            "quit": KeyWatcher(self.quit_key),
            "debug": KeyWatcher(self.debug_key),
        }
        self._last_dispatch: Dict[str, float] = {}
        self.server_url = "http://127.0.0.1:%d" % args.port
        self.httpd = None
        self.last_game_hwnd: Optional[int] = None
        self.busy = False
        self.running = True
        self._closed = False

    # ------------------------------------------------------------------ setup
    def start_auto(self) -> None:
        if self.args.no_auto:
            return
        try:
            assets = load_assets(advisor=self.runtime.advisor)
            self.live_layout = assets["layout"]
            self.live_asset_cache = assets["cache"]
            self.live_assets = self.live_asset_cache.for_width(reference_width(self.live_layout))
            self.live_school_matcher = self.live_assets.school_matcher
            self.live_glyph_matcher = self.live_assets.glyph_matcher
            self.live_ocr_matcher = self.live_assets.ocr_matcher
            self.live_school_by_name = assets["school_by_name"]
            if self.live_ocr_matcher is not None and not self.live_ocr_matcher.available:
                print("OCR 不可用，改用字模兜底：%s" % self.live_ocr_matcher.error, flush=True)
            print(
                "模板分组：%s（参考宽度 %dpx）"
                % (self.live_assets.group.id, reference_width(self.live_layout)),
                flush=True,
            )
        except Exception as exc:
            print("自动识别不可用：%s" % exc, flush=True)
            return
        self.live_source = WindowFrameSource()
        self.live_sampler = LiveSampler(
            self.live_source,
            self.live_layout,
            self.live_school_matcher,
            self.live_glyph_matcher,
            lambda state, result: self.live_queue.put((state, result)),
            ocr_matcher=self.live_ocr_matcher,
            asset_provider=self._live_assets_for_width,
            before_capture=self._before_live_capture,
            after_capture=self._after_live_capture,
            mask_provider=self._live_mask_rects,
        )
        self.live_sampler.treasure_names = set(self._first_treasures)
        self.live_sampler.start()
        print("自动识别已开启：进入选人界面后无需按键。", flush=True)

    def _live_assets_for_width(self, client_width: int):
        if self.live_asset_cache is None:
            return self.live_assets
        bundle = self.live_asset_cache.for_width(client_width)
        self.live_assets = bundle
        return bundle

    def _live_mask_rects(self, client_w: int, client_h: int, roi: tuple) -> list:
        """Ignore the part of the icon ROI currently covered by the HUD.

        The HUD is topmost and is restored before probing, while the last
        accepted icon strip was captured with it hidden.  Without this mask the
        overlap alone looks like a draft change, so the sampler would hide and
        restore the HUD forever.
        """
        hud = getattr(self, "hud", None)
        if hud is None or not getattr(hud, "visible", False):
            return []
        overlay = hud.screen_rect()
        if overlay is None:
            return []
        hwnd = getattr(self.live_source, "hwnd", None) or getattr(self, "last_game_hwnd", None)
        if not hwnd:
            return []
        try:
            box = capture.client_box(hwnd)
        except Exception:
            return []
        return roi_overlap_rects(
            roi,
            (client_w, client_h),
            (int(box[0]), int(box[1])),
            overlay,
        )

    def _before_live_capture(self) -> None:
        """Hide the overlay before the 5-frame ROI aggregate (Tk thread hop)."""
        if not self.hud.visible:
            return
        self._capture_gate.clear()
        try:
            self.hud.root.after(0, self._hide_live_for_capture)
        except Exception:
            self._capture_gate.set()
            return
        self._capture_gate.wait(0.30)

    def _hide_live_for_capture(self) -> None:
        if self.hud.visible:
            self.hud.hide()
            self._auto_hud_hidden = True
        self._capture_gate.set()

    def _after_live_capture(self) -> None:
        try:
            self.hud.root.after(0, self._restore_live_after_capture)
        except Exception:
            pass

    def _restore_live_after_capture(self) -> None:
        if not self._auto_hud_hidden:
            return
        self._auto_hud_hidden = False
        if self.hud.visible:
            return
        if self.hud.last_source is not None:
            self.hud.show(self.hud.last_source, self.last_game_hwnd)
        else:
            self.hud.show_ready(self.server_url)

    def open_guide_editor(self) -> None:
        """Open the local console directly on the custom guide editor."""
        if self.httpd is None:
            print("攻略库网页未启动（--no-server），无法打开。", flush=True)
            return
        url = guide_editor_url(self.server_url)
        try:
            webbrowser.open(url)
        except Exception as exc:
            print("打开攻略库失败：%s（可手动访问 %s）" % (exc, url), flush=True)

    def start_server(self) -> None:
        if self.args.no_server:
            return
        try:
            from ..server import create_server

            httpd, _ = create_server(
                port=self.args.port, runtime=self.runtime, overlay_trigger=lambda: self.events.put("capture")
            )
            self.httpd = httpd
            self.server_url = httpd.publish_url()
            threading.Thread(target=httpd.serve_forever, daemon=True, name="control-panel").start()
            print("设置与攻略库：%s" % self.server_url, flush=True)
        except Exception as exc:
            print("网页控制台不可用：%s" % exc, flush=True)

    def run(self) -> None:
        self.hotkeys.start()
        for error in self.hotkeys.errors:
            print("热键提示：%s" % error, flush=True)
        print("=" * 58, flush=True)
        print(" 选技大乱斗 · 浮窗助手", flush=True)
        print(" %s 识别    %s 显示/隐藏    %s 退出    %s 调试浮层" % (
            self.capture_key, self.toggle_key, self.quit_key, self.debug_key
        ), flush=True)
        requested = (
            self.args.capture_key,
            self.args.toggle_key,
            self.args.quit_key,
            getattr(self.args, "debug_key", "Alt+D"),
        )
        actual = (self.capture_key, self.toggle_key, self.quit_key, self.debug_key)
        if requested != actual:
            print(" （%s 被其他程序占用，已自动换键；可在 bat 里改回）" % ", ".join(requested), flush=True)
        print(" 浮窗常驻，可按住标题栏空白处拖动；%s 负责隐藏。" % self.toggle_key, flush=True)
        print(" 游戏建议使用「无边框窗口」模式；独占全屏无法显示浮窗。", flush=True)
        print("=" * 58, flush=True)
        self.start_server()
        if not self.args.no_ready:
            self.hud.show_ready(self.server_url)
        self.start_auto()
        self.hud.root.after(50, self.poll)
        try:
            self.hud.root.mainloop()
        except KeyboardInterrupt:
            pass
        finally:
            self.shutdown()

    # ------------------------------------------------------------------- loop
    def reveal(self) -> None:
        if self.debug_enabled:
            self._toggle_debug()
        elif not self.hud.visible:
            self._restore_hud_after_debug()
        self.hud.root.lift()

    def poll(self) -> None:
        if self.wake_requested():
            self.reveal()
        self._sync_theme()
        for action, watcher in self.watchers.items():
            try:
                if watcher.pressed():
                    self.events.put(action)
            except Exception:
                pass
        try:
            while True:
                self.dispatch(self.events.get_nowait())
                if not self.running:
                    return
        except queue.Empty:
            pass
        try:
            while True:
                state, result = self.live_queue.get_nowait()
                self._handle_live(state, result)
                if not self.running:
                    return
        except queue.Empty:
            pass
        if self.running:
            self.hud.root.after(50, self.poll)

    def _capture_debug_image(self):
        hwnd = getattr(self.live_source, "hwnd", None) or self.last_game_hwnd
        if not hwnd:
            return None
        try:
            return capture.capture(hwnd).image
        except Exception:
            try:
                return capture.capture_screen(capture.client_box(hwnd))
            except Exception:
                return None

    def _maybe_debug(self, result: Optional[Dict[str, Any]]) -> None:
        # This is the only call site.  The disabled path returns before any
        # frame construction, screenshot grab or Tk work.
        if not getattr(self, "debug_enabled", False):
            return
        if not result:
            return
        now = time.monotonic()
        if now - self._last_debug_at < 1.0:
            return
        self._last_debug_at = now
        self._last_debug_result = result
        if self.hud.visible:
            self.hud.hide()
        if self.debug_overlay is not None:
            self.debug_overlay.suspend()
        image = self._capture_debug_image()
        if image is None:
            if self.debug_overlay is not None:
                self.debug_overlay.resume()
            return
        frame = build_debug_frame(result, self.live_layout, image.size)
        try:
            if self.debug_overlay is None:
                self.debug_overlay = DebugOverlay(
                    self.hud.root,
                    image,
                    frame,
                    on_close=self._on_debug_closed,
                )
            else:
                self.debug_overlay.update(image, frame)
                self.debug_overlay.resume()
            print(
                "[debug] %dx%d roi=%d ocr=%d templates=%d %s"
                % (
                    image.width,
                    image.height,
                    len(frame.rois),
                    len(frame.ocr),
                    len(frame.templates),
                    frame.failure_reason or "ok",
                ),
                flush=True,
            )
        except Exception as exc:
            print("[debug] 浮层打开失败：%s" % exc, flush=True)
            if self.debug_overlay is not None:
                try:
                    self.debug_overlay.close()
                except Exception:
                    pass
                self.debug_overlay = None

    def _restore_hud_after_debug(self) -> None:
        if self.hud.last_source is not None:
            self.hud.show(self.hud.last_source, self.last_game_hwnd)
        else:
            self.hud.show_ready(self.server_url)

    def _on_debug_closed(self) -> None:
        self.debug_overlay = None
        self.debug_enabled = False
        if not getattr(self, "_debug_closing_from_toggle", False) and getattr(self, "running", True):
            self._restore_hud_after_debug()

    def _toggle_debug(self) -> None:
        self.debug_enabled = not self.debug_enabled
        if self.debug_enabled:
            print("调试浮层已开启：%s 关闭，1/2/3 切换层，S 保存" % self.debug_key, flush=True)
            if self.hud.visible:
                self.hud.hide()
            if self._last_debug_result is not None:
                self._last_debug_at = 0.0
                self._maybe_debug(self._last_debug_result)
            return
        print("调试浮层已关闭", flush=True)
        if self.debug_overlay is not None:
            self._debug_closing_from_toggle = True
            try:
                self.debug_overlay.close()
            finally:
                self._debug_closing_from_toggle = False
            self.debug_overlay = None
        self._restore_hud_after_debug()

    def _guide_image(self, card):
        return render_guide(card, self._treasures, theme=self.theme, expanded=self._expanded,
                            capture_key=self.capture_key, toggle_key=self.toggle_key)

    def _sync_theme(self):
        """Apply web or HUD changes on the Tk thread without re-running recognition."""
        if self.theme == self.runtime.theme:
            return
        self.hud.theme = self.theme = self.runtime.theme
        current = self.hud.last_source
        keys = self.capture_key, self.toggle_key, self.quit_key
        if self._draft:
            showing_result = current is self._live_last_image
            self._comparison = render_result(self._draft, None, self._comparison.info["warning"],
                                             *keys, theme=self.theme)
            card = self.runtime.live_view["selected"]
            self._live_last_image = self._guide_image(card) if card else self._comparison
            if showing_result:
                self._display(self._live_last_image)
                return
        if current is not None:
            if "error" in current.info:
                self._display(render_error(*current.info["error"], *keys, theme=self.theme))
            else:
                self._display(render_ready(self.server_url, *keys, theme=self.theme))

    def _set_draft(self, rec, image):
        if getattr(self, "_draft", None) and self._draft["draft"] == rec["draft"] and self._selected:
            return
        self._draft = rec
        self._comparison = image
        self._treasures = []
        self._selected = None
        self._select_hero("back")

    def _select_hero(self, name, confirmed=False):
        if name in ("toggle", "quit"):
            self.dispatch(name)
            return
        if name == "theme":
            self.runtime.save_settings({"theme": "07" if self.theme == "04" else "04"})
            self._sync_theme()
            return
        if not self._draft:
            return
        if name == "more":
            self._expanded = not self._expanded
            self._live_last_image = self._guide_image(self.runtime.live_view["selected"])
            self._display(self._live_last_image)
            return
        if name != self._selected:
            self._expanded = False
        cards = self._draft["recommendations"]
        card = next((c for c in cards if c["name"] == name), None)
        if name == "back":
            self._selected = None
            image = self._comparison
        else:
            if not card:
                # Random picks can resolve to a hero outside the draft.
                if not confirmed or name not in self.runtime.advisor.hero_by_name:
                    return
                draft = self._draft["draft"]
                enabled = [s["id"] for s in draft["enabled"]]
                banned = [s["id"] for s in draft["banned"]]
                card = self.runtime.advisor.recommend([name], enabled, banned)["recommendations"][0]
            self._selected = name
            image = self._guide_image(card)
        self.runtime.live_view = {"revision": str(time.monotonic_ns()), "result": self._draft,
                                  "selected": card, "treasures": self._treasures}
        self._live_last_image = image
        self._display(image)

    def _display(self, image):
        if self.hud.visible:
            self.hud.show(image, self.last_game_hwnd)
        else:
            self.hud.last_source = image

    def _handle_live(self, state: str, result: Optional[Dict[str, Any]]) -> None:
        if state not in ("SELECTED", "TREASURES"):
            self._maybe_debug(result)
        if getattr(self, "debug_enabled", False):
            # Debug mode owns the screen; the HUD is restored when it is closed.
            return
        if state == "SELECTED" and result:
            self._select_hero(result["hero"], confirmed=True)
            return
        if state == "TREASURES" and result:
            self._treasures = [(name, self._first_treasures[name]) for name in result["names"]]
            if self._selected:
                self._select_hero(self._selected, confirmed=True)
            return
        if state == "IDLE":
            self._draft = self._selected = self._live_last_image = None
            self.runtime.live_view = None
            # The visible ready card still owns the toolbar hit regions.
            if not self.hud.visible:
                self.hud.last_source = None
        elif getattr(self, "_selected", None) and (state != "READY" or not result):
            return
        now = time.monotonic()
        if state == "READY":
            self._live_ready_since = None
        if self._live_has_result and state in ("IDLE", "WATCHING", "STALE"):
            if state != "IDLE":
                # WATCHING can be one bad probe frame while the game is still
                # animating.  Debounce it so the HUD does not blink.
                if self._live_ready_since is None:
                    self._live_ready_since = now
                if now - self._live_ready_since < LIVE_READY_GRACE_SECONDS:
                    return
            self._live_ready_since = None
            self._live_has_result = False
            if self.hud.visible:
                self.hud.show_ready(self.server_url)
            return
        if not result or state != "READY":
            if (
                not self._live_has_result
                and state == "READY"
                and self.hud.visible
                and self._live_last_image is not None
            ):
                # The game returned to the same draft after a temporary
                # WATCHING gap; restore the last analysis instead of leaving
                # the ready card on screen.
                self.hud.show(self._live_last_image, self.last_game_hwnd)
                self._live_has_result = True
            return
        schools = result.get("schools") or {}
        if schools.get("status") != "ok":
            return
        candidates = (result.get("heroes") or {}).get("candidates") or []
        hero_names = [str(c.get("name")) for c in candidates if c.get("name")]
        if not hero_names:
            return
        enabled = [self.live_school_by_name[n] for n in schools.get("enabled", []) if n in self.live_school_by_name]
        banned = [self.live_school_by_name[n] for n in (schools.get("banned") or []) if n in self.live_school_by_name]
        if len(enabled) != 8 or len(banned) != 5:
            return
        warning = hero_warning(candidates)
        rec = self.runtime.advisor.recommend(hero_names, enabled, banned)
        image = render_result(rec, None, warning, self.capture_key, self.toggle_key, self.quit_key, theme=self.theme)
        hwnd = self.live_source.hwnd if self.live_source is not None else self.last_game_hwnd
        self.last_game_hwnd = hwnd
        self._set_draft(rec, image)
        self._live_has_result = True
        top = (rec.get("recommendations") or [{}])[0]
        print(
            "[live] %s -> %s %.1f"
            % (" / ".join(hero_names), top.get("name", "?"), float(top.get("score", 0))),
            flush=True,
        )

    def dispatch(self, action: str) -> None:
        now = time.monotonic()
        cooldown = 2.5 if action == "capture" else 0.45
        if now - self._last_dispatch.get(action, 0.0) < cooldown:
            return
        self._last_dispatch[action] = now
        if action == "capture":
            if self.live_sampler is not None:
                self.live_sampler.force()
            else:
                self.capture_and_show()
        elif action == "toggle":
            self.hud.toggle(self.last_game_hwnd)
        elif action == "debug":
            self._toggle_debug()
        elif action == "quit":
            self.quit()

    def capture_and_show(self) -> None:
        if self.busy:
            return
        self.busy = True
        started = time.perf_counter()
        try:
            hwnd = capture.find_game_window()
            if hwnd is None:
                foreground = capture.foreground_window()
                if capture.window_pid(foreground) == os.getpid():
                    # Focus is on our own HUD/console: no game to read.  Do not
                    # cover the previous result with an error card.
                    return
                hwnd = foreground
            self.last_game_hwnd = hwnd
            # hide the HUD so it cannot appear in the capture
            self.hud.hide()
            self.hud.root.update()
            time.sleep(0.20)
            shot = capture.capture(hwnd)
            if not self.args.no_save_capture:
                capture_dir = user_dir() / "captures"
                capture_dir.mkdir(parents=True, exist_ok=True)
                shot.image.save(capture_dir / "last.png")
            print(
                "[capture] window=%r size=%dx%d method=%s %.2fs"
                % (shot.window_title, shot.image.width, shot.image.height, shot.method, shot.elapsed),
                flush=True,
            )
            self.hud.show(render_loading("正在识别英雄与流派…", self.toggle_key, theme=self.theme), hwnd)
            self.hud.root.update()

            result = self.runtime.analyze(shot.image)
            heroes = [h["name"] for h in result.get("heroes", []) if h.get("name")]
            enabled = [s["id"] for s in result["schools"]["enabled"]]
            banned = [s["id"] for s in result["schools"]["banned"]]
            warning = ""
            if len(heroes) < 3:
                warning = "有英雄未识别"
            if len(heroes) < 2 or not enabled:
                diag = result.get("diagnostics") or {}
                if not diag.get("panel_found", True):
                    message = "当前画面没有流派面板。"
                    hint = f"请确保底部 8 本流派书和英雄名牌清晰可见，再按 {self.capture_key}。"
                elif len(heroes) < 2:
                    message = "英雄头像没有匹配。"
                    hint = (
                        "检测到流派面板，但只匹配到 %d/3 个英雄。自动识别目前只内置 3 个头像模板，"
                        "请到网页版手动选择并学习新英雄。" % len(heroes)
                    )
                else:
                    message = "没有识别到完整的英雄/流派信息。"
                    hint = "请确认画面停在开局选人界面，且 3 个英雄和右下角面板完整可见。"
                if not self.args.no_save_capture:
                    hint += f"截图已保存到 {capture_dir / 'last.png'}。"
                self.hud.show(
                    render_error(message, hint, self.capture_key, self.toggle_key, self.quit_key, theme=self.theme),
                    hwnd,
                )
                return
            rec = self.runtime.advisor.recommend(heroes, enabled, banned)
            image = render_result(rec, shot, warning, self.capture_key, self.toggle_key, self.quit_key, theme=self.theme)
            self._selected = None
            self._set_draft(rec, image)
            top = (rec.get("recommendations") or [{}])[0]
            print(
                "[result] heroes=%s -> %s %.1f (%dms)"
                % (heroes, top.get("name", "?"), top.get("score", 0), int((time.perf_counter() - started) * 1000)),
                flush=True,
            )
        except Exception as exc:
            traceback.print_exc()
            try:
                self.hud.show(
                    render_error(
                        str(exc),
                        "游戏请使用无边框窗口模式；也可先用网页版上传截图。",
                        self.capture_key,
                        self.toggle_key,
                        self.quit_key,
                        theme=self.theme,
                    ),
                    self.last_game_hwnd,
                )
            except Exception:
                pass
        finally:
            self.busy = False

    # ------------------------------------------------------------------ close
    def quit(self) -> None:
        self.running = False
        self.shutdown()

    def shutdown(self) -> None:
        if self._closed:
            return
        self._closed = True
        self.hotkeys.stop()
        if self.live_sampler is not None:
            self.live_sampler.stop()
        if self.httpd is not None:
            try:
                self.httpd.shutdown()
                self.httpd.server_close()
            except Exception:
                pass
        if self.debug_overlay is not None:
            try:
                self.debug_overlay.close()
            except Exception:
                pass
            self.debug_overlay = None
        try:
            self.hud.close()
        except Exception:
            pass
