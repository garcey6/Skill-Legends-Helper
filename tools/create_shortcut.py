"""Create a desktop shortcut that launches the HUD without a console window.

The shortcut mirrors the ok-ww layout: target ``pythonw.exe``, pass ``agent.py``
as an argument, set the project as the working directory, and attach the brand
icon. A packaged ``XuanJiHelper.exe`` can be selected explicitly for a release
install.
"""
from __future__ import annotations

import argparse
import ctypes
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_NAME = "选技大乱斗助手.lnk"
ICON_PATH = ROOT / "assets" / "brand" / "app.ico"
AGENT_PATH = ROOT / "agent.py"


def icon_cache_path() -> Path:
    """Return a stable icon path without spaces.

    ``WScript.Shell`` does not honor an IconLocation whose directory contains
    spaces (it falls back to the shortcut's generic icon). Keep the source in
    the repo, copy it to a space-free user path for the shortcut.
    """
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    candidate = base / "XuanJiHelper" / "app.ico"
    if " " in str(candidate):
        public = Path(os.environ.get("PUBLIC") or r"C:\Users\Public")
        candidate = public / "XuanJiHelper" / "app.ico"
    return candidate


def install_icon(source: Path = ICON_PATH, *, destination: Optional[Path] = None) -> Path:
    """Copy the brand icon to a path the shortcut shell can resolve."""
    source = Path(source)
    destination = Path(destination) if destination is not None else icon_cache_path()
    destination.parent.mkdir(parents=True, exist_ok=True)
    if not destination.is_file() or destination.read_bytes() != source.read_bytes():
        shutil.copyfile(source, destination)
    return destination


@dataclass(frozen=True)
class ShortcutSpec:
    name: str
    target: Path
    arguments: str
    working_directory: Path
    icon: Path
    description: str = "选技大乱斗 · 浮窗助手"
    window_style: int = 1

    @property
    def desktop_path(self) -> Path:
        path = ctypes.create_unicode_buffer(260)
        if ctypes.windll.shell32.SHGetFolderPathW(None, 0x10, None, 0, path):
            raise OSError("无法定位 Windows 桌面")
        return Path(path.value) / self.name


def _pythonw() -> Path:
    candidate = Path(sys.executable).with_name("pythonw.exe")
    return candidate if candidate.is_file() else Path(sys.executable)


def build_shortcut(
    *,
    root: Path = ROOT,
    name: str = DEFAULT_NAME,
    pythonw: Optional[Path] = None,
    packaged_exe: Optional[Path] = None,
) -> ShortcutSpec:
    """Return the shortcut fields without touching the desktop."""
    root = Path(root)
    agent = root / "agent.py"
    icon = root / "assets" / "brand" / "app.ico"
    if packaged_exe is not None:
        packaged_exe = Path(packaged_exe).resolve()
        if not packaged_exe.is_file():
            raise FileNotFoundError(packaged_exe)
        return ShortcutSpec(
            name=name,
            target=Path(packaged_exe),
            arguments="",
            working_directory=Path(packaged_exe).parent,
            icon=packaged_exe,
        )
    if not agent.is_file():
        raise FileNotFoundError(f"agent.py not found: {agent}")
    target = Path(pythonw) if pythonw is not None else _pythonw()
    return ShortcutSpec(
        name=name,
        target=target,
        arguments=f'"{agent}"',
        working_directory=root,
        icon=icon,
    )


def _ps_quote(value: object) -> str:
    text = str(value).replace("'", "''")
    return f"'{text}'"


def create_shortcut(spec: ShortcutSpec, *, desktop: Optional[Path] = None) -> Path:
    """Create the .lnk via WScript.Shell. Returns the shortcut path."""
    target = Path(desktop) / spec.name if desktop is not None else spec.desktop_path
    target.parent.mkdir(parents=True, exist_ok=True)
    icon = install_icon(spec.icon) if spec.icon.suffix.lower() == ".ico" else spec.icon
    script = "\n".join(
        [
            "$ws = New-Object -ComObject WScript.Shell",
            f"$link = $ws.CreateShortcut({_ps_quote(target)})",
            f"$link.TargetPath = {_ps_quote(spec.target)}",
            f"$link.Arguments = {_ps_quote(spec.arguments)}",
            f"$link.WorkingDirectory = {_ps_quote(spec.working_directory)}",
            f"$link.IconLocation = {_ps_quote(icon)} + ',0'",
            f"$link.Description = {_ps_quote(spec.description)}",
            f"$link.WindowStyle = {int(spec.window_style)}",
            "$link.Save()",
            f"Write-Output {_ps_quote(target)}",
        ]
    )
    completed = subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            script,
        ],
        creationflags=subprocess.CREATE_NO_WINDOW,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError(completed.stderr.strip() or "PowerShell shortcut creation failed")
    return target


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="创建选技大乱斗桌面快捷方式")
    parser.add_argument("--desktop", type=Path, default=None, help="快捷方式目录，默认当前用户桌面")
    parser.add_argument("--name", default=DEFAULT_NAME, help="快捷方式文件名")
    parser.add_argument("--pythonw", type=Path, default=None, help="指定 pythonw.exe")
    parser.add_argument("--packaged", type=Path, default=None, help="改为指向打包后的 exe")
    parser.add_argument("--dry-run", action="store_true", help="只打印目标，不创建")
    args = parser.parse_args(argv)

    spec = build_shortcut(
        root=ROOT,
        name=args.name,
        pythonw=args.pythonw,
        packaged_exe=args.packaged,
    )
    print(f"目标：{spec.target}")
    print(f"参数：{spec.arguments or '（无）'}")
    print(f"工作目录：{spec.working_directory}")
    print(f"图标：{spec.icon}")
    print(f"快捷方式图标缓存：{icon_cache_path()}")
    if args.dry_run:
        return 0
    path = create_shortcut(spec, desktop=args.desktop)
    print(f"已创建：{path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
