"""Pillow card layout and rendering, independent of the Tk window."""
from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont, ImageOps

from ..config import BASE_DIR, DEFAULT_THEME
from ..roster import portrait_path

if TYPE_CHECKING:
    from . import capture

WIDTH = 620
BAR_H = 40
HEIGHT = 560
HEADER_H = 132
SECTION_H = 174
SCHOOLS_H = 78
FOOTER_H = 60


@dataclass(frozen=True)
class Palette:
    bg: str
    panel: str
    text: str
    muted: str
    accent: str
    line: str
    danger: str


PALETTES = {
    "04": Palette("#272032", "#382e43", "#f7f4fa", "#cfc6d7", "#e5c5ec", "#494053", "#f6aaa8"),
    "07": Palette("#f5efde", "#eae1cf", "#1b292e", "#515b56", "#785125", "#d4cbb7", "#a33b39"),
}

FONT_REG = r"C:\Windows\Fonts\msyh.ttc"
FONT_BOLD = r"C:\Windows\Fonts\msyhbd.ttc"
FONT_FALLBACK = r"C:\Windows\Fonts\simhei.ttf"

_font_cache: Dict[Tuple[int, bool], ImageFont.FreeTypeFont] = {}


def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    key = (size, bold)
    if key in _font_cache:
        return _font_cache[key]
    candidates = [FONT_BOLD if bold else FONT_REG, FONT_FALLBACK]
    for path in candidates:
        try:
            if os.path.exists(path):
                font = ImageFont.truetype(path, size)
                _font_cache[key] = font
                return font
        except Exception:
            continue
    font = ImageFont.load_default()
    _font_cache[key] = font
    return font


def _wrap(draw: ImageDraw.ImageDraw, text: str, font, max_width: int, max_lines: int) -> List[str]:
    text = " ".join((text or "").split())
    if not text:
        return []
    lines: List[str] = []
    line = ""
    truncated = False
    for ch in text:
        trial = line + ch
        if draw.textlength(trial, font=font) <= max_width or not line:
            line = trial
        else:
            lines.append(line)
            line = ch
            if len(lines) >= max_lines:
                truncated = True
                break
    if line and len(lines) < max_lines:
        lines.append(line)
    elif line and len(lines) >= max_lines:
        truncated = True
    if truncated and lines:
        last = lines[-1]
        while last and draw.textlength(last + "…", font=font) > max_width:
            last = last[:-1]
        lines[-1] = last + "…"
    return lines[:max_lines]


def _skill_icon(path: str, size: Tuple[int, int] = (18, 18)) -> Optional[Image.Image]:
    if not path:
        return None
    candidate = Path(path)
    if not candidate.is_absolute():
        candidate = BASE_DIR / candidate
    try:
        if candidate.exists():
            icon = Image.open(candidate).convert("RGBA")
            icon.thumbnail(size, Image.LANCZOS)
            return icon
    except Exception:
        return None
    return None


def _portrait(path: str, size: Tuple[int, int]) -> Image.Image:
    width, height = size
    if path:
        candidate = portrait_path(path)
        try:
            if candidate.exists():
                source = Image.open(candidate).convert("RGB")
                scale = max(width / source.width, height / source.height)
                resized = source.resize((max(1, int(source.width * scale)), max(1, int(source.height * scale))), Image.LANCZOS)
                left = (resized.width - width) // 2
                top = (resized.height - height) // 2
                return resized.crop((left, top, left + width, top + height))
        except Exception:
            pass
    placeholder = Image.new("RGB", size, (18, 25, 34))
    draw = ImageDraw.Draw(placeholder)
    draw.rectangle([0, 0, width - 1, height - 1], outline='#59606a', width=1)
    draw.text((width // 2, height // 2), "?", font=_font(36, True), fill='#c4ccd6', anchor="mm")
    return placeholder


def viewport_crop(image: Image.Image, offset: int, max_height: int) -> Tuple[Image.Image, int]:
    """Crop one viewport from a tall card and clamp the scroll offset."""
    height = max(1, min(int(max_height), image.height))
    max_offset = max(0, image.height - height)
    offset = max(0, min(int(offset), max_offset))
    if height >= image.height:
        return image.copy(), 0
    return image.crop((0, offset, image.width, offset + height)), offset


@lru_cache(maxsize=2)
def _artwork(theme):
    """Cache the two small UI decorations, never the full-size source."""
    size = (206, 77) if theme == "04" else (165, FOOTER_H)
    with Image.open(BASE_DIR / "static" / f"elf-{theme}.png") as source:
        art = ImageOps.fit(source.convert("RGB"), size, Image.LANCZOS)
    mask = Image.new("L", size, 0)
    draw = ImageDraw.Draw(mask)
    if theme == "04":
        draw.rounded_rectangle((0, 0, size[0]-1, size[1]-1), 13, fill=202)
    else:
        draw.rectangle((0, 0, *size), fill=221)
    for x in range(84):
        draw.line((x, 0, x, size[1]), fill=round(x / 84 * (202 if theme == "04" else 221)))
    return art, mask


def _face(image, card, x, y, size, circle=False):
    face = _portrait(card.get("art") or card.get("portrait", ""), (size, size))
    mask = Image.new("L", face.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, size-1, size-1), size // (2 if circle else 4), fill=255)
    image.paste(face, (x, y), mask)


def _button(image, rect, label, action, primary=False):
    p = PALETTES[image.info["theme"]]
    x, y, right, bottom = rect
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle(rect, 8, fill=p.accent if primary else p.panel, outline=p.accent if primary else p.line)
    draw.text(((x+right)//2, (y+bottom)//2), label, anchor="mm", font=_font(13, True),
              fill=p.bg if primary else p.accent)
    image.info["actions"].insert(0, (*rect, action))


@lru_cache(maxsize=1)
def _brand():
    with Image.open(BASE_DIR / "assets" / "brand" / "window.png") as icon:
        return icon.convert("RGBA").resize((22, 22), Image.LANCZOS)


def _toolbar(image, draw, p, theme):
    draw.rectangle((0, 0, WIDTH-1, BAR_H-1), fill=p.panel)
    image.paste(_brand(), (11, 9), _brand())
    draw.text((39, 19), "选技大乱斗助手", anchor="lm", font=_font(14, True), fill=p.text)
    for left, right, label, action in [
        (329, 403, "浅色模式" if theme == "04" else "深色模式", "theme"),
        (411, 519, "设置 / 攻略库", "settings"),
    ]:
        draw.rounded_rectangle((left, 6, right, 33), 8, fill=p.bg)
        draw.text(((left+right)//2, 19), label, font=_font(13), anchor="mm", fill=p.text)
        image.info["actions"].append((left, 6, right, 33, action))
    draw.line((543, 20, 555, 20), fill=p.text)
    draw.line((591, 15, 601, 25), fill=p.text)
    draw.line((591, 25, 601, 15), fill=p.text)
    image.info["actions"].extend([(528, 0, 572, 39, "toggle"), (573, 0, 619, 39, "quit")])


def _page(theme, height, title, subtitle, card=None, *, banner=54):
    p = PALETTES[theme]
    image = Image.new("RGB", (WIDTH, height), p.bg)
    image.info.update(theme=theme, actions=[])
    draw = ImageDraw.Draw(image)
    _toolbar(image, draw, p, theme)
    art, mask = _artwork(theme)
    if theme == "04":
        image.paste(art.crop((0, 0, 206, banner)), (414, BAR_H), mask.crop((0, 0, 206, banner)))
    else:
        image.paste(art, (455, height - FOOTER_H), mask)
    mid = BAR_H + banner//2
    if card:
        _face(image, card, 20, mid-21, 42, circle=theme == "04")
    x = 75 if card else 20
    draw.text((x, mid-11), title, font=_font(21 if banner > 54 else 18, True), fill=p.text, anchor="lm")
    for line in _wrap(draw, subtitle, _font(14), 410-x, 1):
        draw.text((x, mid+12), line, font=_font(14), fill=p.muted, anchor="lm")
    return image


def _footer(image, text):
    p = PALETTES[image.info["theme"]]
    y = image.height - FOOTER_H
    draw = ImageDraw.Draw(image)
    draw.line((0, y, WIDTH-1, y), fill=p.line)
    draw.text((22, y+30), text, font=_font(13), fill=p.muted, anchor="lm")


def render_ready(settings_url: str, capture_key="F8", toggle_key="F9", quit_key="Ctrl+Alt+Q",
                 *, theme=DEFAULT_THEME) -> Image.Image:
    image = _page(theme, 160, "等待英雄选择", "选定英雄后，自动显示个人攻略", banner=74)
    p = PALETTES[theme]
    draw = ImageDraw.Draw(image)
    draw.line((20, 114, 598 if theme == "04" else 420, 114), fill=p.line)
    x = 20
    for key, label in [(capture_key, "识别"), (toggle_key, "隐藏"), (quit_key, "退出")]:
        w = round(draw.textlength(key, font=_font(13))) + 18
        draw.rounded_rectangle((x, 125, x+w, 148), 6, fill=p.panel, outline=p.line)
        draw.text((x+w//2, 136), key, font=_font(13), fill=p.text, anchor="mm")
        draw.text((x+w+8, 136), label, font=_font(13), fill=p.muted, anchor="lm")
        x += w + 62
    return image


def render_loading(message="正在读取屏幕…", toggle_key="F9", *, theme=DEFAULT_THEME) -> Image.Image:
    image = _page(theme, 168, message, "正在定位英雄与流派，请稍候", banner=68)
    _footer(image, f"{toggle_key}  隐藏")
    return image


def render_error(message: str, hint="", capture_key="F8", toggle_key="F9", quit_key="Ctrl+Alt+Q",
                 *, theme=DEFAULT_THEME) -> Image.Image:
    p = PALETTES[theme]
    image = _page(theme, 250, "没有读到选人界面", "识别提示")
    image.info["error"] = (message, hint)
    draw = ImageDraw.Draw(image)
    y = 94
    for text, color in ((message, p.text), (hint, p.muted)):
        for line in _wrap(draw, text, _font(14), 575, 2):
            draw.text((22, y), line, font=_font(14), fill=color)
            y += 23
    _footer(image, f"{capture_key}  重试      {toggle_key}  隐藏      {quit_key}  退出")
    return image


def _opening(card):
    return [s for s in card["build"]["steps"] if not s.startswith(("主路线", "副路线"))]


def _route(card):
    return "   ·   ".join(card["build"]["schools"]) or card.get("role", "")


def _chips(draw, p, cards, x, y):
    for item in cards[:3]:
        label = item["name"]
        font = _font(14)
        width = int(draw.textlength(label, font=font)) + 38
        draw.rounded_rectangle((x, y, x+width, y+31), 8, fill=p.panel)
        draw.polygon([(x+10, y+16), (x+14, y+12), (x+18, y+16), (x+14, y+20)], fill=p.accent)
        draw.text((x+24, y+16), label, font=font, fill=p.text, anchor="lm")
        x += width + 10


def render_guide(card, treasures=(), *, theme=DEFAULT_THEME, expanded=False,
                 capture_key="F8", toggle_key="F9") -> Image.Image:
    """Use the dark inset title or the light side labels, keeping the same guide data."""
    p = PALETTES[theme]
    side = theme == "07"
    cards = card.get("core_cards", [])
    sections = []
    if treasures:
        sections.append(("第一阶段宝物", [(name, effect, "") for name, effect in treasures]))
    sections.append(("开局抓牌", [("", step, "") for step in _opening(card)]))
    if cards:
        sections.append(("核心卡", []))
    sections.append(("英雄机制", [("天赋", card.get("talent"), card.get("talent_icon")),
                                  ("大招", card.get("ultimate"), card.get("ultimate_icon"))]))
    if expanded:
        if card.get("risks"):
            sections.append(("注意事项", [("", risk, "") for risk in card["risks"]]))
        if cards:
            sections.append(("卡牌效果", [(c["name"], c.get("desc"), "") for c in cards]))

    # Measure before allocating the scrollable image.
    measure = ImageDraw.Draw(Image.new("L", (1, 1)))
    blocks = []
    y = 94
    for title, rows in sections:
        inline = not rows or (side and title != "第一阶段宝物")
        start = 128 if inline else 22
        blocks.append((title, y))
        y += 15 if inline else 47
        if not rows:
            y += 31
        for name, body, icon in rows:
            x = start + (86 if icon else 120 if name else 0)
            lines = _wrap(measure, body or "", _font(15), 598-x, 12)
            blocks.append((name, icon, lines, y, start, x))
            y += max(36 if icon else 24, len(lines)*24) + 9
        y += 6 if rows else 15

    image = _page(theme, y+FOOTER_H, card["name"], _route(card), card)
    draw = ImageDraw.Draw(image)
    for block in blocks:
        if len(block) == 2:
            title, top = block
            if top > 94:
                draw.line((22, top, 598, top), fill=p.line)
            draw.text((22, top+17), title, font=_font(16, True), fill=p.accent)
            if title == "核心卡":
                _chips(draw, p, cards, 128, top+15)
            continue
        name, icon, lines, top, start, x = block
        skill = _skill_icon(icon, (34, 34))
        if skill:
            image.paste(skill, (start, top), skill)
        if icon:
            top += 5
        draw.text((start + (43 if icon else 0), top), name, font=_font(15, True), fill=p.text)
        for i, line in enumerate(lines):
            draw.text((x, top+24*i), line, font=_font(15), fill=p.text)
    _footer(image, f"{capture_key}  识别    {toggle_key}  隐藏")
    _button(image, (331, y+13, 439, y+46), "收起详情" if expanded else "攻略详情", "more")
    _button(image, (213, y+13, 319, y+46), "‹  切换英雄", "back")
    return image


def render_result(
    result: Dict[str, Any],
    meta: Optional[capture.CaptureResult] = None,
    warning: str = "",
    capture_key: str = "F8",
    toggle_key: str = "F9",
    quit_key: str = "Ctrl+Alt+Q",
    *, theme=DEFAULT_THEME,
) -> Image.Image:
    cards = result.get("recommendations") or []
    if not cards:
        return render_error("没有可推荐的英雄。", "请确认截图包含完整的选人界面。",
                            capture_key, toggle_key, quit_key, theme=theme)
    p = PALETTES[theme]
    step = SECTION_H if len(cards) > 1 else 300
    school_y = HEADER_H + step * len(cards)
    height = school_y + SCHOOLS_H + FOOTER_H
    image = _page(theme, height, "选人推荐", warning or f"{len(cards)} 位候选英雄   ·   点选查看攻略")
    image.info["warning"] = warning
    draw = ImageDraw.Draw(image)
    width = 582 // len(cards)
    for i, card in enumerate(cards):
        x = 22 + i * width
        _button(image, (x, 95, x + width - 6, 127), card["name"], card["name"])
    for i, card in enumerate(cards):
        top = HEADER_H + step * i
        if i:
            draw.line((22, top, 598, top), fill=p.line)
        _face(image, card, 22, top+14, 52)
        draw.text((87, top+13), card["name"], font=_font(18, True), fill=p.text)
        draw.text((87, top+43), _route(card), font=_font(14), fill=p.muted)
        color = p.muted if i else p.accent
        draw.text((479, top+12), str(card["score"]), font=_font(22, True), fill=color, anchor="ra")
        draw.text((478, top+44), "备选" if i else "首选", font=_font(13), fill=color, anchor="ra")
        _button(image, (500, top+22, 598, top+58), "选定英雄", card["name"], not i)
        opening = next(iter(_opening(card)), card.get("summary", ""))
        y = top+76
        if len(cards) == 1:
            for line in _wrap(draw, (card.get("reasons") or [""])[0], _font(15), 576, 3):
                draw.text((22, y), line, font=_font(15), fill=p.muted)
                y += 24
            y += 10
        for j, line in enumerate(_wrap(draw, opening, _font(15), 576, 4 if len(cards)==1 else 2)):
            draw.text((22, y+24*j), line, font=_font(15), fill=p.text)
        _chips(draw, p, card.get("core_cards", []), 22, top+step-45)

    draw.line((22, school_y, 598, school_y), fill=p.line)
    draft = result.get("draft") or {}
    for y, key, title, color in ((school_y+13, "enabled", "启用", p.accent),
                                 (school_y+43, "banned", "禁用", p.danger)):
        names = [s["name"] for s in draft.get(key, [])]
        draw.text((22, y), f"{title} {len(names)}", font=_font(14, True), fill=color)
        draw.text((90, y), "   ".join(names), font=_font(14), fill=p.text)
    _footer(image, f"{capture_key}  重新识别      {toggle_key}  隐藏      {quit_key}  退出")
    return image
