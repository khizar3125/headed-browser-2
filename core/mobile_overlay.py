"""Full-mobile look for Shorts recordings (Fix 18 + 19 + 20, LOCAL COPY ONLY).

Fix 20 — pixel-faithful to Khizar's REAL Android Chrome screenshots
(dark mode, 720x1600 phone). The old overlay was LIGHT (white status
bar / address bar / nav bar, light tab switcher). Khizar's phone is
DARK, so everything is rebuilt to match his screenshots:

  * Status bar (dark #1f1f1f): 12-hour clock ("10:40 PM"), shield icon,
    Wi-Fi, "Vo" over "LTE", signal bars, live data speed ("31.3" over
    "K/s", cycling through the speeds seen in his screenshots), battery
    outline with the number INSIDE ("82").
  * Toolbar (dark): home icon, address pill (dark #3a3a3c, lock + domain
    text, truncated like the real pill), "+" new-tab button, tab-count
    square, 3-dot menu. The domain text follows real navigations
    (domain events in the touch log) — google.com -> search results ->
    wikipedia.org -> en.wikipedia.org.
  * Nav bar (dark): curved back arrow, circle home, rounded-square
    recents — like his phone, not the white Fix 18/19 bar.
  * New drawn full-screen windows (from his screenshots):
      - New Tab Page: Google wordmark in brand colours, search pill
        (+ / mic / Lens), AI Mode + Incognito pills, shortcuts card,
        news card — all GENERIC demo content (his shortcuts/news are
        personal and are NEVER copied into a video).
      - 3-dot menu panel: top row of 5 round buttons (back/forward/star/
        download/refresh) + every item from his screenshot (History,
        Delete browsing data, Site controls, Downloads, Bookmarks,
        Recent tabs, Share, Find in page, Translate, Reading mode,
        Install shortcut, Desktop site + checkbox, Settings, Help).
      - Omnibox suggestions: full-width search pill + clock-icon rows
        with diagonal arrows + Gboard-style keyboard at the bottom.
        Suggestions are GENERIC ("wikipedia", "github", ...) — never his
        real search history.
      - Tab switcher: dark grid, blue "+" button top-left, "Search your
        tabs" pill, 2x2 cards with real page screenshots, selected card
        with a light-blue border.
  * Touch ripple is now LIGHT grey — the pages render dark (the task
    emulates prefers-color-scheme: dark), so the old dark-grey ripple
    would be invisible on a dark page.

Real Android Chrome / emulator was CHECKED and is NOT possible here:
free RAM ~160 MB (available ~495 MB), no /dev/kvm, no qemu/emulator
binaries, no Android SDK — an emulator needs 2-4 GB RAM + KVM + a
~1 GB system image. The drawn overlay is the only route, same as
Fix 18/19 — now matched to his real phone pixel by pixel.

Pipeline (per frame, 10fps): raw frame -> crop page -> scale 720x1054
-> paste at y=148 -> phone UI overlay (cached per minute + tab count +
domain + speed) -> ripples -> full-screen window when logged (NTP /
suggestions / menu / tab switcher) -> x264.

Fix 21 — pixel-faithful pass (Khizar: "har ek cheez ka color, size,
texture same nahi, thoda bada lag raha hai"). Side-by-side comparison
(real screenshot squashed to 720x1280 vs Fix 20 frame) + hex sampling
found the gaps: (1) colours were guessed greys — real Chrome dark is
near-black #131314, cards #1e1f20, pill #35383b, menu #37393b (LIGHTER
than Fix 20!), switcher bg #131314, suggestions #1b1b1b, keys #373c41;
(2) SCALE — his phone is 720x1640, our frame 720x1280, so every
overlay height/y/font is now real_px x 0.78 (Fix 20 drew raw px, so
everything looked ~28% too big); (3) clock was bold 29px at x=28 —
real is regular 24px at x=113, shield after the text; (4) NTP search
pill was 80 tall at y430 — real is 144 tall at y432 (112 here);
(5) doodle is a big bokeh card (x198-521, y187-288) with white
letters, not a small plain wordmark; (6) nav bar had a divider line
(real blends in) and wrong back/recents shapes — real back is a C-arc
+ dot, recents is the mirror; (7) menu font 28 -> 23, top circles
r34 -> r27; (8) keyboard keys 74 -> 82 tall, pitch 90; (9) switcher
cards 420 -> 444 tall, first row y=289, titles regular 23.
All numbers above are MEASURED from his 8 screenshots (see
LOCAL_FIXES.md Fix 21 mismatch list), not guessed.

Usage:
    python -m core.mobile_overlay --src data/recordings/session_X.mp4 \\
        --crop-x 10 --crop-y 94 --crop-w 400 --crop-h 590 \\
        --domain en.wikipedia.org --events data/touch_events_X.json \\
        --cards data/tab_cards --out data/recordings/mobile_full_720x1280_X.mp4
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from PIL import Image, ImageDraw, ImageFont

W, H = 720, 1280
# Fix 21 — his phone is 720x1640; our frame is 720x1280. Every overlay
# element is sized/positioned to match the REAL screenshot as a fraction
# of screen height: S = 1280/1640 = 0.78 scales all heights, y-coords
# and font sizes (x-coords stay — both screens are 720 wide). Fix 20
# drew everything at raw px, so the UI looked ~28% too big ("bada").
STATUS_H = 58          # real ~75px -> 58
ADDR_H = 90            # real ~115px -> 90
NAV_H = 78             # real ~100px -> 78
PAGE_H = H - STATUS_H - ADDR_H - NAV_H   # 1054 — real page height on screen
PAGE_Y = STATUS_H + ADDR_H               # 148

# Page CSS px -> output px (crop 400x590 scaled to 720x1032).
SX = W / 400.0
SY = PAGE_H / 590.0

FONT_DIR = Path("/usr/share/fonts/truetype/noto")
FONT = FONT_DIR / "NotoSans-Regular.ttf"
FONT_BOLD = FONT_DIR / "NotoSans-Bold.ttf"

# ---- dark palette, Fix 21: EXACT hexes sampled from his screenshots ----
# (Fix 20 guessed #1f1f1f/#2e2e2e — too light/grey; real Chrome dark is
# near-black #131314 with #1e1f20 cards. That grey wash was the "texture"
# mismatch.)
BG = (19, 19, 20, 255)        # #131314 — screen / NTP background
PANEL = (46, 46, 46, 255)     # #2e2e2e — switcher centre pill
PILL = (53, 56, 59, 255)      # #35383b — address/search pill fill
AI_PILL = (41, 46, 54, 255)   # #292e36 — AI Mode / Incognito pills
CARD_BG = (30, 31, 32, 255)   # #1e1f20 — NTP shortcut/news cards
MENU_BG = (55, 57, 59, 255)   # #37393b — 3-dot menu panel (lighter!)
SEARCH_TABS = (51, 53, 55, 255)  # #333537 — "Search your tabs" pill
SUGG_BG = (27, 27, 27, 255)   # #1b1b1b — suggestions list background
SUGG_SCREEN = (40, 42, 44, 255)  # #282a2c — Fix 23: the whole
# suggestions/keyboard screen is this grey (measured 224037), the rows
# sit on a rounded #1b1b1b panel on top of it.
KB_TOOLBAR = (41, 46, 51, 255)  # #292e33 — Fix 23: Gboard toolbar strip
KB_AREA = (30, 33, 37, 255)  # #1e2125 — Fix 23: keyboard key area bg
KEY = (55, 60, 65, 255)       # #373c41 — keyboard key fill
KEY_SPACE = (41, 46, 51, 255) # #292e33 — keyboard space bar
CARD = (29, 28, 33, 255)      # #1d1c21 — tab-switcher card fill
CIRCLE_BG = (40, 42, 44, 255) # #282a2c — shortcut icon circles
DOODLE_BG = (26, 26, 46, 255) # doodle card behind the Google wordmark
TXT = (232, 234, 237, 255)    # #e8eaed — primary white text
TXT_DIM = (154, 160, 166, 255)  # #9aa0a6 — secondary grey text
TXT_FAINT = (95, 99, 104, 255)
BLUE = (138, 180, 248, 255)   # #8ab4f8 — links, switcher "+" button
BLUE_DARK = (66, 133, 244, 255)
TEAL = (18, 178, 164, 255)    # generic avatar teal (NOT Khizar's "K")
DIVIDER = (60, 60, 62, 255)   # hairlines on dark
RIPPLE = (235, 235, 235)      # light ripple — visible on dark pages
# Data speeds cycle through the values in his screenshots.
SPEEDS = ["31.3", "20.7", "53.7", "104", "230", "131", "107", "56.5", "24.6"]


def _font(bold: bool, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONT_BOLD if bold else FONT), size)


def _text_w(d: ImageDraw.ImageDraw, s: str, font) -> int:
    return int(d.textlength(s, font=font))


def _truncate(d: ImageDraw.ImageDraw, s: str, font, max_w: int) -> str:
    """Cut a string to fit max_w (no ellipsis — the real pill just cuts off)."""
    while s and _text_w(d, s, font) > max_w:
        s = s[:-1]
    return s


# ---- small icons (all drawn, white unless noted) ----
def _signal_bars(d: ImageDraw.ImageDraw, x: int, y: int, color=TXT) -> None:
    heights = (5, 9, 12, 15)
    for i, h in enumerate(heights):
        bx = x + i * 5
        d.rectangle([bx, y + (15 - h), bx + 3, y + 15], fill=color)


def _wifi(d: ImageDraw.ImageDraw, cx: int, cy: int, color=TXT) -> None:
    for r, wdt in ((14, 3), (9, 3), (5, 3)):
        d.arc([cx - r, cy - r, cx + r, cy + r], start=225, end=315,
              fill=color, width=wdt)
    d.ellipse([cx - 2, cy - 2, cx + 2, cy + 2], fill=color)


def _shield(d: ImageDraw.ImageDraw, x: int, y: int, color=TXT) -> None:
    """Play-Protect-style shield outline with a check, ~14x17 (Fix 21:
    real shield is smaller than Fix 20's 18x22)."""
    d.polygon([(x, y + 1), (x + 13, y + 1), (x + 13, y + 8),
               (x + 6, y + 16), (x, y + 8)], outline=color, width=2)
    d.line([(x + 3, y + 8), (x + 5, y + 10), (x + 10, y + 5)], fill=color,
           width=2)


def _battery(d: ImageDraw.ImageDraw, x: int, y: int, pct: int = 82,
             color=TXT) -> None:
    """Battery outline (52x18) with the number INSIDE, like his phone.
    Fix 21: real battery is wider/flatter than Fix 20's 46x22."""
    d.rounded_rectangle([x, y, x + 52, y + 18], radius=5, outline=color,
                        width=2)
    d.rounded_rectangle([x + 54, y + 6, x + 58, y + 12], radius=2, fill=color)
    f = _font(False, 13)
    t = str(pct)
    d.text((x + 26 - _text_w(d, t, f) // 2, y + 2), t, font=f, fill=color)


def _lock(d: ImageDraw.ImageDraw, x: int, y: int, color=TXT) -> None:
    d.rounded_rectangle([x, y + 10, x + 22, y + 28], radius=4, fill=color)
    d.arc([x + 4, y, x + 18, y + 16], start=180, end=360, fill=color, width=4)
    d.ellipse([x + 9, y + 16, x + 13, y + 20], fill=BG[:3])


def _magnifier(d: ImageDraw.ImageDraw, cx: int, cy: int, color=TXT_DIM) -> None:
    d.ellipse([cx - 11, cy - 11, cx + 11, cy + 11], outline=color, width=4)
    d.line([cx + 8, cy + 8, cx + 17, cy + 17], fill=color, width=4)


def _plus(d: ImageDraw.ImageDraw, cx: int, cy: int, half: int = 12,
          color=TXT, width: int = 5) -> None:
    d.line([cx - half, cy, cx + half, cy], fill=color, width=width)
    d.line([cx, cy - half, cx, cy + half], fill=color, width=width)


def _close_x(d: ImageDraw.ImageDraw, cx: int, cy: int, half: int = 9,
             color=TXT_DIM) -> None:
    d.line([cx - half, cy - half, cx + half, cy + half], fill=color, width=4)
    d.line([cx - half, cy + half, cx + half, cy - half], fill=color, width=4)


def _menu_dots(d: ImageDraw.ImageDraw, x: int, y_top: int, color=TXT) -> None:
    for i in range(3):
        cy = y_top + i * 12
        d.ellipse([x, cy, x + 8, cy + 8], fill=color)


def _home_icon(d: ImageDraw.ImageDraw, cx: int, cy: int, color=TXT) -> None:
    """House outline ~32x28 with a door notch at the bottom — his phone.
    Fix 21: real house is 32 wide, 36 tall in 1640 -> 32x28 here."""
    d.polygon([(cx - 16, cy - 1), (cx, cy - 14), (cx + 16, cy - 1),
               (cx + 12, cy - 1), (cx + 12, cy + 13), (cx + 4, cy + 13),
               (cx + 4, cy + 4), (cx - 4, cy + 4), (cx - 4, cy + 13),
               (cx - 12, cy + 13), (cx - 12, cy - 1)], outline=color, width=3)


def _avatar_generic(d: ImageDraw.ImageDraw, cx: int, cy: int, r: int = 22) -> None:
    """Generic person avatar (teal circle, white silhouette) — NEVER the
    user's own "K" avatar; his identity stays out of the video."""
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=TEAL)
    d.ellipse([cx - 8, cy - 13, cx + 8, cy + 3], fill=TXT)
    d.pieslice([cx - 15, cy - 2, cx + 15, cy + 28], start=180, end=360,
               fill=TXT)


def _mic(d: ImageDraw.ImageDraw, cx: int, cy: int, color=TXT) -> None:
    d.rounded_rectangle([cx - 6, cy - 13, cx + 6, cy + 5], radius=6, fill=color)
    d.arc([cx - 11, cy - 4, cx + 11, cy + 16], start=0, end=180, fill=color,
          width=3)
    d.line([cx, cy + 13, cx, cy + 19], fill=color, width=3)
    d.line([cx - 7, cy + 19, cx + 7, cy + 19], fill=color, width=3)


def _lens(d: ImageDraw.ImageDraw, cx: int, cy: int, color=TXT) -> None:
    """Google Lens: rounded square + circle + dot."""
    d.rounded_rectangle([cx - 12, cy - 12, cx + 12, cy + 12], radius=5,
                        outline=color, width=3)
    d.ellipse([cx - 6, cy - 6, cx + 6, cy + 6], outline=color, width=3)
    d.ellipse([cx + 6, cy - 10, cx + 10, cy - 6], fill=color)


def _diag_arrow(d: ImageDraw.ImageDraw, cx: int, cy: int, color=TXT_DIM) -> None:
    """North-east arrow (suggestions list), ~22px."""
    d.line([cx - 9, cy + 9, cx + 9, cy - 9], fill=color, width=4)
    d.line([cx - 3, cy - 9, cx + 9, cy - 9], fill=color, width=4)
    d.line([cx + 9, cy - 9, cx + 9, cy + 3], fill=color, width=4)


def _clock_icon(d: ImageDraw.ImageDraw, cx: int, cy: int, color=TXT_DIM) -> None:
    d.ellipse([cx - 13, cy - 13, cx + 13, cy + 13], outline=color, width=3)
    d.line([cx, cy, cx, cy - 8], fill=color, width=3)
    d.line([cx, cy, cx + 7, cy + 3], fill=color, width=3)


def page_to_out(x: float, y: float) -> tuple[float, float]:
    """Page CSS px -> output px (720x1280 frame)."""
    return x * SX, PAGE_Y + y * SY


def clock12(wall_start: datetime | None, ft: float) -> str:
    """Live 12-hour clock like his phone: '10:40 PM'."""
    if wall_start is None:
        return ""
    t = wall_start + timedelta(seconds=ft)
    s = t.strftime("%I:%M %p")
    return s[1:] if s.startswith("0") else s


def speed_at(ft: float) -> str:
    """Data speed, cycling through his screenshots' values per second."""
    return SPEEDS[int(ft) % len(SPEEDS)]


def _draw_status_bar(d: ImageDraw.ImageDraw, time_str: str,
                     speed: str = "31.3", battery_pct: int = 82,
                     bg=BG) -> None:
    """Dark system status bar (top STATUS_H px). Fix 21 — measured from
    his screenshots: the clock sits at x=113 (NOT far-left), REGULAR
    weight ~24px (Fix 20 had bold 29px at x=28 — too big, too left);
    the shield follows the end of the clock text. Fix 23: `bg` — on
    the suggestions screen the bar is #282a2c, not #131314."""
    d.rectangle([0, 0, W, STATUS_H], fill=bg)
    f = _font(False, 24)
    d.text((113, 21), time_str, font=f, fill=TXT)
    _shield(d, 113 + _text_w(d, time_str, f) + 12, 24)
    _wifi(d, 496, 28)
    d.text((514, 5), "Vo", font=_font(False, 11), fill=TXT)
    d.text((514, 19), "LTE", font=_font(False, 15), fill=TXT)
    _signal_bars(d, 552, 17)
    d.text((584, 5), speed, font=_font(False, 14), fill=TXT)
    d.text((584, 24), "K/s", font=_font(False, 11), fill=TXT)
    # small triangle (battery-saver glyph seen before the battery)
    d.polygon([(628, 34), (636, 20), (644, 34)], outline=TXT, width=2)
    _battery(d, 652, 20, battery_pct)


def _draw_nav_bar(d: ImageDraw.ImageDraw, bg=BG,
                  keyboard: bool = False) -> None:
    """Dark Android 3-button nav bar — his phone. Fix 21: NO divider
    line (real nav bar blends into #131314); back is a C-arc opening
    right + dot at top-right, recents is the mirror (arc opening left
    + dot at top-left), home is a circle — measured from his screenshots
    (zoomed). Fix 20 drew a plain C + divider, which looked wrong.
    Fix 23: `keyboard=True` draws the hide-keyboard icon (inverted-U
    arc + dot at bottom-left, his screenshot 8) instead of recents,
    and `bg` matches the suggestions screen (#282a2c)."""
    d.rectangle([0, H - NAV_H, W, H], fill=bg)
    cy = H - NAV_H // 2  # 1241
    # back: C arc (r=22) centred (185, cy), dot top-right
    d.arc([163, cy - 22, 207, cy + 22], start=90, end=270, fill=TXT, width=4)
    d.ellipse([203, cy - 26, 211, cy - 18], fill=TXT)
    # home: circle outline r=21
    d.ellipse([339, cy - 21, 381, cy + 21], outline=TXT, width=4)
    if keyboard:
        # keyboard open: hide-keyboard icon — inverted-U arc + dot at
        # bottom-left (his screenshot 8), NOT the recents C-arc.
        d.arc([521, cy - 22, 565, cy + 22], start=180, end=360, fill=TXT,
              width=4)
        d.ellipse([517, cy + 14, 525, cy + 22], fill=TXT)
    else:
        # recents: mirrored C arc centred (543, cy), dot top-left
        d.arc([521, cy - 22, 565, cy + 22], start=270, end=90, fill=TXT,
              width=4)
        d.ellipse([517, cy - 26, 525, cy - 18], fill=TXT)


def build_overlay(domain: str, time_str: str | None = None,
                  battery_pct: int = 82, tab_count: int = 1,
                  speed: str = "31.3", https: bool = True) -> Image.Image:
    """720x1280 RGBA overlay: opaque dark phone UI top + bottom,
    transparent middle. Toolbar: home icon, address pill (lock + domain),
    "+" button, tab-count square, 3-dot menu — exactly his layout."""
    if time_str is None:
        time_str = clock12(datetime.now(ZoneInfo("Asia/Karachi")), 0)
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    _draw_status_bar(d, time_str, speed, battery_pct)

    # ---- toolbar (dark) — Fix 21 geometry, measured from his screenshots
    # (scaled x0.78 vertically): pill y 74-148, home (47,105),
    # tab square 36px at (575,103), "+" at (475,103),
    # menu dots at x=668. Fix 20 had the tab-count too big and
    # the "+" and dots too far left. ----
    d.rectangle([0, STATUS_H, W, STATUS_H + ADDR_H], fill=BG)
    _home_icon(d, 47, STATUS_H + 47)
    # address pill: x 95-400, domain text (his screenshots show NO lock
    # icon in the pill — the URL text just starts at the left edge)
    d.rounded_rectangle([95, STATUS_H + 16, 400, STATUS_H + ADDR_H],
                        radius=37, fill=PILL)
    f = _font(False, 23)
    d.text((118, STATUS_H + 42),
           _truncate(d, domain, f, 400 - 118 - 14), font=f, fill=TXT)
    # "+" new tab button
    _plus(d, 475, STATUS_H + 45, half=11, color=TXT, width=5)
    # tab-count rounded square (36x36, centred on the real "4" square)
    d.rounded_rectangle([557, STATUS_H + 27, 593, STATUS_H + 63], radius=8,
                        outline=TXT, width=3)
    cnt = str(tab_count)
    cf = _font(False, 22)
    d.text((575 - _text_w(d, cnt, cf) // 2, STATUS_H + 31), cnt, font=cf,
           fill=TXT)
    # three-dot menu (real dots at x=668-676, y~94-118)
    _menu_dots(d, 668, STATUS_H + 36)

    _draw_nav_bar(d)
    return img


# ---- New Tab Page (his screenshot 1, GENERIC content only) ----
GOOGLE_COLORS = [(66, 133, 244), (234, 67, 53), (251, 188, 5),
                 (66, 133, 244), (52, 168, 83), (234, 67, 53)]


def _google_wordmark(d: ImageDraw.ImageDraw, cy: int, size: int = 74,
                     colors=None) -> None:
    """'Google' centred — the NTP doodle area. Fix 21: his doodle's
    letters are light silver-white (not brand colours), so the NTP
    doodle passes white; plain-text wordmark uses brand colours."""
    f = _font(True, size)
    word = "Google"
    cols = colors if colors is not None else GOOGLE_COLORS
    widths = [_text_w(d, ch, f) for ch in word]
    x = (W - sum(widths)) // 2
    for ch, w, col in zip(word, widths, cols):
        d.text((x, cy - size // 2), ch, font=f, fill=col + (255,))
        x += w


def _pill_button(d: ImageDraw.ImageDraw, x0: int, y0: int, x1: int, y1: int,
                 label: str, icon: str) -> None:
    """Dark rounded pill with a small icon + label (AI Mode / Incognito).
    Fix 21: fill is #292e36 (measured), font 26 (real text ~34px in 1640
    -> 26 here); icon centre x0+68, text x0+108 — measured positions."""
    d.rounded_rectangle([x0, y0, x1, y1], radius=(y1 - y0) // 2, fill=AI_PILL)
    cy = (y0 + y1) // 2
    cx = x0 + 68
    if icon == "ai":
        # real: magnifier with a small sparkle at its top-right
        d.ellipse([cx - 13, cy - 13, cx + 5, cy + 5], outline=TXT, width=3)
        d.line([cx + 2, cy + 2, cx + 12, cy + 12], fill=TXT, width=3)
        d.polygon([(cx + 11, cy - 19), (cx + 13, cy - 14), (cx + 18, cy - 12),
                   (cx + 13, cy - 10), (cx + 11, cy - 5), (cx + 9, cy - 10),
                   (cx + 4, cy - 12), (cx + 9, cy - 14)], fill=TXT)
    elif icon == "incognito":
        # hat: arc + brim, glasses below
        d.arc([cx - 13, cy - 12, cx + 13, cy + 8], start=180, end=360,
              fill=TXT, width=3)
        d.line([cx - 16, cy - 1, cx + 16, cy - 1], fill=TXT, width=3)
        d.ellipse([cx - 11, cy + 2, cx - 3, cy + 10], outline=TXT, width=2)
        d.ellipse([cx + 3, cy + 2, cx + 11, cy + 10], outline=TXT, width=2)
    f = _font(False, 26)
    d.text((x0 + 108, cy - 14), label, font=f, fill=TXT)


# Festive-doodle bokeh dots (deterministic) inside the doodle card.
DOODLE_DOTS = [
    (220, 205, 7, (255, 150, 50)), (260, 195, 5, (0, 200, 180)),
    (300, 210, 8, (255, 80, 120)), (350, 198, 5, (255, 210, 60)),
    (400, 208, 7, (80, 150, 255)), (450, 200, 5, (255, 100, 80)),
    (490, 215, 8, (0, 200, 180)), (230, 270, 6, (255, 210, 60)),
    (280, 278, 5, (255, 80, 120)), (330, 272, 7, (80, 150, 255)),
    (380, 280, 5, (255, 150, 50)), (430, 272, 6, (0, 200, 180)),
    (480, 278, 5, (255, 210, 60)), (505, 245, 6, (255, 100, 80)),
    (215, 240, 5, (80, 150, 255)), (500, 200, 4, (255, 150, 50)),
]


def build_ntp(time_str: str, speed: str = "31.3",
              tab_count: int = 4) -> Image.Image:
    """Full-screen opaque New Tab Page — his screenshot 1 layout, but
    ONLY generic demo content (his shortcuts + news are personal).
    Fix 21 geometry — every y/height/font is the REAL screenshot value
    x0.78 (phone is 720x1640, frame is 720x1280): doodle y 187-288,
    search pill y 337-449 (112 tall, was 80), AI pills y 476-554,
    shortcuts card y 593-772, news card y 799-1052. Colours are the
    measured hexes: bg #131314, cards #1e1f20, pill #35383b."""
    img = Image.new("RGBA", (W, H), BG)
    d = ImageDraw.Draw(img)
    _draw_status_bar(d, time_str, speed)

    # toolbar: home, generic avatar, tab count, menu (no address pill)
    d.rectangle([0, STATUS_H, W, STATUS_H + ADDR_H], fill=BG)
    _home_icon(d, 47, STATUS_H + 47)
    _avatar_generic(d, 475, STATUS_H + 48)
    d.rounded_rectangle([557, STATUS_H + 27, 593, STATUS_H + 63], radius=8,
                        outline=TXT, width=3)
    cf = _font(False, 22)
    cnt = str(tab_count)
    d.text((575 - _text_w(d, cnt, cf) // 2, STATUS_H + 31), cnt, font=cf,
           fill=TXT)
    _menu_dots(d, 668, STATUS_H + 36)

    # doodle: dark card + bokeh dots + white "Google" wordmark.
    # Real doodle bbox x198-521, y240-369 in 1640 -> y187-288 here.
    d.rounded_rectangle([198, 187, 521, 288], radius=18, fill=DOODLE_BG)
    for (dx, dy, dr, col) in DOODLE_DOTS:
        d.ellipse([dx - dr, dy - dr, dx + dr, dy + dr], fill=col + (255,))
    _google_wordmark(d, 240, size=76,
                     colors=[(235, 240, 245)] * 6)

    # search pill: + | "Search Google or type URL" | mic | Lens
    # Real pill x38-681, y432-575 in 1640 -> y337-449 here (112 tall).
    d.rounded_rectangle([38, 337, 682, 449], radius=56, fill=PILL)
    _plus(d, 92, 393, half=11, color=TXT, width=5)
    d.text((128, 375), "Search Google or type URL", font=_font(False, 27),
           fill=(200, 200, 200, 255))
    _mic(d, 530, 393)
    _lens(d, 618, 393)

    # AI Mode / Incognito pills (real y610-710 in 1640 -> y476-554)
    _pill_button(d, 65, 476, 355, 554, "AI Mode", "ai")
    _pill_button(d, 370, 476, 654, 554, "Incognito", "incognito")

    # shortcuts card — GENERIC (Wikipedia / Google / YouTube / News)
    # Real card y760-990 in 1640 -> y593-772; circles r=34 at cy=664.
    d.rounded_rectangle([32, 593, 688, 772], radius=22, fill=CARD_BG)
    shortcuts = [("W", "Wikipedia", (200, 200, 200)),
                 ("G", "Google", BLUE), ("play", "YouTube", (234, 67, 53)),
                 ("N", "News", (52, 168, 83))]
    for i, (ch, label, col) in enumerate(shortcuts):
        cx = 135 + i * 160
        d.ellipse([cx - 34, 630, cx + 34, 698], fill=CIRCLE_BG)
        if ch == "play":
            d.polygon([(cx - 10, 654), (cx - 10, 678), (cx + 14, 666)],
                      fill=col + (255,))
        else:
            lf = _font(True, 26)
            d.text((cx - _text_w(d, ch, lf) // 2, 652), ch, font=lf,
                   fill=col[:3] + (255,))
        sf = _font(False, 20)
        d.text((cx - _text_w(d, label, sf) // 2, 718), label, font=sf,
               fill=TXT)
    # Fix 23: a 5th shortcut half-cut at the card's right edge (his NTP
    # shows the row scrolling — the old frame ended after 4 circles
    # with empty card space). The overflow is covered so the circle
    # reads as clipped by the card edge, like a real scrolling row.
    cx = 700
    d.ellipse([cx - 34, 630, cx + 34, 698], fill=CIRCLE_BG)
    lf = _font(True, 26)
    d.text((cx - _text_w(d, "B", lf) // 2, 652), "B", font=lf,
           fill=(52, 168, 83, 255))
    sf = _font(False, 20)
    d.text((cx - _text_w(d, "Browser", sf) // 2, 718), "Browser", font=sf,
           fill=TXT)
    d.rectangle([689, 615, 720, 750], fill=BG)

    # news card — GENERIC demo headline (never his real feed)
    # Real card y1010-1330 in 1640 -> y799-1052; thumb 145x93 at (510,812).
    d.rounded_rectangle([32, 799, 688, 1052], radius=22, fill=CARD_BG)
    hf = _font(True, 30)
    lines = ["Cats sleep 70% of their", "lives — vets explain", "why it is normal"]
    y = 828
    for ln in lines:
        d.text((60, y), ln, font=hf, fill=TXT)
        y += 43
    # thumbnail: drawn gradient + play button
    thumb = Image.new("RGB", (145, 93), (30, 90, 110))
    td = ImageDraw.Draw(thumb)
    for i in range(93):
        td.line([(0, i), (145, i)],
                fill=(30 + i // 3, 90 - i // 4, 110 - i // 5))
    img.paste(thumb, (510, 812))
    d.rounded_rectangle([510, 812, 655, 905], radius=14, outline=CARD_BG,
                        width=2)
    d.polygon([(570, 838), (570, 872), (596, 855)], fill=TXT)
    sf = _font(False, 20)
    d.ellipse([60, 952, 84, 976], fill=(52, 168, 83, 255))
    d.text((98, 950), "Science Daily · 5h", font=sf, fill=TXT_DIM)
    _menu_dots(d, 645, 948)

    # Fix 23: a second news card peeking below the first (his NTP shows
    # the next card starting right under it); the old frame had empty
    # space from y~1052 to the nav bar.
    d.rounded_rectangle([32, 1075, 688, 1202], radius=22, fill=CARD_BG)
    d.rectangle([50, 1093, 200, 1180], fill=(30, 60, 90, 255))
    d.text((220, 1098), "Why Your Phone Battery", font=_font(True, 26),
           fill=TXT)
    d.text((220, 1132), "Dies So Fast", font=_font(True, 26), fill=TXT)
    d.text((220, 1168), "Android Authority  ·  3h", font=_font(False, 18),
           fill=TXT_DIM)

    _draw_nav_bar(d)
    return img


# ---- 3-dot menu panel (his screenshots 3/4) ----
def _menu_icon(d: ImageDraw.ImageDraw, kind: str, cx: int, cy: int,
               color=TXT) -> None:
    """One menu icon, ~28px, centred on (cx, cy)."""
    if kind == "back":
        d.arc([cx - 11, cy - 11, cx + 11, cy + 11], start=90, end=270,
              fill=color, width=3)
        d.polygon([(cx - 11, cy - 11), (cx - 11, cy + 1), (cx - 1, cy - 5)],
                  fill=color)
    elif kind == "forward":
        d.arc([cx - 11, cy - 11, cx + 11, cy + 11], start=270, end=90,
              fill=color, width=3)
        d.polygon([(cx + 11, cy - 11), (cx + 11, cy + 1), (cx + 1, cy - 5)],
                  fill=color)
    elif kind == "star":
        d.polygon([(cx, cy - 12), (cx + 4, cy - 4), (cx + 12, cy - 3),
                   (cx + 6, cy + 3), (cx + 8, cy + 12), (cx, cy + 7),
                   (cx - 8, cy + 12), (cx - 6, cy + 3), (cx - 12, cy - 3),
                   (cx - 4, cy - 4)], outline=color, width=2)
    elif kind == "download":
        d.line([cx, cy - 12, cx, cy + 6], fill=color, width=3)
        d.polygon([(cx - 7, cy - 1), (cx + 7, cy - 1), (cx, cy + 9)], fill=color)
        d.line([cx - 11, cy + 12, cx + 11, cy + 12], fill=color, width=3)
    elif kind == "refresh":
        d.arc([cx - 11, cy - 11, cx + 11, cy + 11], start=300, end=210,
              fill=color, width=3)
        d.polygon([(cx + 8, cy - 13), (cx + 13, cy - 2), (cx + 2, cy - 6)],
                  fill=color)
    elif kind == "newtab":
        d.rounded_rectangle([cx - 12, cy - 12, cx + 12, cy + 12], radius=5,
                            outline=color, width=3)
        _plus(d, cx, cy, half=6, color=color, width=3)
    elif kind == "incognito":
        d.arc([cx - 12, cy - 10, cx + 12, cy + 6], start=180, end=360,
              fill=color, width=3)
        d.line([cx - 14, cy, cx + 14, cy], fill=color, width=3)
        d.ellipse([cx - 10, cy + 3, cx - 2, cy + 11], outline=color, width=2)
        d.ellipse([cx + 2, cy + 3, cx + 10, cy + 11], outline=color, width=2)
    elif kind == "group":
        for ox, oy in ((-7, -7), (7, -7), (-7, 7), (7, 7)):
            d.rounded_rectangle([cx + ox - 5, cy + oy - 5, cx + ox + 5,
                                 cy + oy + 5], radius=2, outline=color, width=2)
    elif kind == "history":
        _clock_icon(d, cx, cy, color)
    elif kind == "trash":
        d.rectangle([cx - 9, cy - 8, cx + 9, cy + 11], outline=color, width=3)
        d.line([cx - 11, cy - 8, cx + 11, cy - 8], fill=color, width=3)
        d.line([cx - 4, cy - 12, cx + 4, cy - 12], fill=color, width=3)
    elif kind == "sliders":
        for yy, xx in ((-8, -6), (0, 6), (8, -4)):
            d.line([cx - 11, cy + yy, cx + 11, cy + yy], fill=color, width=2)
            d.ellipse([cx + xx - 4, cy + yy - 4, cx + xx + 4, cy + yy + 4],
                      fill=color)
    elif kind == "bookmarks":
        _menu_icon(d, "star", cx, cy, color)
    elif kind == "recent":
        d.rounded_rectangle([cx - 12, cy - 10, cx + 12, cy + 10], radius=3,
                            outline=color, width=3)
        d.line([cx - 4, cy - 10, cx - 4, cy + 10], fill=color, width=2)
    elif kind == "share":
        for px, py in ((-8, -8), (8, 0), (-8, 8)):
            d.ellipse([cx + px - 4, cy + py - 4, cx + px + 4, cy + py + 4],
                      fill=color)
        d.line([cx - 8, cy - 8, cx + 8, cy], fill=color, width=2)
        d.line([cx - 8, cy + 8, cx + 8, cy], fill=color, width=2)
    elif kind == "find":
        d.rounded_rectangle([cx - 9, cy - 12, cx + 9, cy + 12], radius=2,
                            outline=color, width=2)
        d.ellipse([cx - 2, cy - 1, cx + 8, cy + 9], outline=color, width=2)
        d.line([cx + 6, cy + 7, cx + 10, cy + 11], fill=color, width=2)
    elif kind == "translate":
        d.text((cx - 11, cy - 13), "G", font=_font(True, 22), fill=color)
        d.line([cx + 2, cy + 8, cx + 11, cy - 8], fill=color, width=2)
        d.line([cx + 11, cy - 8, cx + 11, cy + 8], fill=color, width=2)
    elif kind == "reading":
        d.rounded_rectangle([cx - 9, cy - 12, cx + 9, cy + 12], radius=2,
                            outline=color, width=2)
        for yy in (-6, 0, 6):
            d.line([cx - 5, cy + yy, cx + 5, cy + yy], fill=color, width=2)
    elif kind == "install":
        d.rectangle([cx - 11, cy - 10, cx + 11, cy + 6], outline=color, width=3)
        d.line([cx, cy + 6, cx, cy + 12], fill=color, width=2)
        d.line([cx - 6, cy + 12, cx + 6, cy + 12], fill=color, width=2)
    elif kind == "desktop":
        d.rectangle([cx - 12, cy - 10, cx + 12, cy + 6], outline=color, width=3)
        d.line([cx, cy + 6, cx, cy + 12], fill=color, width=3)
        d.line([cx - 7, cy + 12, cx + 7, cy + 12], fill=color, width=3)
    elif kind == "settings":
        # Fix 23: a proper gear — chunky teeth straddling the ring.
        # The old version (thin spokes) read as a sun, not a cog.
        d.ellipse([cx - 8, cy - 8, cx + 8, cy + 8], outline=color, width=3)
        for a in range(0, 360, 45):
            r = math.radians(a)
            tx = cx + 11 * math.cos(r)
            ty = cy + 11 * math.sin(r)
            d.rectangle([tx - 2.5, ty - 2.5, tx + 2.5, ty + 2.5],
                        fill=color)
    elif kind == "help":
        d.ellipse([cx - 12, cy - 12, cx + 12, cy + 12], outline=color, width=3)
        d.text((cx - 5, cy - 11), "?", font=_font(True, 20), fill=color)


MENU_ITEMS = [
    ("newtab", "New tab"), ("incognito", "New Incognito tab"),
    ("group", "Add tab to new group"), None,
    ("history", "History"), ("trash", "Delete browsing data"),
    ("sliders", "Site controls"), None,
    ("download", "Downloads"), ("bookmarks", "Bookmarks"),
    ("recent", "Recent tabs"), None,
    ("share", "Share…"), ("find", "Find in page"),
    ("translate", "Translate…"), ("reading", "Show Reading mode"),
    ("install", "Install and create shortcut"), ("desktop", "Desktop site"),
    None, ("settings", "Settings"), ("help", "Help & feedback"),
]


def build_menu(time_str: str, speed: str = "31.3") -> Image.Image:
    """3-dot menu panel over a dimmed page — his screenshots 3/4.
    Fix 21: panel is #37393b (measured — LIGHTER than Fix 20's #2e2e2e),
    x 195-720, y 72-1202; top-row circles r=27 (was 34); item font 23
    (was 28); rows pitch 54. Panel top y=72 (real 92 in 1640)."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    # dim the page behind (status bar + nav bar stay undimmed)
    d.rectangle([0, STATUS_H, W, H - NAV_H], fill=(0, 0, 0, 130))
    # panel
    d.rounded_rectangle([195, 72, 720, 1202], radius=27, fill=MENU_BG)
    # top row: 5 round buttons (real circles ~70px dia in 1640 -> 55 here)
    top_icons = [("back", TXT), ("forward", TXT_FAINT), ("star", TXT),
                 ("download", TXT), ("refresh", TXT)]
    for i, (kind, col) in enumerate(top_icons):
        cx = 255 + i * 95
        d.ellipse([cx - 27, 117, cx + 27, 171], fill=BG)
        _menu_icon(d, kind, cx, 144, col)
    # items
    y = 190
    f = _font(False, 23)
    for item in MENU_ITEMS:
        if item is None:
            d.line([215, y + 6, 700, y + 6], fill=DIVIDER, width=2)
            y += 14
            continue
        kind, label = item
        _menu_icon(d, kind, 243, y + 14)
        d.text((300, y), label, font=f, fill=TXT)
        if kind == "desktop":
            d.rounded_rectangle([656, y, 684, y + 28], radius=4,
                                outline=TXT, width=3)
        y += 54
    _draw_status_bar(d, time_str, speed)
    _draw_nav_bar(d)
    return img


# ---- omnibox suggestions + Gboard (his screenshots 7/8, GENERIC rows) ----
SUGGESTIONS = ["wikipedia", "github", "weather today", "news",
               "youtube", "maps", "translate", "calculator"]


# ---- Gboard geometry (Fix 22): ONE spec shared by the renderer and the
# task, so a logged keypress lands on exactly the key that is drawn.
# (labels, widths, x0) per row; row tops are y0 + KEYBOARD_ROW_DY.
# Fix 23: re-measured from his screenshot 8 (224033) — toolbar strip
# y0..y0+81, row tops y0+81/+162/+240/+320, key height 63 (Fix 21
# measured the PITCH ~110px in 1640 as the key height, so keys were
# 82 tall and the whole keyboard sat ~27px too high). ----
KEYBOARD_Y0 = 807
KEYBOARD_ROW_DY = [81, 162, 240, 320]
KEYBOARD_KEY_H = 63
KEYBOARD_ROWS = [
    (list("qwertyuiop"), [64] * 10, 4),
    (list("asdfghjkl"), [64] * 9, 40),
    (["shift"] + list("zxcvbnm") + ["back"], [76] + [64] * 7 + [76], 28),
    (["?123", "/", "globe", "English", ".", "go"],
     [76, 64, 64, 288, 64, 76], 24),
]


def key_center(char: str, y0: int = KEYBOARD_Y0) -> tuple[float, float, float, float]:
    """Centre (cx, cy) + (w, h) of a drawn Gboard key, in 720x1280
    output coords. The task logs one 'key' event per typed character
    with these coords so the converter can ripple + highlight the exact
    key that was pressed — real typing, not a static keyboard picture."""
    for r, (labels, widths, x0) in enumerate(KEYBOARD_ROWS):
        y = y0 + KEYBOARD_ROW_DY[r]
        x = x0
        for w, lab in zip(widths, labels):
            if lab == char:
                return (x + w / 2, y + KEYBOARD_KEY_H / 2,
                        float(w), float(KEYBOARD_KEY_H))
            x += w + 8
    raise KeyError(f"no drawn key for {char!r}")


def _draw_keyboard(d: ImageDraw.ImageDraw, y0: int = 807) -> None:
    """Gboard-style dark keyboard, bottom of the screen. Icons are drawn
    with primitives (no emoji glyphs — NotoSans lacks them).
    Fix 23: geometry re-measured from his screenshot 8 (224033):
    toolbar strip y0..y0+81 (bg #292e33), key area y0+81..nav bar (bg
    #1e2125), keys 63 tall, pitch 80 — Fix 21's keys were 82 tall and
    the keyboard sat ~27px too high. Toolbar icons are ~2x bigger than
    Fix 22 drew them (real icons are 55-70px, not 28px): 2x2 grid
    squares (not 3x3 dots), sticker with folded corner, GIF dimmed
    (disabled), clipboard with 3 text lines, a proper toothed gear
    (not a sun), and a WHITE mic on a 64px grey circle. Numbers sit
    top-RIGHT of each key (was top-left)."""
    d.rectangle([0, y0, W, y0 + 81], fill=KB_TOOLBAR)
    d.rectangle([0, y0 + 81, W, H - NAV_H], fill=KB_AREA)
    cy = y0 + 40  # toolbar icon centre line
    # grid: 2x2 big rounded squares (real is NOT 3x3 dots)
    for dx, dy in ((0, 0), (32, 0), (0, 32), (32, 32)):
        d.rounded_rectangle([34 + dx, cy - 28 + dy, 34 + dx + 26,
                             cy - 28 + dy + 26], radius=6, fill=TXT_DIM)
    # sticker: rounded square with folded top-right corner + smiley
    d.rounded_rectangle([130, cy - 20, 170, cy + 20], radius=5,
                        outline=TXT_DIM, width=2)
    d.polygon([(170, cy - 20), (170, cy - 8), (158, cy - 20)], fill=TXT_DIM)
    d.ellipse([144, cy - 6, 148, cy - 2], fill=TXT_DIM)
    d.ellipse([152, cy - 6, 156, cy - 2], fill=TXT_DIM)
    d.arc([143, cy - 4, 157, cy + 10], start=20, end=160, fill=TXT_DIM,
          width=2)
    # GIF: dimmed — real Gboard shows it disabled
    f = _font(True, 26)
    d.text((245 - _text_w(d, "GIF", f) // 2, cy - 14), "GIF", font=f,
           fill=(110, 110, 110, 255))
    # clipboard: outline + clip tab + 3 text lines (was an empty box)
    d.rounded_rectangle([342, cy - 18, 378, cy + 18], radius=4,
                        outline=TXT_DIM, width=2)
    d.rounded_rectangle([354, cy - 22, 366, cy - 14], radius=2,
                        outline=TXT_DIM, width=2)
    for dy in (-6, 0, 6):
        d.line([349, cy + dy, 371, cy + dy], fill=TXT_DIM, width=2)
    # smiley
    d.ellipse([445, cy - 20, 485, cy + 20], outline=TXT_DIM, width=2)
    d.ellipse([459, cy - 8, 463, cy - 4], fill=TXT_DIM)
    d.ellipse([467, cy - 8, 471, cy - 4], fill=TXT_DIM)
    d.arc([458, cy - 2, 472, cy + 12], start=20, end=160, fill=TXT_DIM,
          width=2)
    # gear: toothed cog (real Gboard), not a sun
    for a in range(0, 360, 45):
        r = math.radians(a)
        tx = 570 + 24 * math.cos(r)
        ty = cy + 24 * math.sin(r)
        d.rectangle([tx - 4, ty - 4, tx + 4, ty + 4], fill=TXT_DIM)
    d.ellipse([570 - 18, cy - 18, 570 + 18, cy + 18], outline=TXT_DIM,
              width=5)
    # mic: WHITE mic on a 64px grey circle (real mic is white, and the
    # circle is much bigger than the 28px Fix 22 drew)
    d.ellipse([633, cy - 32, 697, cy + 32], fill=(58, 63, 68, 255))
    d.rounded_rectangle([659, cy - 18, 671, cy + 8], radius=6, fill=TXT)
    d.arc([654, cy - 6, 676, cy + 22], start=0, end=180, fill=TXT, width=3)
    d.line([665, cy + 18, 665, cy + 26], fill=TXT, width=3)
    d.line([658, cy + 26, 672, cy + 26], fill=TXT, width=3)
    row_ys = [y0 + dy for dy in KEYBOARD_ROW_DY]
    nums = "1234567890"
    # (labels, widths, x0) per row
    rows = KEYBOARD_ROWS
    h = KEYBOARD_KEY_H
    for r, (labels, widths, x0) in enumerate(rows):
        y = row_ys[r]
        x = x0
        for w, lab in zip(widths, labels):
            if lab == "go":
                d.ellipse([x + 6, y + 6, x + w - 6, y + h - 6], fill=BLUE)
                d.line([x + 22, y + h // 2, x + w - 22, y + h // 2],
                       fill=(31, 31, 31, 255), width=5)
                d.polygon([(x + w - 26, y + h // 2),
                           (x + w - 38, y + h // 2 - 10),
                           (x + w - 38, y + h // 2 + 10)],
                          fill=(31, 31, 31, 255))
            elif lab == "shift":
                d.rounded_rectangle([x, y, x + w, y + h], radius=8, fill=KEY)
                d.polygon([(x + w // 2, y + 16), (x + w // 2 - 12, y + 32),
                           (x + w // 2 + 12, y + 32)], outline=TXT, width=3)
                d.line([x + w // 2, y + 32, x + w // 2, y + 44], fill=TXT,
                       width=3)
            elif lab == "back":
                d.rounded_rectangle([x, y, x + w, y + h], radius=8, fill=KEY)
                d.rounded_rectangle([x + 16, y + 19, x + w - 16, y + 40],
                                    radius=4, outline=TXT, width=3)
                _close_x(d, x + w // 2, y + h // 2, half=7, color=TXT)
            elif lab == "globe":
                d.rounded_rectangle([x, y, x + w, y + h], radius=8, fill=KEY)
                d.ellipse([x + 18, y + 15, x + w - 18, y + h - 15],
                          outline=TXT, width=3)
                d.line([x + w // 2, y + 15, x + w // 2, y + h - 15],
                       fill=TXT, width=2)
                d.line([x + 18, y + h // 2, x + w - 18, y + h // 2],
                       fill=TXT, width=2)
            else:
                fill = KEY_SPACE if lab == "English" else KEY
                d.rounded_rectangle([x, y, x + w, y + h], radius=8, fill=fill)
                f = _font(False, 24)
                d.text((x + w // 2 - _text_w(d, lab, f) // 2, y + 17), lab,
                       font=f, fill=TXT)
                if r == 0:
                    nf = _font(False, 11)
                    d.text((x + w - 18, y + 4), nums[labels.index(lab)],
                           font=nf, fill=TXT_DIM)
            x += w + 8


def build_suggestions(time_str: str, speed: str = "31.3",
                      query: str = "", kb_dy: int = 0) -> Image.Image:
    """Omnibox focused: full-width search pill + suggestion rows +
    keyboard — his screenshots 7/8. Suggestions are GENERIC, never his
    real history. Fix 21: bg #1b1b1b (measured), pill y 55-141
    (86 tall, was 68), rows pitch 90 (was 76), font 24 (was 30).
    Fix 22: `query` is the text typed SO FAR ("" at open — the pill
    used to show the whole word from the first frame, which is how the
    fake typing gave itself away). Rows are prefix-filtered like real
    Chrome (matches first, then the rest), a caret blinks after the
    text, and the keyboard slides up from kb_dy (220 -> 0 over the
    first 0.3s of the window, and back down when it closes).
    Fix 23: the whole screen is #282a2c (measured 224037) — the rows
    sit on a rounded #1b1b1b panel, they are NOT flat full-width rows
    on the page bg. Pill y 70-144 (real 90-185 in 1640); rows start
    y=200, pitch 86 (real ~110px in 1640); status/nav bars are
    #282a2c too, and the nav bar shows the hide-keyboard icon."""
    img = Image.new("RGBA", (W, H), SUGG_SCREEN)
    d = ImageDraw.Draw(img)
    _draw_status_bar(d, time_str, speed, bg=SUGG_SCREEN)
    # full-width search pill (real y 70-144)
    d.rounded_rectangle([16, 70, 704, 144], radius=37, fill=PILL)
    _plus(d, 70, 107, half=11, color=TXT, width=5)
    f = _font(False, 24)
    d.text((110, 92), query or "Search Google or type URL", font=f, fill=TXT)
    if query:
        # typing caret just after the last letter
        cx = 110 + _text_w(d, query, f) + 6
        d.line([cx, 96, cx, 118], fill=TXT, width=3)
    _mic(d, 535, 107)
    _lens(d, 620, 107)
    # rounded panel behind the rows (real panel top y~150, sides
    # x 16-704); it stretches down to meet the keyboard as it slides.
    d.rounded_rectangle([16, 150, 704, min(1202, 807 + kb_dy)], radius=24,
                        fill=SUGG_BG)
    # suggestion rows: prefix matches first (real Chrome narrows the
    # list as you type), then the remaining generic rows
    pref = (query or "").lower()
    rows = [s for s in SUGGESTIONS if s.lower().startswith(pref)]
    rows += [s for s in SUGGESTIONS if s not in rows]
    y = 200
    for s in rows:
        _clock_icon(d, 70, y + 43)
        d.text((115, y + 29), s, font=_font(False, 24), fill=TXT)
        _diag_arrow(d, 655, y + 43)
        d.line([16, y + 86, 704, y + 86], fill=DIVIDER, width=2)
        y += 86
        if y > 720:
            break
    _draw_keyboard(d, 807 + kb_dy)
    _draw_nav_bar(d, bg=SUGG_SCREEN, keyboard=True)
    return img


# ---- tab switcher (dark, his screenshot 5) ----
# Fix 23: cards re-measured from his screenshot 5 (224053) — Fix 21
# measured the row height in 1640px (435) and used it as the 1280
# value, so cards were 444 tall and the 2nd row was cut off by the
# nav bar. Real: row1 y 250-589, row2 y 617-940 (scaled), cards
# 320x330, margin 30, row gap 28, col gap 20.
CARD_W, CARD_H = 320, 330
CARD_GAP_X, CARD_GAP_Y, MARGIN = 20, 28, 30
SWITCHER_ROW0_Y = 250
SWITCHER_TOP_H = 110


def card_rect(index: int) -> tuple[int, int, int, int]:
    """Card bounding box (x0, y0, x1, y1) in the 720x1280 frame.
    Fix 23: first row starts y=250 (real 320 in 1640); cards 320x330."""
    col = index % 2
    row = index // 2
    x0 = MARGIN + col * (CARD_W + CARD_GAP_X)
    y0 = SWITCHER_ROW0_Y + row * (CARD_H + CARD_GAP_Y)
    return x0, y0, x0 + CARD_W, y0 + CARD_H


def _fit_thumb(path: Path, w: int, h: int) -> Image.Image:
    """Page screenshot cropped/resized to fill a w x h thumbnail."""
    im = Image.open(path).convert("RGB")
    iw, ih = im.size
    scale = max(w / iw, h / ih)
    im = im.resize((int(iw * scale) + 1, int(ih * scale) + 1), Image.BICUBIC)
    x = (im.width - w) // 2
    y = 0  # top of the page — like Chrome shows
    return im.crop((x, y, x + w, y + h))


def build_tab_switcher(cards: list[dict], clock: str | None = None,
                       speed: str = "31.3") -> Image.Image:
    """Full-screen opaque dark Chrome Android tab grid — his screenshot 5.
    cards: [{"title", "domain", "image", "favicon": (letter, (r,g,b))}]."""
    img = Image.new("RGBA", (W, H), BG)
    d = ImageDraw.Draw(img)
    _draw_status_bar(d, clock or "", speed)

    # top bar: blue "+" button, centre pill with count + grid icon, menu
    # Fix 23: "+" is 79x62 at (32,75)-(111,137) and the centre pill is
    # only 80 wide (276-356) — Fix 21 drew it 180 wide with the grid
    # icon at x=390, outside the real pill (measured 224053).
    top = STATUS_H
    d.rounded_rectangle([32, 75, 111, 137], radius=16, fill=BLUE)
    _plus(d, 71, 106, half=14, color=(31, 31, 31, 255), width=5)
    d.rounded_rectangle([276, 75, 356, 137], radius=31, fill=PANEL)
    cnt = str(len(cards))
    cf = _font(True, 24)
    d.text((293, 92), cnt, font=cf, fill=TXT)
    for ox, oy in ((0, 0), (14, 0), (0, 14), (14, 14)):
        d.rounded_rectangle([322 + ox, 98 + oy, 322 + ox + 10,
                             98 + oy + 10], radius=2, fill=TXT)
    _menu_dots(d, 668, 101)

    # "Search your tabs" pill (real y 208-287 in 1640 -> y 162-224).
    # Real pill has NO magnifier icon — text only, starting x~64.
    d.rounded_rectangle([32, 162, 688, 224], radius=31, fill=SEARCH_TABS)
    d.text((64, 178), "Search your tabs", font=_font(False, 24),
           fill=TXT_DIM)

    # grid of tab cards
    for i, card in enumerate(cards):
        x0, y0, x1, y1 = card_rect(i)
        d.rounded_rectangle([x0, y0, x1, y1], radius=24, fill=CARD)
        if i == 0:  # most recent tab: light-blue border, like his phone
            d.rounded_rectangle([x0, y0, x1, y1], radius=24, outline=BLUE,
                                width=4)
        # header: favicon + title + close X (title is REGULAR 23, was
        # bold 26 — real titles are not bold)
        letter, col = card.get("favicon", ("W", (120, 120, 120)))
        d.ellipse([x0 + 14, y0 + 12, x0 + 51, y0 + 49],
                  fill=tuple(col[:3]) + (255,))
        lf = _font(True, 18)
        d.text((x0 + 32 - _text_w(d, letter, lf) // 2, y0 + 18), letter,
               font=lf, fill=(255, 255, 255, 255))
        title = card.get("title", "Wikipedia")
        tf = _font(False, 23)
        title = _truncate(d, title, tf, CARD_W - 58 - 56)
        d.text((x0 + 60, y0 + 14), title, font=tf, fill=TXT)
        _close_x(d, x1 - 28, y0 + 30, half=9, color=TXT)
        # thumbnail
        thumb = _fit_thumb(Path(card["image"]), CARD_W - 4, CARD_H - 62)
        mask = Image.new("L", (CARD_W - 4, CARD_H - 62), 0)
        md = ImageDraw.Draw(mask)
        md.rounded_rectangle([0, 0, CARD_W - 4, CARD_H - 62], radius=18,
                             fill=255)
        img.paste(thumb, (x0 + 2, y0 + 60), mask)

    _draw_nav_bar(d)
    return img


# ---- touch ripple (LIGHT — pages are dark now) ----
def _ease_out(t: float) -> float:
    return 1.0 - (1.0 - t) ** 3


def _draw_ripple(layer: ImageDraw.ImageDraw, cx: float, cy: float,
                 radius: float, alpha: int, color=RIPPLE) -> None:
    """Phone touch circle: soft filled disc + slightly stronger ring.
    Light grey — the Fix 19 dark-grey ripple would be invisible on the
    dark pages of Fix 20."""
    if alpha <= 0 or radius <= 0:
        return
    fill = color + (alpha,)
    ring = color + (min(255, alpha + 60),)
    layer.ellipse([cx - radius, cy - radius, cx + radius, cy + radius],
                  fill=fill)
    layer.ellipse([cx - radius, cy - radius, cx + radius, cy + radius],
                  outline=ring, width=4)


def _ripple_frame(events: list[dict], ft: float, layer: ImageDraw.ImageDraw,
                  switcher_cards: list[dict],
                  ripple_color=RIPPLE) -> None:
    """Draw every ripple active at frame time ft (seconds into the clip)."""
    for ev in events:
        kind = ev["kind"]
        if kind == "tap":
            dt = ft - ev["t"]
            if 0 <= dt < 0.6:
                p = _ease_out(dt / 0.6)
                if ev.get("space", "page") == "page":
                    cx, cy = page_to_out(ev["x"], ev["y"])
                    # Taps on the real page live inside the shown area
                    # (y 148..1202); anything below is off-screen.
                    if not (PAGE_Y <= cy <= PAGE_Y + PAGE_H):
                        continue
                else:
                    # Tap on the drawn phone UI itself (search pill, menu
                    # button, ...) — the ripple belongs on the UI.
                    cx, cy = ev["x"], ev["y"]
                _draw_ripple(layer, cx, cy, 18 + 42 * p,
                             int(120 * (1 - p)), ripple_color)
        elif kind == "key":
            # Fix 22 — a keypress on the drawn Gboard: the key lights up
            # (lighter fill for 0.25s) and a ripple blooms on it, exactly
            # like a finger tapping that key. Without this the keyboard
            # was a static picture and the typing was fake.
            dt = ft - ev["t"]
            if 0 <= dt < 0.35:
                p = _ease_out(dt / 0.35)
                cx, cy = ev["x"], ev["y"]
                if ev.get("char") != "go":
                    w = ev.get("w", 64)
                    h = ev.get("h", KEYBOARD_KEY_H)
                    layer.rounded_rectangle(
                        [cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2],
                        radius=8, fill=(95, 100, 105, int(90 * (1 - p))))
                _draw_ripple(layer, cx, cy, 12 + 26 * p,
                             int(120 * (1 - p)), ripple_color)
        elif kind == "swipe":
            dt = ft - ev["t"]
            dur = ev["dur"]
            if 0 <= dt <= dur + 0.3:
                pts = ev.get("pts") or [[ev["x0"], ev["y0"]],
                                        [ev["x1"], ev["y1"]]]
                frac = min(1.0, dt / dur) if dur > 0 else 1.0
                e = frac * frac * (3 - 2 * frac)
                pos = e * (len(pts) - 1)
                i = min(len(pts) - 2, int(pos))
                f = pos - i
                x = pts[i][0] + (pts[i + 1][0] - pts[i][0]) * f
                y = pts[i][1] + (pts[i + 1][1] - pts[i][1]) * f
                if not (0 <= x <= 412 and 0 <= y <= 915):
                    continue
                cx, cy = page_to_out(x, y)
                if not (PAGE_Y <= cy <= PAGE_Y + PAGE_H):
                    continue
                fade = 1.0 if dt <= dur else 1.0 - (dt - dur) / 0.3
                _draw_ripple(layer, cx, cy, 20, int(150 * fade), ripple_color)
                # Fix 22: ONE faint trailing dot — the old 3-dot trail
                # read as separate bubbles floating on the page; a real
                # phone shows a single circle following the finger.
                back = e - 0.06
                if back > 0:
                    pos2 = back * (len(pts) - 1)
                    i2 = min(len(pts) - 2, int(pos2))
                    f2 = pos2 - i2
                    x2 = pts[i2][0] + (pts[i2 + 1][0] - pts[i2][0]) * f2
                    y2 = pts[i2][1] + (pts[i2 + 1][1] - pts[i2][1]) * f2
                    if 0 <= x2 <= 412 and 0 <= y2 <= 915:
                        cx2, cy2 = page_to_out(x2, y2)
                        if PAGE_Y <= cy2 <= PAGE_Y + PAGE_H:
                            _draw_ripple(layer, cx2, cy2, 12,
                                         int(35 * fade), ripple_color)
        elif kind in ("tabs_open", "tabs_close"):
            dt = ft - ev["t"]
            if 0 <= dt < 0.6:
                p = _ease_out(dt / 0.6)
                if kind == "tabs_open":
                    cx, cy = ev["x"], ev["y"]
                else:
                    x0, y0, x1, y1 = card_rect(ev["card"])
                    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
                _draw_ripple(layer, cx, cy, 18 + 42 * p,
                             int(120 * (1 - p)), ripple_color)


def _probe(src: Path) -> tuple[float, int, int]:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=avg_frame_rate,width,height",
         "-of", "json", str(src)], capture_output=True, text=True, check=True)
    s = json.loads(out.stdout)["streams"][0]
    num, den = (int(v) for v in s["avg_frame_rate"].split("/"))
    return num / den, int(s["width"]), int(s["height"])


def _windows(events: list[dict], name: str) -> list[tuple[float, float]]:
    """(open, close) windows for a drawn full-screen window."""
    wins: list[tuple[float, float]] = []
    start = None
    for e in events:
        if e["kind"] == f"{name}_open":
            start = e["t"]
        elif e["kind"] == f"{name}_close" and start is not None:
            wins.append((start, e["t"]))
            start = None
    return wins


def convert(src: Path, out: Path, crop: tuple[int, int, int, int],
            domain: str, events_path: Path | None = None,
            cards_dir: Path | None = None,
            time_str: str | None = None,
            ripple_color=RIPPLE) -> Path:
    """Per-frame convert: crop page, scale to 720x1054, draw dark phone UI,
    ripples and the logged full-screen windows (NTP / suggestions / menu /
    tab switcher). Returns output path."""
    events: list[dict] = []
    wall_start: datetime | None = None
    if events_path and events_path.exists():
        data = json.loads(events_path.read_text())
        events = data.get("events", [])
        if data.get("wall_start"):
            wall_start = datetime.fromisoformat(data["wall_start"])

    cards: list[dict] = []
    if cards_dir and (cards_dir / "cards.json").exists():
        cards = json.loads((cards_dir / "cards.json").read_text())
        for c in cards:
            c["image"] = str(cards_dir / c["image"])
    switcher_win: tuple[float, float] | None = None
    for (a, b) in _windows(events, "tabs"):
        switcher_win = (a, b)
    ntp_wins = _windows(events, "ntp")
    suggest_wins = _windows(events, "suggest")
    menu_wins = _windows(events, "menu")
    # address-bar text follows real navigations (domain events)
    domain_evs = sorted([e for e in events if e["kind"] == "domain"],
                        key=lambda e: e["t"])

    # Fix 23: the pill used to show the --domain default before the
    # first domain event fired (the first ~2s showed the wrong domain),
    # and it flipped the instant a navigation committed while the page
    # only painted ~0.8s later. Default to the FIRST domain event's
    # address, and delay every flip by the measured paint lag.
    ADDR_SETTLE = 0.8
    first_addr = domain_evs[0]["addr"] if domain_evs else domain

    def addr_at(ft: float) -> str:
        addr = first_addr
        for e in domain_evs:
            if e["t"] <= ft - ADDR_SETTLE:
                addr = e["addr"]
        return addr

    def in_win(wins: list[tuple[float, float]], ft: float):
        for a, b in wins:
            if a <= ft < b:
                return (a, b)
        return None

    def suggest_query(ft: float) -> str:
        # Fix 22: the pill text grows letter by letter from the logged
        # 'key' events — the old version returned the whole query from
        # the first frame, which is how the fake typing gave itself away.
        opens = [e["t"] for e in events
                 if e["kind"] == "suggest_open" and e["t"] <= ft]
        if not opens:
            return ""
        start = opens[-1]
        return "".join(e["char"] for e in events
                       if e["kind"] == "key" and start <= e["t"] <= ft
                       and e["char"] != "go")

    fps, src_w, src_h = _probe(src)
    cx, cy, cw, ch = crop
    dec = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-i", str(src), "-f", "rawvideo",
         "-pix_fmt", "rgb24", "-"],
        stdout=subprocess.PIPE)
    enc = subprocess.Popen(
        ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
         "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "26",
         "-pix_fmt", "yuv420p", str(out)],
        stdin=subprocess.PIPE)
    assert dec.stdout is not None and enc.stdin is not None
    raw_size = src_w * src_h * 3  # raw x11grab frame (RECORD_SIZE, even height)
    overlay_cache: dict = {}
    screen_cache: dict = {}
    n = 0
    try:
        while True:
            raw = dec.stdout.read(raw_size)
            if len(raw) < raw_size:
                break
            ft = n / fps
            frame = Image.frombytes("RGB", (src_w, src_h), raw)
            page = frame.crop((cx, cy, cx + cw, cy + ch)).resize(
                (W, PAGE_H), Image.BICUBIC)
            canvas = Image.new("RGB", (W, H), (0, 0, 0))
            canvas.paste(page, (0, PAGE_Y))
            # live 12-hour clock + cycling data speed
            clk = clock12(wall_start, ft) if wall_start else (time_str or "")
            spd = speed_at(ft)
            count = 1
            for e in events:
                if e["kind"] == "tab_count" and e["t"] <= ft - ADDR_SETTLE:
                    count = e["count"]
            addr = addr_at(ft)
            key = (clk, count, addr, spd)
            if key not in overlay_cache:
                overlay_cache[key] = build_overlay(addr, clk, tab_count=count,
                                                   speed=spd)
            canvas = Image.alpha_composite(canvas.convert("RGBA"),
                                           overlay_cache[key])
            # ripples on their own transparent layer
            ripple = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            _ripple_frame(events, ft, ImageDraw.Draw(ripple), cards,
                          ripple_color)
            # full-screen windows replace (or cover) the page
            ntp = in_win(ntp_wins, ft)
            sug = in_win(suggest_wins, ft)
            menu = in_win(menu_wins, ft)
            if ntp is not None:
                skey = ("ntp", clk, spd)
                if skey not in screen_cache:
                    screen_cache[skey] = build_ntp(clk, spd, tab_count=count)
                canvas = screen_cache[skey]
            elif sug is not None:
                a, b = sug
                # Fix 22: the keyboard slides up over the first 0.3s of
                # the window and back down over the last 0.25s (real
                # Gboard motion) instead of popping in fully formed.
                open_dy = int((1 - min(1.0, (ft - a) / 0.3)) * 220) \
                    if ft - a < 0.3 else 0
                close_dy = int((1 - min(1.0, (b - ft) / 0.25)) * 220) \
                    if b - ft < 0.25 else 0
                kb_dy = (max(open_dy, close_dy) // 22) * 22
                q = suggest_query(ft)
                skey = ("sug", clk, spd, q, kb_dy)
                if skey not in screen_cache:
                    screen_cache[skey] = build_suggestions(
                        clk, spd, q, kb_dy)
                canvas = screen_cache[skey]
            elif menu is not None:
                a, b = menu
                skey = ("menu", clk, spd)
                if skey not in screen_cache:
                    screen_cache[skey] = build_menu(clk, spd)
                # Fix 22: menu fades in/out over 0.25s instead of
                # appearing and vanishing in a single frame.
                comp = Image.alpha_composite(canvas.convert("RGBA"),
                                             screen_cache[skey])
                alpha = min(1.0, (ft - a) / 0.25, (b - ft) / 0.25)
                canvas = Image.blend(canvas.convert("RGBA"), comp,
                                     max(0.0, alpha))
            elif switcher_win and switcher_win[0] <= ft < switcher_win[1]:
                a, b = switcher_win
                skey = ("switcher", clk, spd)
                if skey not in screen_cache:
                    screen_cache[skey] = build_tab_switcher(cards, clk, spd)
                alpha = min(1.0, (ft - a) / 0.25, (b - ft) / 0.25)
                canvas = Image.blend(canvas.convert("RGBA"),
                                     screen_cache[skey].convert("RGBA"),
                                     max(0.0, alpha))
            canvas = Image.alpha_composite(canvas.convert("RGBA"), ripple)
            enc.stdin.write(canvas.convert("RGB").tobytes())
            n += 1
    finally:
        dec.stdout.close()
        dec.wait()
        enc.stdin.close()
        enc.wait()
    print(f"[mobile-overlay] wrote {out} ({n} frames, {out.stat().st_size} bytes)")
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description="Full-mobile look converter (Fix 20)")
    ap.add_argument("--src", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--crop-x", type=int, default=10)
    ap.add_argument("--crop-y", type=int, default=94)
    ap.add_argument("--crop-w", type=int, default=400)
    ap.add_argument("--crop-h", type=int, default=590)
    ap.add_argument("--domain", default="en.wikipedia.org")
    ap.add_argument("--time", default=None, help="Status-bar time, e.g. 10:40 PM")
    ap.add_argument("--events", default=None, help="touchlog JSON from the run")
    ap.add_argument("--cards", default=None, help="dir with cards.json + screenshots")
    ap.add_argument("--ripple", default="light", choices=["light", "dark"],
                    help="ripple colour: light for dark pages (Fix 20), "
                         "dark for light pages (Fix 19)")
    args = ap.parse_args()
    color = RIPPLE if args.ripple == "light" else (70, 70, 70)
    out = convert(Path(args.src), Path(args.out),
                  (args.crop_x, args.crop_y, args.crop_w, args.crop_h),
                  args.domain,
                  Path(args.events) if args.events else None,
                  Path(args.cards) if args.cards else None,
                  args.time, color)
    print(f"[mobile-overlay] wrote {out}")


if __name__ == "__main__":
    main()
