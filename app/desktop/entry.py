"""Desktop command line and Windows process lifecycle."""
from __future__ import annotations

import argparse
import ctypes
import os
import sys
import traceback


kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)


kernel32.CreateEventW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_wchar_p]
kernel32.CreateEventW.restype = ctypes.c_void_p
kernel32.SetEvent.argtypes = [ctypes.c_void_p]
kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]


def acquire_single_instance(name=r"Local\XuanJiAssistantWake"):
    """One auto-reset event guards the instance and queues a show request."""
    ctypes.set_last_error(0)
    handle = kernel32.CreateEventW(None, False, False, name)
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    if ctypes.get_last_error() != 183:  # ERROR_ALREADY_EXISTS
        return handle
    try:
        if not kernel32.SetEvent(handle):
            raise ctypes.WinError(ctypes.get_last_error())
    finally:
        kernel32.CloseHandle(handle)
    return None


def wake_requested(handle):
    return kernel32.WaitForSingleObject(handle, 0) == 0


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
    set_app_user_model_id()
    parser = argparse.ArgumentParser(description="选技大乱斗 · 浮窗助手")
    parser.add_argument("--capture-key", default="Alt+C", help="识别快捷键，默认 Alt+C")
    parser.add_argument("--toggle-key", default="Alt+X", help="显示/隐藏快捷键，默认 Alt+X")
    parser.add_argument("--quit-key", default="Ctrl+Alt+Q", help="退出快捷键，默认 Ctrl+Alt+Q")
    parser.add_argument("--debug-key", default="Alt+D", help="调试浮层快捷键，默认 Alt+D")
    parser.add_argument("--debug", action="store_true", help="启动时开启调试浮层")
    parser.add_argument("--port", type=int, default=8777, help="网页控制台端口，默认 8777")
    parser.add_argument("--alpha", type=float, default=0.97, help="浮窗不透明度")
    parser.add_argument("--hud-scale", type=float, default=0.0, help="浮窗缩放；0 表示默认 620 像素宽")
    parser.add_argument("--no-server", action="store_true", help="不启动网页控制台")
    parser.add_argument("--no-ready", action="store_true", help="启动时不显示提示卡")
    parser.add_argument("--no-auto", action="store_true", help="关闭自动识别（只保留手动识别键）")
    parser.add_argument("--no-save-capture", action="store_true", help="不保存最近一次截图")
    args = parser.parse_args(argv)
    if not (0.5 <= args.alpha <= 1.0):
        print("--alpha 必须在 0.5~1.0 之间")
        return 2
    try:
        instance = acquire_single_instance()
        if instance is None:
            return 0
        try:
            from ..overlay import capture
            from .controller import Agent

            capture.enable_dpi_awareness()
            Agent(args, wake_requested=lambda: wake_requested(instance)).run()
        finally:
            kernel32.CloseHandle(instance)
    except Exception as exc:
        traceback.print_exc()
        ctypes.windll.user32.MessageBoxW(None, f"助手启动或运行失败，请检查文件是否完整。\n{exc}", "选技大乱斗助手", 16)
        return 1
    return 0
