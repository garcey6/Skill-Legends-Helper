"""Bind and run the local HTTP console."""
from __future__ import annotations

import os
import sys
import threading
import webbrowser
from http.server import ThreadingHTTPServer
from typing import Callable

from .config import user_dir, write_atomic
from .runtime import Runtime
from .web.handler import Handler


class AssistantServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, runtime: Runtime, overlay_trigger: Callable[[], None] | None):
        self.runtime = runtime
        self.overlay_trigger = overlay_trigger
        super().__init__(address, Handler)

    def publish_url(self) -> str:
        host, port = self.server_address
        url = f"http://{host}:{port}"
        try:
            write_atomic(user_dir() / "server_url.txt", url.encode("utf8"))
        except OSError as exc:
            print("无法记录控制台地址：%s" % exc, flush=True)
        return url

    def handle_error(self, request, client_address):  # noqa: D401
        exc = sys.exc_info()[1]
        if isinstance(exc, (ConnectionResetError, ConnectionAbortedError, BrokenPipeError)):
            return
        super().handle_error(request, client_address)


def create_server(
    host: str = "127.0.0.1",
    port: int = 8777,
    *,
    runtime: Runtime | None = None,
    overlay_trigger: Callable[[], None] | None = None,
) -> tuple[AssistantServer, int]:
    runtime = runtime or Runtime()
    last_error = None
    candidates = [0] if port == 0 else range(port, port + 20)
    for candidate in candidates:
        try:
            httpd = AssistantServer((host, candidate), runtime, overlay_trigger)
            return httpd, int(httpd.server_address[1])
        except OSError as exc:
            last_error = exc
    raise RuntimeError("无法绑定端口：%s" % last_error)


def _open_browser(url: str) -> bool:
    """Ask Windows to open the URL with the default browser, then fall back."""
    if os.name == "nt":
        try:
            os.startfile(url)  # type: ignore[attr-defined]
            return True
        except OSError:
            pass
    try:
        return bool(webbrowser.open(url))
    except Exception:
        return False


def main(host: str = "127.0.0.1", port: int = 8777, open_browser: bool = True) -> None:
    httpd, _ = create_server(host, port)
    url = httpd.publish_url()
    print("=" * 58, flush=True)
    print(" 选技大乱斗 · 开局助手", flush=True)
    print(" 已启动：%s" % url, flush=True)
    print(" 如果浏览器没有自动打开，请复制上面的地址手动访问。", flush=True)
    print(" 关闭此窗口或按 Ctrl+C 停止。", flush=True)
    print("=" * 58, flush=True)
    if open_browser:
        def _open_later():
            if not _open_browser(url):
                print("未能自动打开浏览器，请手动访问：%s" % url, flush=True)
        threading.Timer(0.9, _open_later).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止。", flush=True)
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
