"""Desktop command line and Windows process lifecycle."""
from __future__ import annotations

import argparse
import ctypes
import os
import sys
import traceback

from ..overlay import capture
from .controller import Agent

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)


def acquire_single_instance():
    """Named mutex so a second double-click cannot steal the hotkeys."""
    kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    handle = kernel32.CreateMutexW(None, False, "Local\\XuanJiAssistantOverlay")
    if not handle:
        return None
    if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
        return None
    return handle


def ensure_std_streams() -> None:
    """PyInstaller --windowed gives sys.stdout/stderr = None; print() would crash."""
    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))


def set_app_user_model_id(app_id: str = "XuanJi.Helper") -> None:
    """Give the process a stable taskbar identity so Windows uses our icon."""
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(app_id)
    except Exception:
        pass


def main(argv=None) -> int:
    ensure_std_streams()
    capture.enable_dpi_awareness()
    set_app_user_model_id()
    parser = argparse.ArgumentParser(description="选技大乱斗 · 浮窗助手")
    parser.add_argument("--capture-key", default="Alt+C", help="识别快捷键，默认 Alt+C")
    parser.add_argument("--toggle-key", default="Alt+X", help="显示/隐藏快捷键，默认 Alt+X")
    parser.add_argument("--quit-key", default="Ctrl+Alt+Q", help="退出快捷键，默认 Ctrl+Alt+Q")
    parser.add_argument("--debug-key", default="Alt+D", help="调试浮层快捷键，默认 Alt+D")
    parser.add_argument("--debug", action="store_true", help="启动时开启调试浮层")
    parser.add_argument("--port", type=int, default=8777, help="网页控制台端口，默认 8777")
    parser.add_argument("--alpha", type=float, default=0.97, help="浮窗不透明度")
    parser.add_argument("--hud-scale", type=float, default=0.0, help="浮窗缩放；0 表示按屏幕宽度自动")
    parser.add_argument("--no-server", action="store_true", help="不启动网页控制台")
    parser.add_argument("--no-ready", action="store_true", help="启动时不显示提示卡")
    parser.add_argument("--no-auto", action="store_true", help="关闭自动识别（只保留手动识别键）")
    parser.add_argument("--no-save-capture", action="store_true", help="不保存最近一次截图")
    args = parser.parse_args(argv)
    if not (0.5 <= args.alpha <= 1.0):
        print("--alpha 必须在 0.5~1.0 之间")
        return 2
    instance = acquire_single_instance()
    if instance is None:
        print("浮窗助手已经在运行了（或单实例锁不可用）。", flush=True)
        print("请使用屏幕上的浮窗，或先在旧控制台按 Ctrl+Alt+Q / 关闭控制台。", flush=True)
        return 0
    try:
        agent = Agent(args)
    except Exception as exc:
        print("浮窗启动失败：%s" % exc)
        traceback.print_exc()
        return 1
    agent.run()
    return 0
