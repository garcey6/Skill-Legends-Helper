"""Compatibility entry for the Windows launcher, shortcuts and PyInstaller."""
if __name__ != "__main__":
    from app.desktop.controller import Agent, hero_warning
from app.desktop.entry import ensure_std_streams, main


if __name__ == "__main__":
    raise SystemExit(main())
