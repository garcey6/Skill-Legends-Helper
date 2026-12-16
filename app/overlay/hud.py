"""Tk window, drag, scroll and settings controls for the floating HUD."""
from __future__ import annotations

from typing import Callable, Optional, Tuple
import tkinter as tk
from PIL import Image, ImageDraw, ImageTk

from ..config import BASE_DIR, load_json, save_json, state_file, user_dir
from . import capture
from .render import (
    BORDER, DIM, FOOTER_H, GOLD, HEADER_H, HEIGHT, PANEL, PANEL_2, SCHOOLS_H,
    SECTION_H, TEXT, WIDTH, _font, _hex, render_error, render_loading, render_ready,
    render_result, viewport_crop,
)

WINDOW_ICON_PATH = BASE_DIR / "assets" / "brand" / "window.png"


class Hud:
    def __init__(
        self,
        alpha: float = 0.97,
        scale: Optional[float] = None,
        capture_key: str = "F8",
        toggle_key: str = "F9",
        quit_key: str = "Ctrl+Alt+Q",
        settings_command: Optional[Callable[[], None]] = None,
    ) -> None:
        self.capture_key = capture_key
        self.toggle_key = toggle_key
        self.quit_key = quit_key
        self.root = tk.Tk()
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.attributes("-alpha", alpha)
        self.root.configure(bg="#0e141c", cursor="fleur")
        # Keep a reference: Tk drops the icon if the PhotoImage is garbage-collected.
        self._window_icon: Optional[tk.PhotoImage] = None
        try:
            self._window_icon = tk.PhotoImage(file=str(WINDOW_ICON_PATH))
            self.root.iconphoto(True, self._window_icon)
        except Exception:
            self._window_icon = None
        # Canvas is a normal Tk drawing widget: it displays the rendered Pillow
        # card and reliably receives mouse events for dragging.
        self.canvas = tk.Canvas(self.root, bd=0, highlightthickness=0, bg="#0e141c", cursor="fleur")
        self.canvas.pack()
        self.image_item = self.canvas.create_image(0, 0, anchor="nw")
        self.settings_command = settings_command
        self.settings_button: Optional[tk.Button] = None
        if settings_command is not None:
            self.settings_button = tk.Button(
                self.root,
                text="设置 / 攻略库",
                command=settings_command,
                font=("Microsoft YaHei UI", 9),
                bg=_hex(PANEL),
                fg=_hex(GOLD),
                activebackground=_hex(PANEL_2),
                activeforeground=_hex(TEXT),
                relief="flat",
                bd=0,
                highlightthickness=1,
                highlightbackground=_hex(BORDER),
                cursor="hand2",
            )
            self.settings_button.bind("<Enter>", lambda _e: self.settings_button.configure(bg=_hex(PANEL_2)))
            self.settings_button.bind("<Leave>", lambda _e: self.settings_button.configure(bg=_hex(PANEL)))
        self.root.withdraw()
        self.root.update_idletasks()
        # A 620px card is comfortable at 1080p; scale it up on 1440p/1600p
        # monitors so the text stays readable without changing the layout code.
        screen_width = self.root.winfo_screenwidth()
        self.scale = float(scale) if scale else max(1.0, min(1.3, screen_width / 1920.0))
        self.hwnd = capture.top_level_hwnd(self.root.winfo_id())
        capture.apply_overlay_styles(self.hwnd)
        self.visible = False
        self.photo: Optional[ImageTk.PhotoImage] = None
        self.last_image: Optional[Image.Image] = None
        self.last_source: Optional[Image.Image] = None
        self.last_position: Tuple[int, int] = (0, 0)
        self.saved_position: Optional[Tuple[int, int]] = self._load_position()
        self._drag_offset: Tuple[int, int] = (0, 0)
        self._dragging = False
        self._full_image: Optional[Image.Image] = None
        self._scroll_offset = 0
        self._viewport_height = 0
        self._game_hwnd: Optional[int] = None
        self._anchor_tall_pending = False
        for widget in (self.root, self.canvas):
            widget.bind("<ButtonPress-1>", self._drag_start)
            widget.bind("<B1-Motion>", self._drag_move)
            widget.bind("<ButtonRelease-1>", self._drag_end)
        for widget in (self.root, self.canvas):
            widget.bind("<MouseWheel>", self._on_mousewheel)

    # ------------------------------------------------------------- position
    def _load_position(self) -> Optional[Tuple[int, int]]:
        try:
            data = load_json(state_file("overlay_position.json"), {})
            return int(data["x"]), int(data["y"])
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def _save_position(self) -> None:
        try:
            x, y = self.last_position
            save_json(user_dir() / "overlay_position.json", {"x": int(x), "y": int(y)})
        except OSError:
            pass

    def _drag_start(self, event) -> None:
        self._drag_offset = (
            int(event.x_root) - int(self.root.winfo_rootx()),
            int(event.y_root) - int(self.root.winfo_rooty()),
        )
        self._dragging = True

    def _drag_move(self, event) -> None:
        if not self._dragging:
            return
        x = int(event.x_root) - self._drag_offset[0]
        y = int(event.y_root) - self._drag_offset[1]
        left, top, right, bottom = capture.monitor_work_area(self.hwnd)
        width = max(1, self.root.winfo_width())
        height = max(1, self.root.winfo_height())
        x = max(left, min(x, right - width))
        y = max(top, min(y, bottom - height))
        self.root.geometry("+%d+%d" % (x, y))
        self.last_position = (x, y)
        self.saved_position = (x, y)

    def _drag_end(self, _event=None) -> None:
        if not self._dragging:
            return
        self._dragging = False
        self._save_position()

    def _place(
        self,
        image: Image.Image,
        game_hwnd: Optional[int] = None,
        anchor_tall: bool = False,
    ) -> Tuple[int, int]:
        left, top, right, bottom = capture.monitor_work_area(game_hwnd)
        work_h = bottom - top
        if self.saved_position:
            x = max(left, min(int(self.saved_position[0]), right - image.width))
            y = max(top, min(int(self.saved_position[1]), bottom - image.height))
        else:
            x = right - image.width - 20
            y = top + max(20, (work_h - image.height) // 2 - 20)
            if y + image.height > bottom - 20:
                y = max(top + 20, bottom - image.height - 20)
        # A tall multi-hero card must not cover the bottom icon strip while the
        # sampler is probing.  Start it at the top; the viewport is already
        # capped below the icons.
        if anchor_tall and image.height > work_h * 0.6:
            y = top + 20
        self.saved_position = (x, y)
        self.root.geometry("%dx%d+%d+%d" % (image.width, image.height, x, y))
        self.last_position = (x, y)
        return x, y

    def _on_mousewheel(self, event) -> str:
        if self._full_image is None or self._full_image.height <= self._viewport_height:
            return "break"
        step = -60 if event.delta > 0 else 60
        max_offset = max(0, self._full_image.height - self._viewport_height)
        self._scroll_offset = max(0, min(max_offset, self._scroll_offset + step))
        self._render_viewport()
        return "break"

    def _place_settings_button(self, width: int) -> None:
        if self.settings_button is None:
            return
        button_w = max(112, int(round(118 * self.scale)))
        button_h = max(24, int(round(24 * self.scale)))
        self.settings_button.place(
            x=max(8, width - button_w - 10),
            y=10,
            width=button_w,
            height=button_h,
        )

    def _render_viewport(self) -> None:
        if self._full_image is None:
            return
        view, offset = viewport_crop(self._full_image, self._scroll_offset, self._viewport_height)
        self._scroll_offset = offset
        if view.height < self._full_image.height:
            hint = view.copy()
            draw = ImageDraw.Draw(hint)
            draw.rounded_rectangle(
                [WIDTH - 112, view.height - 24, WIDTH - 10, view.height - 6],
                radius=6,
                fill=(14, 20, 28),
                outline=BORDER,
                width=1,
            )
            draw.text((WIDTH - 61, view.height - 15), "滚轮查看全部", font=_font(8.5), fill=DIM, anchor="mm")
            view = hint
        self.last_image = view
        self.photo = ImageTk.PhotoImage(view)
        self.canvas.config(width=view.width, height=view.height)
        self.canvas.itemconfigure(self.image_item, image=self.photo)
        self._place_settings_button(view.width)
        x, y = self._place(
            view,
            self._game_hwnd,
            anchor_tall=self._anchor_tall_pending,
        )
        self._anchor_tall_pending = False
        self.root.deiconify()
        self.root.update_idletasks()
        capture.apply_overlay_styles(self.hwnd)
        capture.position_topmost(self.hwnd, x, y, view.width, view.height)
        self.visible = True

    def show(self, image: Image.Image, game_hwnd: Optional[int] = None) -> None:
        self.last_source = image
        self._game_hwnd = game_hwnd
        self._anchor_tall_pending = True
        if self.scale and abs(self.scale - 1.0) > 0.01:
            image = image.resize(
                (max(1, int(round(image.width * self.scale))), max(1, int(round(image.height * self.scale)))),
                Image.LANCZOS,
            )
        self._full_image = image
        left, top, right, bottom = capture.monitor_work_area(game_hwnd)
        # Keep the scroll viewport clear of the bottom icon strip: 180px is a
        # conservative reserve on the supported 1600p/1080p clients.
        self._viewport_height = min(image.height, max(300, bottom - top - 180))
        self._scroll_offset = 0
        self._render_viewport()

    def screen_rect(self) -> Optional[Tuple[int, int, int, int]]:
        """Cached screen rectangle; safe to read from the capture thread."""
        if not self.visible or self.last_image is None:
            return None
        x, y = self.last_position
        return (int(x), int(y), int(x) + self.last_image.width, int(y) + self.last_image.height)

    def hide(self) -> None:
        self.root.withdraw()
        self.visible = False

    def toggle(self, game_hwnd: Optional[int] = None) -> None:
        if self.visible:
            self.hide()
            return
        image = self.last_source or render_ready(
            "http://127.0.0.1:8777", self.capture_key, self.toggle_key, self.quit_key
        )
        self.show(image, game_hwnd)

    def show_ready(self, url: str) -> None:
        self.show(render_ready(url, self.capture_key, self.toggle_key, self.quit_key))

    def close(self) -> None:
        try:
            self.root.destroy()
        except Exception:
            pass
