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

import numpy as np  # V4 graft: needed by the traced home tile clipping
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from PIL import Image, ImageDraw, ImageFilter, ImageFont

# V3: Gboard panels (recording-2) + traced menu glyphs live in their own
# modules next to this file; re-exported here for the task/convert code.
try:
    from core.gboard_panels import (draw_gboard_toolbar as _gp_toolbar,
                                    build_clipboard, build_gboard_menu)
    from core import menu_glyphs as _menu_glyphs
except ImportError:  # top-level import (sys.path = core/)
    from gboard_panels import (draw_gboard_toolbar as _gp_toolbar,
                               build_clipboard, build_gboard_menu)
    import menu_glyphs as _menu_glyphs

W, H = 720, 1280
# Fix 21 — his phone is 720x1640; our frame is 720x1280. Every overlay
# element is sized/positioned to match the REAL screenshot as a fraction
# of screen height: S = 1280/1640 = 0.78 scales all heights, y-coords
# and font sizes (x-coords stay — both screens are 720 wide). Fix 20
# drew everything at raw px, so the UI looked ~28% too big ("bada").
STATUS_H = 58          # real ~75px -> 58
ADDR_H = 90            # real ~115px -> 90
NAV_H = 78             # real ~100px -> 78
# ---- Wave-2 bottom system area (audit wave2/bottom-ui/README.md) ----
# MEASURED for THIS phone: 3-BUTTON nav, not gesture nav. The generic
# gesture baseline in audit 05 is OVERRIDDEN by his screenshots (see the
# module header and _draw_nav_bar, Fix 21/23). Do NOT draw a gesture
# pill on this device and do NOT replace the 3-button bar.
NAV_MODE = "buttons"   # this phone | "gesture" = future device, unmeasured
BOTTOM_INSET = NAV_H   # safe-area inset: page/menu/keyboard end at H-BOTTOM_INSET
# Contingent gesture spec, dp (audit 05 s.2) -- ONLY for a future gesture
# device, after re-measuring that device's screenshots: pill 108x4 dp,
# radius 2 dp, centred, #FFFFFF on dark / #3C4043-family on light, alpha
# 0.70-0.90, system area 16-24 dp, background transparent (never opaque
# #000000). No renderer: dp->output-px needs that device's density,
# which is not known for this phone, so any conversion would be a guess.
GESTURE_PILL_DP = (108, 4, 2)        # w, h, radius (dp) -- contingent, unused
GESTURE_AREA_DP = (16, 24)           # system-area height range (dp) -- unused
# Snackbar, canonical dp (audit 07 T7): "Tab closed - Undo", min-height
# 56 dp, bg #202124, text #E8EAED 14 sp, radius 4 dp, margin 8 dp, ~5 s.
# The output-px values below are PROPOSED at this overlay's geometry
# scale, NOT measured -- no screenshot in the set shows a snackbar.
# The anchor rule is exact: bottom edge = H - BOTTOM_INSET - margin, so
# a snackbar can never overlap the nav bar / a future gesture pill.
SNACKBAR_BG = (32, 33, 36, 255)      # #202124
SNACKBAR_MARGIN = 12                 # output px, proposed
SNACKBAR_H = 68                      # output px, proposed
SNACKBAR_RADIUS = 6                  # output px, proposed
PAGE_H = H - STATUS_H - ADDR_H - NAV_H   # 1054 — real page height on screen
PAGE_Y = STATUS_H + ADDR_H               # 148

# Page CSS px -> output px (crop 400x590 scaled to 720x1032).
SX = W / 400.0
SY = PAGE_H / 590.0

FONT_DIR = Path("/usr/share/fonts/truetype/noto")
_FONT_CANDIDATES = [
    Path.home() / "workspace/headed-browser-2-local/fonts",
    Path("/usr/share/fonts/truetype/roboto"),
    Path("/usr/share/fonts/truetype/Roboto"),
]

def _pick_font(name: str, fallback: str) -> Path:
    for d in _FONT_CANDIDATES:
        p = d / name
        if p.exists():
            return p
    return Path("/usr/share/fonts/truetype/noto") / fallback
FONT = _pick_font("Roboto-Regular.ttf", "NotoSans-Regular.ttf")
FONT_BOLD = _pick_font("Roboto-Bold.ttf", "NotoSans-Bold.ttf")
FONT_MEDIUM = _pick_font("Roboto-Medium.ttf", "NotoSans-Medium.ttf")

# WAVE2-KB (08-report §9.7): Gboard key labels are Roboto, not Noto Sans
# (they differ visibly in a/g/Q). Keyboard-drawer ONLY: the rest of the
# overlay keeps _font() unchanged in this wave. Roboto is resolved from
# the usual install locations; if it is absent (this dev box: fc-list
# shows Noto/DejaVu/Liberation only) we fall back to Noto Sans so the
# converter never crashes — install fonts-roboto on the recording host
# for the real glyphs.
_ROBOTO_CANDIDATES = [
    Path(__file__).resolve().parents[2] / "fonts" / "Roboto-Regular.ttf",
    Path("/usr/share/fonts/truetype/roboto/Roboto-Regular.ttf"),
    Path("/usr/share/fonts/truetype/roboto/unhinted/RobotoTTF/Roboto-Regular.ttf"),
    Path("/usr/share/fonts/truetype/Roboto-Regular.ttf"),
    Path.home() / ".fonts" / "Roboto-Regular.ttf",
]
_ROBOTO_BOLD_CANDIDATES = [
    Path(__file__).resolve().parents[2] / "fonts" / "Roboto-Bold.ttf",
    Path("/usr/share/fonts/truetype/roboto/Roboto-Bold.ttf"),
    Path("/usr/share/fonts/truetype/roboto/unhinted/RobotoTTF/Roboto-Bold.ttf"),
    Path("/usr/share/fonts/truetype/Roboto-Bold.ttf"),
    Path.home() / ".fonts" / "Roboto-Bold.ttf",
]


def _first_existing(paths):
    for p in paths:
        if p.exists():
            return p
    return None


ROBOTO_FONT = _first_existing(_ROBOTO_CANDIDATES)
ROBOTO_FONT_BOLD = _first_existing(_ROBOTO_BOLD_CANDIDATES)


def has_roboto() -> bool:
    """Diagnostic: True when real Roboto (not the Noto fallback) is used."""
    return ROBOTO_FONT is not None


def _kb_font(bold: bool, size: int) -> ImageFont.FreeTypeFont:
    """Font for Gboard-drawer text (key labels, suggestion strip, popup).

    Roboto when installed, Noto Sans fallback otherwise."""
    path = (ROBOTO_FONT_BOLD if bold else ROBOTO_FONT) or \
        (FONT_BOLD if bold else FONT)
    return ImageFont.truetype(str(path), size)

# ---- dark palette, Fix 21: EXACT hexes sampled from his screenshots ----
# (Fix 20 guessed #1f1f1f/#2e2e2e — too light/grey; real Chrome dark is
# near-black #131314 with #1e1f20 cards. That grey wash was the "texture"
# mismatch.)
BG = (19, 19, 20, 255)        # #131314 — screen / NTP background
PANEL = (46, 46, 46, 255)     # #2e2e2e — switcher centre pill
PILL = (53, 56, 59, 255)      # #35383b — NTP/search pill fill (Fix 21 sample)
ADDR_PILL = (51, 53, 55, 255)  # #333537 — ADDRESS pill fill, measured on a webpage
# screenshot (224112): interior (51,53,55). The webpage pill is 2-4 RGB darker
# than the NTP search pill — they are NOT the same element/colour.
AI_PILL = (41, 46, 54, 255)   # #292e36 — AI Mode / Incognito pills
CARD_BG = (30, 31, 32, 255)   # #1e1f20 — NTP shortcut/news cards
MENU_BG = (55, 57, 59, 255)   # #37393b — 3-dot menu panel (lighter!)
# WAVE2-MENUS v2 — MEASURED tokens from 06-menus.md (screenshots
# 224059 menu / 224104 menu-scrolled / 224050 no-menu control).
# These SUPERSEDE the generic specs in reports 10/12 where they differ.
MENU_LABEL = (227, 227, 227, 255)     # #e3e3e3 label + top-row icon (was TXT #e8eaed)
MENU_ICON = (196, 199, 197, 255)      # #c4c7c5 list-icon core (was TXT #e8eaed)
MENU_CIRCLE = (30, 31, 32, 255)       # #1e1f20 top-circle fill (was BG #131314)
MENU_CIRCLE_OFF = (76, 78, 80, 255)   # #4c4e50 disabled-forward circle fill
MENU_ARROW_OFF = (133, 135, 137, 255) # #858789 forward arrow (was TXT_FAINT #5f6368)
MENU_DIVIDER_C = (68, 71, 70, 255)    # #444746 divider (was DIVIDER #3c3c3e, invisible)
MENU_SHADOW = (0, 0, 0, 90)           # soft elevation only — there is NO scrim (measured)
SEARCH_TABS = (51, 53, 55, 255)  # #333537 — "Search your tabs" pill
SUGG_BG = (27, 27, 27, 255)   # #1b1b1b — suggestions list background
SUGG_SCREEN = (40, 42, 44, 255)  # #282a2c — Fix 23: the whole
# suggestions/keyboard screen is this grey (measured 224037), the rows
# sit on a rounded #1b1b1b panel on top of it.
KB_TOOLBAR = (41, 46, 51, 255)  # #292e33 — Fix 23: Gboard toolbar strip
KB_AREA = (41, 46, 51, 255)  # #292e33 — DIRECT (224033): EVERY background sample in the keyboard (toolbar, inter-key gaps, inter-row gaps, below row 4) is #292e33; #1e2125 appears nowhere in the keyboard
KEY = (72, 76, 79, 255)         # #484c4f — DIRECT: letter/space/globe key fill, sampled pure in 224033 patches (q/s/z/space/globe all 100% this colour)
KEY_DARK = (55, 60, 65, 255)    # #373c41 — DIRECT: dark function keys in 224033: shift, backspace, ?123, '/', '.' (sampled pure)
GO_BLUE = (94, 151, 246, 255)   # #5e97f6 — DIRECT (224033): go-key ellipse fill, 6,131 px pure; NOT BLUE #8ab4f8
KEY_SPACE = (72, 76, 79, 255) # DIRECT (224033): space bar patch is 100% #484c4f, EXACTLY the letter-key fill — settled, see DIRECT_keyboard.md
CARD = (29, 28, 33, 255)      # #1d1c21 — tab-switcher card fill
SWITCHER_SEG = (55, 57, 59, 255)    # #37393b — centre control segment
SWITCHER_OUTER = (30, 31, 32, 255)  # #1e1f20 — centre control outer pill
SEL_TXT = (6, 46, 111, 255)         # #062e6f — selected card title/close
SEL_BLUE = (168, 199, 250, 255)     # #a8c7fa — selected card + "+" button
CARD_FRAME = (51, 53, 55, 255)      # #35373b — real card frame/header
CIRCLE_BG = (40, 42, 44, 255) # #282a2c — shortcut icon circles
DOODLE_BG = (26, 26, 46, 255) # doodle card behind the Google wordmark
TXT = (232, 234, 237, 255)    # #e8eaed — primary white text
STATUS_TXT = (255, 255, 255, 255)  # #ffffff — MEASURED status-bar glyph colour
# (dominant pure-white in screenshots 224028/224112 status rows)
TOOLBAR_TXT = (227, 227, 227, 255)  # #e3e3e3 — MEASURED toolbar/omnibox glyph
# colour: 1,763 px of (227,227,227) in the top 200 rows of 224112 vs 0 px of
# #e8eaed. Fix 21/23 used #e8eaed for BOTH bars: status 23 RGB too dim,
# toolbar 5-10 RGB too bright.
TXT_DIM = (154, 160, 166, 255)  # #9aa0a6 — secondary grey text
TXT_FAINT = (95, 99, 104, 255)
BLUE = (138, 180, 248, 255)   # #8ab4f8 — links, switcher "+" button
BLUE_DARK = (66, 133, 244, 255)
TEAL = (18, 178, 164, 255)    # generic avatar teal (NOT Khizar's "K")
AVATAR_BG = (4, 148, 163, 255)   # #0494a3 — measured from f001
DIVIDER = (60, 60, 62, 255)   # hairlines on dark
RIPPLE = (235, 235, 235)      # light ripple — visible on dark pages
# Data speeds cycle through the values in his screenshots.
SPEEDS = ["31.3", "20.7", "53.7", "104", "230", "131", "107", "56.5", "24.6"]


def _font(bold: bool, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONT_BOLD if bold else FONT), size)

COND_FONT = Path("/usr/share/fonts/truetype/noto/NotoSans-Condensed.ttf")
_CLOCK_ADV = {"1": 8, ":": 7, " ": 5, "P": 12, "A": 12}
_SQUASH = 1280 / 1640.0  # real y -> output y

def _cond_font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(COND_FONT), size)

def _status_text_layer(time_str: str, speed: str,
                       battery_pct: int) -> Image.Image:
    """Real-scale (720x75) status text — clock, shield, speed, battery
    digits — rendered at real px then squashed to 720x58. All coords
    below are REAL px measured from 224112/224028:
      clock ink top y30, first glyph x113; shield 16px right of the
      clock ink edge, bbox 24 wide x 25 tall at ink y27-51;
      speed block x580, top line ink y25-35, bottom line ink y44-54
      (Roboto @15 fits both lines' merged bboxes to <=2px);
      battery digits ink x656/665, y35-47 (Roboto Bold @18)."""
    layer = Image.new("RGBA", (720, 75), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    # --- clock, per-char with measured advances ---
    f = _cond_font(27)
    x = 113
    ink_right = x
    for ch in time_str:
        if ch != " ":
            bb = ld.textbbox((0, 0), ch, font=f)
            # -2: empirical bearing correction (trial: every glyph
            # landed +1/+2 right of its measured start without it)
            ld.text((x - bb[0] - 2, 30 - bb[1]), ch, font=f,
                    fill=STATUS_TXT)
            ink_right = max(ink_right, x - 2 + (bb[2] - bb[0]))
        x += _CLOCK_ADV.get(ch, 15)
    # --- shield: 24x25 real px, 16px right of clock ink ---
    # DIRECT ROUND 3: textbbox-based ink_right overestimated the M
    # (bearings) and put the shield +4/+5 right of the real one.
    # Measure the drawn ink on the layer itself instead.
    _crop = layer.crop((90, 15, 320, 60))
    _bb = _crop.getbbox()
    if _bb is not None:
        ink_right = 90 + _bb[2] - 1
    sx = ink_right + 16
    # GLYPH-SWEEP: real shield is FULLER than the old polygon (ink 473
    # native vs 386 equiv): sides stay vertical to y42 before tapering
    # to the bottom point at y52.
    ld.polygon([(sx, 29), (sx + 12, 27), (sx + 23, 29), (sx + 23, 42),
                (sx + 12, 52), (sx, 42)], fill=STATUS_TXT)
    ld.line([(sx + 6, 37), (sx + 10, 41), (sx + 18, 33)],
            fill=BG[:3], width=3)
    # --- speed: Roboto @15, ink tops y25 / y44. Top line per-char:
    # DIRECT ROUND 3: the real speed font has a NARROW "1" (real
    # "31.3" starts 580,589,593,596 — adv(1) ~4.5, adv(digit) ~9,
    # adv(.) ~3), so Roboto's tabular string came out 28 wide vs the
    # real 24 for "31.3" (for "20.7" both are 28). Bottom line has no
    # narrow chars and stays a single string. ---
    fs = _font(False, 15)
    _sx = 580
    for ch in speed:
        if ch == "1":
            # RECORDING-2: Roboto's "1" @15 has a flag + base serif
            # and reads as a garbled "T" merged with its neighbours
            # at status-bar size (Khizar's NTP sample showed
            # "3T3"). The phone's "1" is a plain narrow stem: ink
            # ~3 wide, advance 4.5. Draw the stem + a small flag.
            ld.line([(_sx + 2, 26), (_sx + 2, 34)], fill=STATUS_TXT,
                    width=3)
            ld.line([(_sx + 2, 26), (_sx, 29)], fill=STATUS_TXT,
                    width=2)
            _sx += 4.5
            continue
        bb = ld.textbbox((0, 0), ch, font=fs)
        ld.text((_sx - bb[0], 25 - bb[1]), ch, font=fs, fill=STATUS_TXT)
        _sx += {"1": 4.5, ".": 3}.get(ch, 9)
    bb = ld.textbbox((0, 0), "K/s", font=fs)
    ld.text((580 - bb[0], 44 - bb[1]), "K/s", font=fs, fill=STATUS_TXT)
    # GLYPH-SWEEP: the battery interior is NOT hollow behind the
    # digits — a (90,90,91) fill block [656,34,682,47] native sits
    # behind them (probed in 224028, 224112 AND recording f001; exact
    # (90,90,91) count 246 in 224028). Drawn before the digits.
    ld.rectangle([656, 34, 682, 47], fill=WIFI_DIM)
    # --- battery digits: Roboto Bold @18, per-char pitch 9 ---
    fb = _font(True, 18)
    bx = 656
    for ch in str(battery_pct):
        bb = ld.textbbox((0, 0), ch, font=fb)
        ld.text((bx - bb[0], 35 - bb[1]), ch, font=fb, fill=STATUS_TXT)
        bx += 9
    return layer.resize((720, 58), Image.LANCZOS)


def _kb_shift_tile():
    """Shift — GLYPH-SWEEP FAIL: real (224033) is an OUTLINE arrow
    [38,1362,75,1397] native, ink 434, colour (195,197,198); pre-sweep
    drew a 25-wide arrow in (232,234,237) (ink -44.5%). Key-local
    native tile (key 95x81 native); outer arrow minus inner cutout."""
    outer = [(47.5, 22), (66, 42), (57, 42), (57, 57), (39, 57),
             (39, 42), (29, 42)]
    inner = [(47.5, 30), (61.5, 45.2), (52.3, 45.2), (52.3, 52.8),
             (44.7, 52.8), (44.7, 45.2), (33.5, 45.2)]
    return _mask_tile(95, 81, outer, [inner], KB_GLYPH)

def _kb_backspace_tile():
    """Backspace — GLYPH-SWEEP FAIL (verifies SMALL_DETAILS #29): real
    is the Gboard TAG glyph [635,1359,685,1400] native, outline ink
    686 (stroke ~3), X [656,1371,674,1388] ink 206, colour
    (195,197,198). Pre-sweep drew a wide rounded-rect outline + X
    (66 wide x 28 tall native-equiv). Key-local native tile."""
    outer = [(23, 40), (40, 19), (73, 19), (73, 60), (40, 60)]
    inner = [(31, 40), (43.5, 23.5), (68.5, 23.5), (68.5, 55.5),
             (43.5, 55.5)]
    tile = _mask_tile(97, 81, outer, [inner], KB_GLYPH)
    td = ImageDraw.Draw(tile)
    td.line([44, 31, 62, 49], fill=KB_GLYPH, width=5)
    td.line([44, 49, 62, 31], fill=KB_GLYPH, width=5)
    return tile

def _kb_globe_tile():
    """Globe — GLYPH-SWEEP FAIL: real (224033) is a WHITE grid globe
    [196,1462,235,1501] native, ink 936 (ring + 2 horizontal + 3
    vertical bands, stroke ~4). Pre-sweep drew a thin ellipse + cross
    in output space (25 wide, ink -54.6%). Key-local native tile."""
    tile = Image.new("RGBA", (60, 81), (0, 0, 0, 0))
    td = ImageDraw.Draw(tile)
    td.ellipse([15.5, 21.5, 53.5, 59.5], outline=(255, 255, 255, 255),
               width=4)
    td.line([17, 32.5, 52, 32.5], fill=(255, 255, 255, 255), width=4)
    td.line([17, 48.5, 52, 48.5], fill=(255, 255, 255, 255), width=4)
    td.line([25.5, 24, 25.5, 57], fill=(255, 255, 255, 255), width=4)
    td.line([34.5, 23, 34.5, 58], fill=(255, 255, 255, 255), width=4)
    td.line([43.5, 24, 43.5, 57], fill=(255, 255, 255, 255), width=4)
    return tile

def _paste_tab_digit(img: Image.Image, cx: int, cy: int, cnt: str,
                     color) -> None:
    """Tab-count digit — DIRECT: real digit ink [571,99.9,581,111.6]
    output (11 wide x 11.7 tall) is a Roboto @22 glyph squashed
    x0.7805 vertically (drawn @22 it is 11x16). Render the glyph,
    crop to ink, squash, paste centred on (cx, cy)."""
    f = _font(False, 22)
    layer = Image.new("RGBA", (44, 28), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    ld.text((22, 0), cnt, font=f, fill=color, anchor="ma")
    bbox = layer.getbbox()
    if bbox is None:
        return
    layer = layer.crop(bbox)
    layer = layer.resize(
        (layer.width, max(1, round(layer.height * _SQUASH))),
        Image.LANCZOS)
    img.alpha_composite(layer, (cx - layer.width // 2,
                                cy - layer.height // 2))


def _text_w(d: ImageDraw.ImageDraw, s: str, font) -> int:
    return int(d.textlength(s, font=font))


def _truncate(d: ImageDraw.ImageDraw, s: str, font, max_w: int) -> str:
    """Cut a string to fit max_w (no ellipsis — the real pill just cuts off)."""
    while s and _text_w(d, s, font) > max_w:
        s = s[:-1]
    return s


# ---- small icons (all drawn, white unless noted) ----
def _signal_bars(d: ImageDraw.ImageDraw, x: int, y: int, color=TXT) -> None:
    """Signal cluster measured from his screenshots: a dot, then 4
    rounded bars 7px wide, pitch 12, tops at real y 42/36/30/25 with a
    common baseline at real y 54 (heights 12/18/24/29). `y` is the
    BASELINE in output px (= 54 x 0.78 = 42). Fix 21/23 drew bars 3px
    wide, pitch 5, heights 5/9/12/15 ending at y=32 — roughly half the
    real size and 10 output px too high."""
    # DIRECT ROUND FAIL (previous rounds measured only the merged
    # cluster): connected components on the real PNG (thresh 90-170)
    # show a dot + THREE bars only — no 4th bar (x574-579 is empty at
    # every threshold; x580 is the speed "2"). Real (raw px): dot
    # [545,48,548,51], bars [553,42,555,51] [561,36,564,51]
    # [569,31,572,51] — widths 3-4, pitch 8, baseline y51 raw =
    # output y39.8. Old code drew dot + 4 bars 6-7 wide, pitch 10,
    # baseline output 42, bar 4 on top of the speed text.
    d.ellipse([545, 37, 548, 40], fill=color)  # GLYPH-SWEEP: real dot is 4 wide, bars 4 wide (was 5/5/5, ink +13.5%)
    for bx, top, bx1 in ((553, 33, 556), (561, 28, 564), (569, 24, 572)):
        d.rounded_rectangle([bx, top, bx1, 40], radius=2, fill=color)


def _cast(d: ImageDraw.ImageDraw, color=STATUS_TXT) -> None:
    """Cast icon — RECORDING-2 (f001, native): ink x443-466,
    y31-49 (24 wide x 19 tall), sitting immediately left of the
    Wi-Fi fan. It was MISSING entirely — the old cluster started
    at Wi-Fi. Shape: a screen outline (top / right / bottom edges
    only) with three Wi-Fi arcs radiating from its bottom-left
    corner point (443, 49 native). Drawn in output px
    (y x 0.7805): bbox (443,24)-(466,38), corner point (444,38)."""
    d.line([449, 25, 466, 25], fill=color, width=3)
    d.line([465, 25, 465, 37], fill=color, width=3)
    d.line([457, 37, 466, 37], fill=color, width=3)
    for r in (5, 10, 15):
        ry = round(r * _SQUASH)
        d.arc([444 - r, 38 - ry, 444 + r, 38 + ry], start=270, end=360,
              fill=color, width=3)
    d.ellipse([442, 36, 446, 40], fill=color)
def _wifi(d: ImageDraw.ImageDraw, cx: int, cy: int, color=TXT) -> None:
    # REVIEW-LOOP R1 FAIL: old arcs (r13/8/4, centre=dot) rendered bbox
    # 489-507 x 18-33 vs measured real x485-512, y27-54 real (output
    # y21-42). `cy` here is the DOT centre at the glyph bottom; arc radii
    # 19/13/7 give x-extent +-13 (225-315 deg) and top = cy-19.
    for r, wdt in ((19, 4), (13, 4), (7, 4)):
        d.arc([cx - r, cy - r, cx + r, cy + r], start=225, end=315,
              fill=color, width=wdt)
    d.ellipse([cx - 2, cy - 2, cx + 2, cy + 2], fill=color)


def _shield(d: ImageDraw.ImageDraw, x: int, y: int, color=TXT) -> None:
    """FILLED shield with a dark check — measured from his screenshots:
    bbox x 218-244, y 27-51 (real px) = 26 wide x 25 tall; in output px
    26 wide (x is unscaled) x 20 tall (25 x 0.78). Fix 21/23 drew a 13x17
    OUTLINE polygon — half the width and the wrong texture (real shield
    is solid white with the check knocked out dark)."""
    d.polygon([(x, y + 2), (x + 13, y), (x + 26, y + 2), (x + 26, y + 10),
               (x + 13, y + 20), (x, y + 10)], fill=color)
    d.line([(x + 7, y + 10), (x + 11, y + 14), (x + 19, y + 6)],
           fill=BG[:3], width=3)


def _battery(d: ImageDraw.ImageDraw, x: int, y: int, pct: int = 82,
             color=TXT) -> None:
    """Battery — DIRECT ROUND CORRECTION of the old docstring: the
    real battery is NOT filled #5a5a5b. Connected components + probes
    on 224112 (thresh 90-170): a HOLLOW outline [646,30,686,51] raw
    (interior probe (648,40) = background (19,19,20); the (90,90,91)
    sampled in earlier rounds was this code's own render, not the
    phone), digits "82" as separate ink [656,35,664,47] /
    [665,35,673,46] raw, and a small filled bar [642,36,644,45] raw
    to its left. Digits are drawn by _status_text_layer (real scale);
    this function draws only the outline + bar, in output px:
    outline [646,23,686,40], bar [642,28,644,35]."""
    d.rectangle([642, 28, 644, 35], fill=color)
    d.rounded_rectangle([646, 23, 686, 40], radius=3, outline=color,
                        width=2)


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
             color=TXT_DIM, width: int = 4) -> None:
    d.line([cx - half, cy - half, cx + half, cy + half], fill=color, width=width)
    d.line([cx - half, cy + half, cx + half, cy - half], fill=color, width=width)


def _menu_dots(d: ImageDraw.ImageDraw, x: int, y_top: int, color=TXT) -> None:
    """Real dots (224112): bbox x668-675 (8 wide), y120-151 (32 tall
    real) -> output height must be 32 x 0.78 = 25, not 32. Fix 21/23
    used diameter 8 with pitch 12 (total 32 output px = 41 real px —
    the anisotropic-scale bug: y was left unscaled)."""
    # REVIEW-LOOP R1 FAIL: rendered bbox 669-676 x 94-121 (28 tall) vs
    # measured x668-675, output y94-118 (25 tall). Dots 8 wide x 7 tall,
    # pitch 9: total height 7+2*9 = 25.
    for i in range(3):
        cy = y_top + i * 9
        d.ellipse([x, cy, x + 7, cy + 6], fill=color)



# ---- GLYPH-SWEEP (recording-2 exhaustive audit) ----
# Traced glyph helpers. Several status/nav/keyboard glyphs in the
# pre-sweep code were drawn at the wrong scale, wrong stroke weight or
# wrong shape family. Each helper below renders at REAL (native
# 720x1640) scale on a small tile and y-squashes on paste, exactly like
# _status_text_layer, so x stays 1:1 and y scales by _SQUASH.
KB_GLYPH = (195, 197, 198, 255)   # Gboard function-glyph grey (224033)
WIFI_DIM = (89, 89, 90, 255)      # unlit Wi-Fi arcs / battery fill grey
NAV_ALPHA = 155                   # nav glyphs: white @ ~61% (modal 161-173)

def _paste_native(img, tile, x_nat, y_nat):
    """Squash a native-scale RGBA tile in y and composite it."""
    h_out = max(1, round(tile.height * _SQUASH))
    img.alpha_composite(tile.resize((tile.width, h_out), Image.LANCZOS),
                        (round(x_nat), round(y_nat * _SQUASH)))

def _mask_tile(w, h, outer, inner, color):
    """RGBA tile: `outer` polygon filled with color, `inner` polygon
    (list of polygons) knocked out transparent."""
    m = Image.new("L", (w, h), 0)
    md = ImageDraw.Draw(m)
    if outer is not None:
        md.polygon(outer, fill=255)
    if inner:
        for poly in inner:
            md.polygon(poly, fill=0)
    tile = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    tile.paste(Image.new("RGBA", (w, h), color), (0, 0), m)
    return tile

def _wifi_tile():
    """Wi-Fi fan — GLYPH-SWEEP: in ALL 8 screenshots the fan is centred
    x490.5 (dot [489,46,492,50] native), arcs r20/14/8 spanning +-40 deg,
    stroke ~3 native. The two OUTER arcs are DIM (89,89,90) — only the
    inner arc + dot are white — and two tiny dots sit at x501-504
    (y43-45 grey, y47-49 white). Pre-sweep code drew all-white arcs at
    cx498 (ink +49%, centre +7.5). Native tile, squashed on composite."""
    layer = Image.new("RGBA", (720, 75), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    for r, col in ((20, WIFI_DIM), (14, WIFI_DIM), (8, STATUS_TXT)):
        ld.arc([490.5 - r, 48 - r, 490.5 + r, 48 + r], start=230,
               end=310, fill=col, width=3)
    ld.ellipse([489, 46, 493, 50], fill=STATUS_TXT)
    ld.ellipse([501, 43, 504, 45], fill=(197, 197, 197, 255))
    ld.ellipse([501, 47, 504, 49], fill=STATUS_TXT)
    return layer.resize((720, 58), Image.LANCZOS)

def _nav_tile(keyboard=False):
    """Nav glyphs — GLYPH-SWEEP settles SMALL_DETAILS #38: the lossless
    224028 AGREES with rec-2, not with the old spec. Real (native):
    back bracket+dot [165,1578,194,1605] ink 271, home ring
    [343,1575,376,1608] ink 348, recents [526,1578,553,1606] ink 237,
    all in white at ~61% alpha (modal (161,161,161) on bg 19,
    (169,171,173) on bg 27). Pre-sweep glyphs were 48x54 native-equiv
    in full-strength (232,234,237). Keyboard state (224033): right
    glyph is a flat-top inverted-U, right leg longer than the left,
    dot below the left leg [526,1597,530,1601]. Tile origin y1540."""
    t = Image.new("RGBA", (720, 100), (0, 0, 0, 0))
    td = ImageDraw.Draw(t)
    col = (255, 255, 255, NAV_ALPHA)
    # back: bracket + dot. GLYPH-SWEEP R3: stroke 3 — the width-4
    # versions inked +22..+31% over the real 271/237 native counts
    # after the y-squash (offline sweep: w3 -> back -5%, recents +8%,
    # both inside tolerance; home ring stays width 4 at 33x33, +3.1%).
    td.line([(189, 40), (168, 40), (168, 63), (189, 63)], fill=col,
            width=3, joint="curve")
    td.ellipse([189, 39, 194, 44], fill=col)
    # home: ring 33x33 native, stroke 4 (34x34 inked +10.5%)
    td.ellipse([344, 36, 376, 68], outline=col, width=4)
    if keyboard:
        # hide-keyboard: inverted-U (arc + legs), right leg longer
        td.arc([527, 34, 553, 60], start=180, end=360, fill=col, width=4)
        td.line([529, 47, 529, 51], fill=col, width=4)
        td.line([551, 47, 551, 60], fill=col, width=4)
        td.ellipse([527, 58, 530, 61], fill=col)  # 4x4: 5x5 inked +42% after squash
    else:
        td.line([(531, 40), (552, 40), (552, 63), (531, 63)], fill=col,
                width=3, joint="curve")
        td.ellipse([526, 39, 531, 44], fill=col)
    return t

# --- HOME GLYPH — RECORDING-2/home trace fix -----------------------
# Khizar caught it: the old glyph (wide flat house, eaves, width=3 at
# output scale) was the wrong shape — 301 exact px, bbox x31-63 x
# y91-118 out. Traced from BOTH real sources, which agree exactly
# (lossless 224028 + recording f001/f021): native ink x32-63 (32
# wide), y118-153 (36 tall), 516-517 px, solid (227,227,227).
# The real glyph is a TALL steep-roof outline, stroke width 4,
# integer centrelines, NO eaves (slopes run into the wall tops):
# walls ink 32-35 / 60-63, bottom ink y150-153, door posts ink
# 42-45 / 50-53, door top ink y138-141, door gap x46-49, apex
# (48,120) -> ink top y118. Drawn at native scale on a tile and
# y-squashed x0.7805 (the _squash_tile pattern), NOT at output scale.
# PIL line() width offsets flip with segment direction (downward
# vertical inks [c-1, c+2], upward inks [c-2, c+1]), so the two
# upward verticals in the path (door left post, right wall) carry a
# +1 x shift. PIL polylines also lose the corner columns on the
# bottom rows, so the solid axis-aligned zones are stamped as rects.
_HOME_PATH = [
    (47.5, 121.0),   # apex (centreline; visible tip y118)
    (33.0, 131.0),   # left eave (meets left wall centreline)
    (33.0, 151.0),   # bottom-left corner
    (44.0, 151.0),   # bottom -> door left post (upward: +1)
    (44.0, 139.0),   # up post to door top
    (51.0, 139.0),   # door top bar
    (51.0, 151.0),   # down door right post
    (62.0, 151.0),   # bottom -> bottom-right corner
    (62.0, 131.0),   # up right wall to eave (upward: +1)
]
_HOME_RECTS = [  # absolute native coords, inclusive
    (32, 133, 35, 149),   # left wall (below the roof merge)
    (60, 133, 63, 149),   # right wall
    (32, 150, 45, 153),   # bottom bar, left of the door gap
    (50, 150, 63, 153),   # bottom bar, right of the door gap
    (42, 138, 53, 141),   # door top bar
    (42, 142, 45, 149),   # door left post
    (50, 142, 53, 149),   # door right post
]
_HOME_TILE_X0, _HOME_TILE_Y0 = 16, 102   # tile covers 64x64 native
_HOME_ANCHOR = (47.5 - 16, 135.5 - 102)  # ink centre in tile coords


def _home_tile(color) -> Image.Image:
    """Native-scale RGBA tile of the traced home glyph."""
    tile = Image.new("RGBA", (64, 64),
                     (color[0], color[1], color[2], 0))
    td = ImageDraw.Draw(tile)
    pts = [(x - _HOME_TILE_X0, y - _HOME_TILE_Y0) for x, y in _HOME_PATH]
    td.line(pts + [pts[0]], fill=color, width=4, joint="curve")
    for x0, y0, x1, y1 in _HOME_RECTS:
        td.rectangle([x0 - _HOME_TILE_X0, y0 - _HOME_TILE_Y0,
                      x1 - _HOME_TILE_X0, y1 - _HOME_TILE_Y0], fill=color)
    # PIL diagonals are un-antialiased staircases; a 0.45px alpha blur
    # + levels restores a Skia-like AA fringe while keeping the hard
    # 227 core (verified: squashed exact-227 count within ~2%).
    a = tile.getchannel("A").filter(ImageFilter.GaussianBlur(0.45))
    a = a.point(lambda v: 255 if v >= 230 else (v * 255 // 230))
    # clip to the measured native ink bbox (x32-63, y118-153): the
    # real glyph has no AA fringe outside it (its apex row is itself
    # the first, partial, row).
    arr = np.array(a)
    arr[: 118 - _HOME_TILE_Y0, :] = 0
    arr[154 - _HOME_TILE_Y0:, :] = 0
    arr[:, : 32 - _HOME_TILE_X0] = 0
    arr[:, 64 - _HOME_TILE_X0:] = 0
    tile.putalpha(Image.fromarray(arr))
    return tile


def _home_icon(img: Image.Image, cx: int, cy: int, color=TOOLBAR_TXT) -> None:
    """Traced home glyph, composited at output centre (cx, cy) — the
    point the native ink centre (47.5, 135.5) maps to under the
    y-squash: (47, 105) for the standard call sites. Takes the image
    (not a Draw) like the other tile-pasted glyphs in this file."""
    tile = _squash_tile(_home_tile(color))
    img.alpha_composite(tile, (round(cx - _HOME_ANCHOR[0]),
                               round(cy - _HOME_ANCHOR[1] * _SQUASH_TILE)))


def _avatar_generic(d: ImageDraw.ImageDraw, cx: int, cy: int, r: int = 22) -> None:
    """Generic person avatar (teal circle, white silhouette) — NEVER the
    user's own "K" avatar; his identity stays out of the video."""
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=TEAL)
    d.ellipse([cx - 8, cy - 13, cx + 8, cy + 3], fill=TXT)
    d.pieslice([cx - 15, cy - 2, cx + 15, cy + 28], start=180, end=360,
               fill=TXT)


def _avatar_letter(d: ImageDraw.ImageDraw, cx: int, cy: int, r: int,
                   letter: str, bg=AVATAR_BG) -> None:
    """Letter avatar — RECORDING-2: disc in the measured AVATAR_BG
    teal with a single white letter centred. Drawn at real scale
    (the caller squashes): for r=24 the real "K" ink is 14 wide x
    19 tall; Roboto @26 gives ~that — verified in the review
    harness, adjust AVATAR_FONT_SIZE if the font stack changes."""
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=bg)
    f = _roboto(26)
    bb = d.textbbox((0, 0), letter, font=f)
    d.text((cx - (bb[0] + bb[2]) / 2, cy - (bb[1] + bb[3]) / 2),
           letter, font=f, fill=(255, 255, 255, 255))
def _mic(d: ImageDraw.ImageDraw, cx: int, cy: int, color=TXT,
         sy: float = 1.0) -> None:
    """Microphone — RECORDING-2 (f001, native 720x1640, pill-local):
    total ink x508-535 (28 wide), y484-521 (38 tall), centre
    (521.5, 502.5). Capsule FILLED 12 wide x 24 tall
    (516-527 x 484-507, 256 ink px = solid). Cradle is a U: stroke
    ~5, arms from y502, curve bottom ~y515. Stem 4 wide, y514-521.
    NO base/foot line. The old glyph had a 19-tall capsule, a 23-wide
    cradle at stroke 3, and an invented base line — the small round
    blob Khizar flagged. `sy` y-scales the glyph for callers drawing
    in output (squashed) space; native-space callers use sy=1."""
    def Y(dy: float) -> float:
        return cy + dy * sy
    # capsule: rel y -18.5..+4.5, x -6..+5
    d.rounded_rectangle([cx - 6, Y(-18.5), cx + 5, Y(4.5)], radius=6,
                        fill=color)
    # cradle U: ellipse bottom half, bbox rel x -14..+13, y -13..+13
    # (width 4: at width 5 the squashed ink measured 160 vs the
    # real frame's 112-130 in the same window)
    d.arc([cx - 14, Y(-13), cx + 13, Y(13)], start=0, end=180,
          fill=color, width=4)
    # stem: rel y +11..+18.5, 4 wide; no base line
    d.line([cx, Y(11), cx, Y(18.5)], fill=color, width=4)


def _lens(d: ImageDraw.ImageDraw, cx: int, cy: int, color=TXT,
          sy: float = 1.0) -> None:
    """Google Lens — RECORDING-2 (f001, native): total ink
    x600-635 (36 wide), y486-521 (36 tall), centre (617.5, 503.5).
    It is a CAMERA glyph, not a rounded square + ring: three corner
    brackets (TL/TR/BL, stroke ~6), a filled trapezoid bump on the
    top edge centre (x612-623, y486-493), a FILLED centre disc
    12x12 at (612-623, 500-511), and a filled dot 8x8 at
    (626-633, 512-519) bottom-right — there is NO bottom-right
    bracket and NO centre ring."""
    def Y(dy: float) -> float:
        return cy + dy * sy
    # Corner brackets (round 3): each is a small r6 corner curve
    # plus straight arms ~13-15 long, from the native trace:
    # TL vertex (601,490) arms to (614,490)/(601,504); TR vertex
    # (634,490); BL vertex (601,518) arms to (601,505)/(616,518).
    # Full-box arcs (r17) joined into a ring; r9 corner arcs alone
    # floated as dashes. Stroke 6.
    w = 6
    # TL
    d.line([cx - 16, Y(1), cx - 16, Y(-10)], fill=color, width=w)
    d.arc([cx - 16, Y(-16), cx - 4, Y(-4)], start=180, end=270,
          fill=color, width=w)
    d.line([cx - 10, Y(-16), cx - 3, Y(-16)], fill=color, width=w)
    # TR
    d.line([cx + 16, Y(1), cx + 16, Y(-10)], fill=color, width=w)
    d.arc([cx + 4, Y(-16), cx + 16, Y(-4)], start=270, end=360,
          fill=color, width=w)
    d.line([cx + 3, Y(-16), cx + 10, Y(-16)], fill=color, width=w)
    # BL
    d.line([cx - 16, Y(2), cx - 16, Y(11)], fill=color, width=w)
    d.arc([cx - 16, Y(4), cx - 4, Y(16)], start=90, end=180,
          fill=color, width=w)
    d.line([cx - 10, Y(16), cx - 1, Y(16)], fill=color, width=w)
    # top bump (viewfinder trapezoid)
    d.polygon([(cx - 6, Y(-11)), (cx - 4, Y(-17)), (cx + 4, Y(-17)),
               (cx + 6, Y(-11))], fill=color)
    # filled centre disc, rel centre (0, +2), r 6
    d.ellipse([cx - 6, Y(-4), cx + 6, Y(8)], fill=color)
    # filled dot bottom-right, rel centre (+12, +12), r 4
    d.ellipse([cx + 8, Y(8), cx + 16, Y(16)], fill=color)


def _diag_arrow(d: ImageDraw.ImageDraw, cx: int, cy: int, color=TXT_DIM) -> None:
    """North-east arrow (suggestions list), ~22px."""
    d.line([cx - 9, cy + 9, cx + 9, cy - 9], fill=color, width=4)
    d.line([cx - 3, cy - 9, cx + 9, cy - 9], fill=color, width=4)
    d.line([cx + 9, cy - 9, cx + 9, cy + 3], fill=color, width=4)


def _clock_icon(d: ImageDraw.ImageDraw, cx: int, cy: int, color=TXT_DIM) -> None:
    d.ellipse([cx - 13, cy - 13, cx + 13, cy + 13], outline=color, width=3)
    d.line([cx, cy, cx, cy - 8], fill=color, width=3)
    d.line([cx, cy, cx + 7, cy + 3], fill=color, width=3)


# ---- REC2-SEARCH (recording-2 review B): real-scale glyph helpers ----
# Measured from the user's real recording frames f003 (mp4) and the
# lossless screenshot 224037 — identical bboxes in both:
#   clock icon  ink (54,230)-(89,265) native = 36x36, core #c4c7c5
#   diag arrow  ink (642,234)-(671,263) native = 30x30, core #e3e3e3
#   mic         ink (546,116)-(573,153) native = 28x38, core #e3e3e3:
#               capsule 12 wide, arc outer 28 (tips +18, bottom +30),
#               stem 4 wide, NO base foot (old _mic: arc 22 wide + foot)
#   lens        ink (638,118)-(673,153) native = 36x36, core #e3e3e3:
#               corner brackets (NOT a full rounded square), centre
#               circle, dot at lower right
# All drawn at native scale on a tile, then y-squashed x0.7805, the
# same anisotropic treatment as the status layer / address pill.
_SQUASH_TILE = 0.7805


def _squash_tile(tile: Image.Image) -> Image.Image:
    return tile.resize((tile.width, round(tile.height * _SQUASH_TILE)),
                       Image.LANCZOS)


_CLOCK_MASK = [
    "..............########..............",
    "...........##############...........",
    "####.....##################.........",
    "####...######################.......",
    "####..#########......#########......",
    "####.#######............#######.....",
    "##########................######....",
    "#########..................######...",
    "########........####........#####...",
    "#######.........####.........#####..",
    "############....####..........####..",
    "############....####..........#####.",
    "############....####...........####.",
    "############....####...........####.",
    "................####...........#####",
    "................####............####",
    "................####............####",
    "................####............####",
    "................#####...........####",
    ".................#####..........####",
    "####..............#####.........####",
    "#####..............#####.......#####",
    "#####...............#####......####.",
    ".####................#####.....####.",
    ".#####................###.....#####.",
    "..####.................#......####..",
    "..#####......................#####..",
    "...#####....................#####...",
    "...######..................######...",
    "....######................######....",
    ".....#######............#######.....",
    "......#########......#########......",
    ".......######################.......",
    ".........##################.........",
    "...........##############...........",
    "..............########..............",
]

_ARROW_MASK = [
    "####################..........",
    "####################..........",
    "####################..........",
    "####################..........",
    "########......................",
    "#########.....................",
    "##########....................",
    "###########...................",
    "####.#######..................",
    "####..#######.................",
    "####...#######................",
    "####....#######...............",
    "####.....#######..............",
    "####......#######.............",
    "####.......#######............",
    "####........#######...........",
    "####.........#######..........",
    "####..........#######.........",
    "####...........#######........",
    "####............#######.......",
    ".................#######......",
    "..................#######.....",
    "...................#######....",
    "....................#######...",
    ".....................#######..",
    "......................#######.",
    ".......................#######",
    "........................######",
    ".........................####.",
    "..........................##..",
]

_MIC_MASK = [
    "...........######...........",
    "..........########..........",
    ".........##########.........",
    "........############........",
    "........############........",
    "........############........",
    "........############........",
    "........############........",
    "........############........",
    "........############........",
    "........############........",
    "........############........",
    "........############........",
    "........############........",
    "........############........",
    "........############........",
    "........############........",
    "........############........",
    "####....############....####",
    "####....############....####",
    "####....############....####",
    "####.....##########.....####",
    ".####.....########.....####.",
    ".####......######......####.",
    "..####................####..",
    "..#####..............#####..",
    "...#####............#####...",
    "....#######......#######....",
    ".....##################.....",
    ".......##############.......",
    "........############........",
    "............####............",
    "............####............",
    "............####............",
    "............####............",
    "............####............",
    "............####............",
    "............####............",
]

_LENS_MASK = [
    "..............########..............",
    ".............##########.............",
    ".............##########.............",
    "............############............",
    ".....##########################.....",
    "...##############################...",
    "..################################..",
    ".##################################.",
    ".#####........................#####.",
    "#####..........................#####",
    "####............................####",
    "####............................####",
    "####............................####",
    "####............................####",
    "####...........######...........####",
    "####..........########..........####",
    "####.........##########.........####",
    "####........############........####",
    "............############........####",
    "............############........####",
    "............############............",
    "............############............",
    "............############............",
    ".............##########.............",
    "####..........########..............",
    "####...........######...............",
    "####........................####....",
    "####.......................######...",
    "####......................########..",
    "####......................########..",
    "#####.....................########..",
    ".#####....................########..",
    ".#################.........######...",
    "..################..........####....",
    "...###############..................",
    ".....#############..................",
]
def _stamp_rs(img: Image.Image, mask, cx: float, cy: float, color) -> None:
    """Stamp a native-scale ink mask (traced from 224037) at output
    centre (cx, cy): tile is y-squashed x0.7805 like the real frame."""
    h = len(mask); w = len(mask[0])
    tile = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    px = tile.load()
    for yy, row in enumerate(mask):
        for xx, ch in enumerate(row):
            if ch == "#":
                px[xx, yy] = color
    tile = _squash_tile(tile)
    img.alpha_composite(tile, (round(cx - w / 2), round(cy - h * _SQUASH_TILE / 2)))

def _clock_rs(img: Image.Image, cx: float, cy: float, color) -> None:
    _stamp_rs(img, _CLOCK_MASK, cx, cy, color)


def _arrow_rs(img: Image.Image, cx: float, cy: float, color) -> None:
    _stamp_rs(img, _ARROW_MASK, cx, cy, color)


def _mic_rs(img: Image.Image, cx: float, cy: float, color) -> None:
    _stamp_rs(img, _MIC_MASK, cx, cy, color)


def _lens_rs(img: Image.Image, cx: float, cy: float, color) -> None:
    _stamp_rs(img, _LENS_MASK, cx, cy, color)


def _sugg_font(size: int) -> ImageFont.FreeTypeFont:
    # REC2-SEARCH round 3: Roboto Medium 26 was tested first — width
    # matched but ink count ran +14..23% heavy vs the real rows
    # ('github' 611 vs ~498 equiv). Roboto Regular 26 + the ink
    # y-squash lands width +2, height exact, count -3.5%.
    return ImageFont.truetype(str(FONT), size)


# Suggestions text: Roboto Medium 26 drawn in output space measures
# ink 309x25 for the placeholder (target 315x21.9 out = 315x28 native);
# squashing the drawn ink x0.876 lands the height without narrowing x.
_SUGG_TEXT_SQUASH = 0.876


def _paste_text_ink(img: Image.Image, text: str, font, fill,
                    x: int, ink_top: int) -> int:
    """Draw `text`, crop to its ink, y-squash the ink, paste with the
    ink's top-left at (x, ink_top). Returns the ink width."""
    layer = Image.new("RGBA", (920, 64), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    ld.text((4, 10), text, font=font, fill=fill)
    bbox = layer.getbbox()
    if bbox is None:
        return 0
    ink = layer.crop(bbox)
    ink = ink.resize((ink.width, max(1, round(ink.height * _SUGG_TEXT_SQUASH))),
                     Image.LANCZOS)
    img.alpha_composite(ink, (x, ink_top))
    return ink.width


def page_to_out(x: float, y: float) -> tuple[float, float]:
    """Page CSS px -> output px (720x1280 frame)."""
    return x * SX, PAGE_Y + y * SY


CLOCK_SPACE_PM = False  # SMALL_DETAILS #2 CONFLICT: recording-2 (user's own
# phone, latest source) shows '6:01PM' — no space, no leading zero; the
# 2026-12-01 screenshots show a space ('10:40 PM'). Default False =
# recording wins; set True to reproduce the screenshot format.


def clock12(wall_start: datetime | None, ft: float,
            space_pm: bool = CLOCK_SPACE_PM) -> str:
    """Live 12-hour clock like his phone: '6:01PM' (CLOCK_SPACE_PM=False,
    recording-2) or '6:01 PM' (True, 2026-12-01 screenshots)."""
    if wall_start is None:
        return ""
    t = wall_start + timedelta(seconds=ft)
    s = t.strftime("%I:%M %p") if space_pm else t.strftime("%I:%M%p")
    return s[1:] if s.startswith("0") else s


def speed_at(ft: float) -> str:
    """Data speed, cycling through his screenshots' values per second."""
    return SPEEDS[int(ft) % len(SPEEDS)]


def _draw_status_bar(d: ImageDraw.ImageDraw, time_str: str,
                     speed: str = "31.3", battery_pct: int = 82,
                     bg=BG, img: Image.Image | None = None,
                     cast: bool = False) -> None:
    """Dark system status bar (top STATUS_H px). DIRECT-COMPARISON
    ROUND: every target below was re-measured from the local real PNGs
    (224112/224028) with connected components — see DIRECT_top-ui.md.
    In output px (x unscaled, real y x 0.7805):
      clock ink [113,23.4,198,37.5] (wiki) / [113,23.4,205,37.5] (NTP)
      shield [214,21.1,237,39.8] / [221,21.1,244,39.8]
      wifi [485,21,512,42]   Vo/LTE [513,21.1,536,40.6]
      signal dot+3 bars, baseline y39.8, ends x573
      speed [580,19.5,607,27.3] / [580,34.3,600,42.1]
      flask [621,24.2,638,37.5], bar [642,28.1,644,35.1]
      battery HOLLOW outline [646,23.4,686,39.8], digits inside
    Clock/shield/speed/battery-digits are composited from the
    real-scale _status_text_layer (img must be passed); wifi, Vo/LTE,
    signal, flask and the battery outline are drawn directly."""
    d.rectangle([0, 0, W, STATUS_H], fill=bg)
    if img is not None and time_str:
        img.alpha_composite(
            _status_text_layer(time_str, speed, battery_pct), (0, 0))
    elif time_str:
        d.text((111, 14), time_str, font=_font(False, 26),
               fill=STATUS_TXT)
    # RECORDING-2: cast is STATE-dependent — present in the
    # 2026-12-02 recording (f001) but absent from all eight
    # 2026-12-01 screenshots (cast-zone ink = 0). Default off;
    # build_ntp exposes it as a parameter.
    if cast:
        _cast(d)
    # GLYPH-SWEEP: measured fan (see _wifi_tile) replaces _wifi's
    # all-white cx498 arcs; _wifi kept as the img=None fallback.
    if img is not None:
        img.alpha_composite(_wifi_tile(), (0, 0))
    else:
        _wifi(d, 498, 40, color=STATUS_TXT)
    # GLYPH-SWEEP R2: plain render inked -11.4%; stroke_width=1
    # overshot to +69.7%. LTE at 16 (Vo stays 13) lands the weight.
    d.text((513, 17), "Vo", font=_font(True, 13), fill=STATUS_TXT)
    d.text((513, 27), "LTE", font=_font(True, 16), fill=STATUS_TXT)
    _signal_bars(d, 546, 42, color=STATUS_TXT)
    # flask glyph — DIRECT: old polygon spanned output [618,23,640,40]
    # vs measured [621,24.2,638,37.5]; points below are the old shape
    # remapped into the measured box. The bolt matches the real
    # component [628,30.4,631,35.1]. (The old 643-649 outline bar is
    # gone — the real bar is the filled [642,28,644,35] drawn by
    # _battery.)
    d.polygon([(626, 24), (633, 24), (633, 28), (638, 36), (638, 37),
               (621, 37), (621, 36), (626, 28)], outline=STATUS_TXT,
              width=2)
    # GLYPH-SWEEP: the flask's inner mark is a small GREY (137,137,138)
    # blob [627,39,632,45] native, not a white bolt.
    d.polygon([(627, 31), (633, 31), (632, 35), (628, 35)],
              fill=(137, 137, 138, 255))
    _battery(d, 650, 23, battery_pct, color=STATUS_TXT)


def _draw_nav_bar(d: ImageDraw.ImageDraw, bg=BG,
                  keyboard: bool = False,
                  img: Image.Image | None = None) -> None:
    """Dark Android 3-button nav bar — his phone. GLYPH-SWEEP: glyphs
    are the traced native-scale versions from _nav_tile (settles
    SMALL_DETAILS #38 against lossless 224028 — see _nav_tile). The
    pre-sweep arcs (48x54 native-equiv, full-strength TXT) remain only
    as the img=None fallback."""
    d.rectangle([0, H - NAV_H, W, H], fill=bg)
    if img is not None:
        tile = _nav_tile(keyboard)
        img.alpha_composite(tile.resize((W, NAV_H), Image.LANCZOS),
                            (0, H - NAV_H))
        return
    cy = H - NAV_H + NAV_H // 2  # 1241 -- centre of the nav area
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


def _draw_snackbar(d: ImageDraw.ImageDraw, text: str,
                   action: str | None = None) -> None:
    """PROPOSED snackbar (audit 07 T7) -- NOT called by any window or by
    the Fix 23 pipeline: no snackbar state/event exists in the touch log
    yet, so wiring it is a separate step. Geometry/sizes are proposed
    (see SNACKBAR_* above); the anchor is exact: the box is
    [12, 1122, 708, 1190] in the 720x1280 frame, i.e. its bottom edge
    sits SNACKBAR_MARGIN above the bottom system area (top y=1202)."""
    y1 = H - BOTTOM_INSET - SNACKBAR_MARGIN   # 1190
    y0 = y1 - SNACKBAR_H                      # 1122
    d.rounded_rectangle([SNACKBAR_MARGIN, y0, W - SNACKBAR_MARGIN, y1],
                        radius=SNACKBAR_RADIUS, fill=SNACKBAR_BG)
    f = _font(False, 22)
    d.text((SNACKBAR_MARGIN + 24, y0 + 22), text, font=f, fill=TXT)
    if action:
        aw = _text_w(d, action, f)
        d.text((W - SNACKBAR_MARGIN - 24 - aw, y0 + 22), action,
               font=f, fill=BLUE)


def build_overlay(domain: str, time_str: str | None = None,
                  battery_pct: int = 82, tab_count: int = 1,
                  speed: str = "31.3", https: bool = True,
                  progress: float | None = None) -> Image.Image:
    """720x1280 RGBA overlay: opaque dark phone UI top + bottom,
    transparent middle. Toolbar: home icon, address pill (domain text
    only — his screenshots show NO lock/site icon inside the pill, the
    text starts 17px from the pill's left edge), "+" button, tab-count
    square, 3-dot menu. `https` is retained for API compatibility but
    draws nothing (measured: no leading icon). `progress` (0..1) draws
    the loading bar under the toolbar; None (default) = loaded state,
    so the Fix 23 pipeline is unchanged when it is not passed."""
    if time_str is None:
        time_str = clock12(datetime.now(ZoneInfo("Asia/Karachi")), 0)
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # V3 (SMALL #1/#7): cast=True — the recording shows cast in EVERY
    # frame; the 2026-12-01 screenshots disagree (no cast). Recording wins.
    _draw_status_bar(d, time_str, speed, battery_pct, img=img, cast=True)

    # ---- toolbar (dark) — Fix 21 geometry, measured from his screenshots
    # (scaled x0.78 vertically): pill y 74-148, home (47,105),
    # tab square 36px at (575,103), "+" at (475,103),
    # menu dots at x=668. Fix 20 had the tab-count too big and
    # the "+" and dots too far left. ----
    d.rectangle([0, STATUS_H, W, STATUS_H + ADDR_H], fill=BG)
    _home_icon(img, 47, STATUS_H + 47, color=TOOLBAR_TXT)
    # address pill: x 95-400, domain text (his screenshots show NO lock
    # icon in the pill — the URL text just starts at the left edge)
    # Measured (224112): pill x96-419 (324 wide), y96-175 real
    # (80 tall) -> output y75-137, radius 31 (80 x 0.78 / 2), fill
    # ADDR_PILL #333537. Fix 21/23 drew x95-400, y74-148 (305 wide x
    # 95 real px tall, radius 37, #35383b): 19px too narrow, 15 real px
    # too tall, bottom flush with the toolbar edge.
    # DIRECT ROUND: pill right edge is x423 (not 420), and the corner
    # is a real-scale CIRCLE r40 — drawing radius=31 in output space
    # made an ellipse (rx31 x ry40-real) whose corner curve sat 2-6px
    # left of the real curve. Draw at real height (80px, r40) and
    # squash to 62 output px, like the status text.
    _pill = Image.new("RGBA", (720, 80), (0, 0, 0, 0))
    _pd = ImageDraw.Draw(_pill)
    _pd.rounded_rectangle([96, 0, 423, 79], radius=40, fill=ADDR_PILL)
    img.alpha_composite(_pill.resize((720, 62), Image.LANCZOS),
                        (0, STATUS_H + 17))
    # Text measured: starts x113, top real y126 -> output y98,
    # Roboto ~16sp (32-34 real px) -> 25 output px. Fix: 23px at x118.
    f = _font(False, 25)
    # REVIEW-LOOP R1 FAIL: glyphs rendered y106-130, x114-268 vs measured
    # output y98-119, x113-262 (ascender offset + Noto width). Roboto +
    # draw y so glyph top = 98.
    d.text((112, STATUS_H + 34),
           _truncate(d, domain, f, 420 - 113 - 12), font=f, fill=TOOLBAR_TXT)
    # "+" new tab button — measured bbox 32x32 real (x460-491,
    # y120-151), centre (475,135 real) -> output centre (475,105),
    # half-width 16 (x unscaled), half-height 12 (32 x 0.78 / 2).
    # Fix 21/23 used half=11 both ways: 22px wide vs the real 32px.
    # GLYPH-SWEEP: real "+" stroke is ~4.3 native (ink 240); width 5/5
    # output inked +41.5%. Horizontal arm 3 (y-squashed), vertical 4.
    d.line([475 - 16, STATUS_H + 47, 475 + 16, STATUS_H + 47],
           fill=TOOLBAR_TXT, width=3)
    d.line([475, STATUS_H + 47 - 12, 475, STATUS_H + 47 + 12],
           fill=TOOLBAR_TXT, width=4)
    # tab-count rounded square (36x36, centred on the real "4" square)
    # REVIEW-LOOP R1 FAIL (missed by reports 04/wave2): the square was
    # drawn 36x37 OUTPUT px, but measured real is 36 wide x 35 tall REAL
    # -> 36 x 27 output (y118-153 real = output 92-119), centre (575,105).
    # Same anisotropic bug the "+" fix already corrected. Digit centred.
    d.rounded_rectangle([557, STATUS_H + 34, 593, STATUS_H + 62], radius=8,
                        outline=TOOLBAR_TXT, width=4)  # GLYPH-SWEEP: real box stroke ~3.4+ native; width 3 inked -15.4% (box+digit)
    cnt = str(tab_count)
    _paste_tab_digit(img, 576, 106, cnt, TOOLBAR_TXT)
    # three-dot menu (real dots at x=668-676, y~94-118)
    _menu_dots(d, 668, STATUS_H + 36, color=TOOLBAR_TXT)
    # Toolbar bottom hairline — measured (224112): a 1-2 real px line
    # #444746 at real y192-193, directly under the app bar. The code
    # had NO line here. (Real total top height 192 real px = 150
    # output px vs PAGE_Y=148 — PAGE_Y is left at 148 because the
    # Fix 23 crop pipeline is calibrated to it; see audit 04.)
    # REVIEW-LOOP R1 FAIL: PIL rectangle is inclusive — [PAGE_Y-2, PAGE_Y]
    # painted 3 rows (146,147,148) vs measured 1-2 real px line. Now
    # exactly 2 rows: 146-147.
    # DIRECT ROUND: real hairline rows are raw 192-193 = output rows
    # 149-150, not 146-147 (the old rows were tied to PAGE_Y=148, which
    # stays unchanged for the Fix 23 crop — only the drawn line moves).
    d.rectangle([0, 149, W, 150], fill=(68, 71, 70, 255))
    if progress is not None:
        # Loading progress: track + #8ab4f8 fill under the hairline.
        p = max(0.0, min(1.0, progress))
        d.rectangle([0, 149, int(W * p), 150],
                    fill=BLUE)

    # V3 (SMALL #40): nav bg is state-dependent — webpage #1D1E23.
    _draw_nav_bar(d, bg=(29, 30, 35, 255), img=img)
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



_ROBOTO_FILES = {
    False: [Path.home() / "workspace/headed-browser-2-local/fonts"
            / "Roboto-Regular.ttf",
            Path("/usr/share/fonts/truetype/roboto/Roboto-Regular.ttf")],
    True: [Path.home() / "workspace/headed-browser-2-local/fonts"
           / "Roboto-Bold.ttf",
           Path("/usr/share/fonts/truetype/roboto/Roboto-Bold.ttf")],
}

def _roboto(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    """Roboto for tabs/NTP text — DIRECT calibration (224028/224053):
    the real phone renders Roboto, whose metrics differ from this
    box's Noto Sans (e.g. 'Fake internet' = 124x19 real px: Roboto 22
    gives 123x17, Noto 22 gives 133x16). Falls back to _font (Noto)
    when no Roboto file exists. Glyph top = text y + ~5 at these
    sizes (measured)."""
    for p in _ROBOTO_FILES[bold]:
        if p.exists():
            return ImageFont.truetype(str(p), size)
    return _font(bold, size)

def _aniso_layer(w: int, h_real: int):
    layer = Image.new("RGBA", (w, h_real), (0, 0, 0, 0))
    return layer, ImageDraw.Draw(layer)

def _aniso_paste(base: Image.Image, layer: Image.Image,
                 xy: tuple[int, int], h_out: int) -> None:
    if layer.height != h_out:
        layer = layer.resize((layer.width, h_out), Image.LANCZOS)
    base.paste(layer, xy, layer)

def _aniso_fill(base: Image.Image, box: list[int], h_real: int,
                r_real: int, fill) -> None:
    """Filled rounded rect in output `box` whose corner is a real-px
    circle of radius r_real (drawn at real height, y-squashed)."""
    x0, y0, x1, y1 = box
    layer, ld = _aniso_layer(x1 - x0 + 1, h_real)
    ld.rounded_rectangle([0, 0, x1 - x0, h_real - 1], radius=r_real,
                         fill=fill)
    _aniso_paste(base, layer, (x0, y0), y1 - y0 + 1)
def _pill_button(base: Image.Image, x0: int, y0: int, x1: int, y1: int,
                 label: str, icon: str) -> None:
    """Dark rounded pill with icon + label (AI Mode / Incognito).
    DIRECT (224028): buttons are real x66-349 / x370-653, y602-693
    (h92, full-round r46), fill #292e36. Icon centres and text starts
    measured per button: AI icon cx = x0+91, text x0+131; Incognito
    icon cx = x0+82, text x0+124 (real px, x unscaled). Drawn at real
    height (92) and y-squashed to the output box."""
    h_real = 92
    layer, d = _aniso_layer(x1 - x0 + 1, h_real)
    d.rounded_rectangle([0, 0, x1 - x0, h_real - 1], radius=46, fill=AI_PILL)
    cy = h_real // 2
    if icon == "ai":
        cx = 91
        # RECORDING-2 (f001, native): magnifier ink (138,630)-
        # (173,665) = 36x36, and it is an OPEN arc, not a closed
        # ring: the gap is on the right (~-70deg..+50deg) where the
        # sparkle sits and the handle leaves at ~45deg. Stroke ~5.
        # Sparkle ink (161,627)-(176,642) = 16x16 four-point star,
        # centre local (102, 32) = (cx+11, cy-14).
        d.arc([cx - 18, cy - 18, cx + 17, cy + 17], start=45, end=300,
              fill=TXT, width=4)
        d.line([cx + 11, cy + 11, cx + 18, cy + 18], fill=TXT, width=5)
        _sx, _sy = cx + 11, cy - 14
        d.polygon([(_sx, _sy - 9), (_sx + 3, _sy - 3), (_sx + 9, _sy),
                   (_sx + 3, _sy + 3), (_sx, _sy + 9), (_sx - 3, _sy + 3),
                   (_sx - 9, _sy), (_sx - 3, _sy - 3)], fill=TXT)
        tx = 131
    else:  # incognito: hat + glasses
        cx = 82
        # RECORDING-2 (f001, native): hat ink (435,630)-(470,647),
        # glasses (437,650)-(468,663). The hat is a TRAPEZOID crown
        # (flat top 16 wide, slanted sides, outline stroke ~4) over
        # a 36-wide brim — the old arc dome + tiny circles read as
        # a CAR, which is what Khizar flagged. Glasses are two
        # 16x14 outline circles joined under the brim.
        d.polygon([(cx - 8, cy - 18), (cx + 8, cy - 18), (cx + 15, cy - 1),
                   (cx - 15, cy - 1)], outline=TXT, width=4)
        d.line([cx - 18, cy, cx + 18, cy], fill=TXT, width=4)
        d.ellipse([cx - 17, cy + 3, cx - 1, cy + 15], outline=TXT, width=3)
        d.ellipse([cx + 1, cy + 3, cx + 17, cy + 15], outline=TXT, width=3)
        tx = 124
    f = _roboto(24)  # DIRECT: 'AI Mode' spans 85 real px; Roboto 24 = 88
    d.text((tx, cy - 24), label, font=f, fill=TXT)
    _aniso_paste(base, layer, (x0, y0), y1 - y0 + 1)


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
              tab_count: int = 4, battery_pct: int = 82,
              avatar_letter: str | None = "K",
              cast: bool = True) -> Image.Image:
    """Full-screen opaque New Tab Page — his screenshot 1 layout, but
    ONLY generic demo content (his shortcuts + news are personal).
    Fix 21 geometry — every y/height/font is the REAL screenshot value
    x0.78 (phone is 720x1640, frame is 720x1280): doodle y 187-288,
    search pill y 337-449 (112 tall, was 80), AI pills y 476-554,
    shortcuts card y 593-772, news card y 799-1052. Colours are the
    measured hexes: bg #131314, cards #1e1f20, pill #35383b."""
    img = Image.new("RGBA", (W, H), BG)
    d = ImageDraw.Draw(img)
    _draw_status_bar(d, time_str, speed, battery_pct=battery_pct,
                     img=img, cast=cast)

    # toolbar: home, avatar, tab count, menu (no address pill)
    d.rectangle([0, STATUS_H, W, STATUS_H + ADDR_H], fill=BG)
    _home_icon(img, 47, STATUS_H + 47)
    # RECORDING-2 (f001) CORRECTS the DIRECT-224028 note below: the
    # real avatar disc is native x452-499, y112-159 = 48x48 (not
    # 46), mean teal (4,148,163), and it carries a white letter —
    # it is NOT a generic person silhouette. `avatar_letter`
    # selects it ("K" = the reference phone); pass None to fall
    # back to the generic silhouette. Layer 48x48 pasted at
    # (452, 87) squashed to 37 tall -> output bbox (452,87)-
    # (499,124) = the real disc exactly.
    _av, _ad = _aniso_layer(48, 48)
    if avatar_letter:
        _avatar_letter(_ad, 24, 24, 24, avatar_letter)
    else:
        _avatar_generic(_ad, 24, 24, r=23)
    _aniso_paste(img, _av, (452, 87), 37)
    # V2 CONFLICT RESOLUTION (top-ui owns the toolbar row): tabs-direct
    # drew the NTP tab square at +27/+63 with a plain-text digit — the
    # exact geometry top-ui's direct round measured as FAIL vs the
    # real frame ([557,85,593,121], digit unsquashed). Top-ui's block
    # wins here: square +34/+62, digit via _paste_tab_digit (Roboto
    # @22 squashed x0.7805, centred (576,106) -> PASS in DIRECT_top-ui).
    d.rounded_rectangle([557, STATUS_H + 34, 593, STATUS_H + 62],
                        radius=8, outline=TXT, width=4)  # GLYPH-SWEEP: as toolbar
    cnt = str(tab_count)
    _paste_tab_digit(img, 576, 106, cnt, TXT)
    _menu_dots(d, 668, STATUS_H + 36)

    # doodle: dark card + bokeh dots + white "Google" wordmark.
    # Real doodle bbox x198-521, y240-369 in 1640 -> y187-288 here.
    d.rounded_rectangle([198, 187, 521, 288], radius=18, fill=DOODLE_BG)
    for (dx, dy, dr, col) in DOODLE_DOTS:
        d.ellipse([dx - dr, dy - dr, dx + dr, dy + dr], fill=col + (255,))
    _google_wordmark(d, 240, size=76,
                     colors=[(235, 240, 245)] * 6)

    # search pill: + | "Search Google or type URL" | mic | Lens
    # DIRECT (224028): pill x38-682, y432-575 real (h144, full-round
    # r72), fill #35383b. Text glyphs x155-468, y493-520 real; plus
    # bbox x89-118, y489-518; mic x508-529, y484-521; lens x600-624,
    # y486-521. Drawn at real height (144) and y-squashed to 337-449.
    _pl, pd = _aniso_layer(645, 144)
    pd.rounded_rectangle([0, 0, 644, 143], radius=72, fill=PILL)
    _plus(pd, 66, 72, half=14, color=TXT, width=4)  # GLYPH-SWEEP R2: half 15/width 4 inked +16.9% (target 228 native); half 14 lands it
    pd.text((117, 56), "Search Google or type URL", font=_roboto(27),
            fill=(227, 227, 227, 255))
    # RECORDING-2: mic centre local (483.5, 70.5) — was (481, 70)
    _mic(pd, 484, 70)
    # RECORDING-2: Lens redrawn as the real camera glyph (_lens);
    # centre local (579.5, 71.5) — the old inline drawing was a
    # 25-wide rounded square + ring at (574, 70), 11px too narrow
    # and 5px too far left vs the real 36-wide glyph at x600-635.
    _lens(pd, 580, 72)
    _aniso_paste(img, _pl, (38, 337), 112)

    # AI Mode / Incognito pills — DIRECT (224028): real y602-693 ->
    # output y470-541; x66-349 and x370-653 (was y476-554, x65-355).
    _pill_button(img, 66, 470, 349, 541, "AI Mode", "ai")
    _pill_button(img, 370, 470, 653, 541, "Incognito", "incognito")

    # shortcuts card — GENERIC (Wikipedia / Google / YouTube / News)
    # DIRECT (224028): card x32-688, y744-958 real (h214), fill
    # #1e1f20, corner radius 48 real. Circles are 86 real px discs at
    # centres x = 136 + i*152, cy 825 real; labels y902-921 real.
    # Drawn at real height (214) and y-squashed to output 581-748.
    _sc, sd = _aniso_layer(657, 214)
    sd.rounded_rectangle([0, 0, 656, 213], radius=48, fill=CARD_BG)
    shortcuts = [("W", "Wikipedia", (200, 200, 200)),
                 ("G", "Google", BLUE), ("play", "YouTube", (234, 67, 53)),
                 ("N", "News", (52, 168, 83))]
    for i, (ch, label, col) in enumerate(shortcuts):
        cx = 104 + i * 152  # layer coords: real centre 136+i*152, card x0=32
        sd.ellipse([cx - 43, 81 - 43, cx + 43, 81 + 43], fill=CIRCLE_BG)
        if ch == "play":
            sd.polygon([(cx - 13, 81 - 16), (cx - 13, 81 + 16),
                        (cx + 18, 81)], fill=col + (255,))
        else:
            lf = _font(True, 34)
            sd.text((cx - _text_w(sd, ch, lf) // 2, 81 - 24), ch, font=lf,
                    fill=col[:3] + (255,))
        sf = _roboto(20)  # DIRECT: 'OpenCode' = 90x20 real; Roboto 20 = 90x19
        sd.text((cx - _text_w(sd, label, sf) // 2, 153), label, font=sf,
                fill=TXT)
    _aniso_paste(img, _sc, (32, 581), 167)
    # 5th shortcut — DIRECT: NO circle is visible in 224028 (0 px of
    # circle colour in x688-720 at circle rows; its centre by pitch is
    # x744, off-frame). Only its label sliver shows, starting x674.
    # The old copy drew a 5th circle INSIDE the card at cx700 — wrong.
    _l5, ld5 = _aniso_layer(720, 40)
    sf = _roboto(27)
    _lbl = "Browser Apps"
    ld5.text((744 - _text_w(ld5, _lbl, sf) // 2, 0), _lbl, font=sf,
             fill=TXT)
    _aniso_paste(img, _l5, (0, 700), 31)

    # news card — GENERIC demo headline (never his real feed)
    # DIRECT (224028): Discover card x32-688, top y983 real -> output
    # 767, corner radius 48 real (aniso). Headline glyph rows real
    # 1028-1064 / 1076-1112 / 1127-1164 (37 tall, pitch ~49) ->
    # output tops 802/840/880, glyph h29: font 40, pitch 39.
    _aniso_fill(img, [32, 767, 688, 1023], 328, 48, CARD_BG)
    hf = _font(True, 40)
    lines = ["Cats sleep 70% of", "their lives — vets", "explain why"]
    # V2: y 789 -> 794 — tabs-direct measured headline first glyph row
    # 802 with Noto Bold @40; v2's _font is Roboto Bold (top-ui graft),
    # whose ink starts 5px higher. +5 restores the measured 802 row;
    # pitch 39 unchanged.
    y = 794
    for ln in lines:
        d.text((60, y), ln, font=hf, fill=TXT)
        y += 39
    # thumbnail: drawn gradient + play button — DIRECT: real thumb
    # ~144 wide x ~155 real tall -> 144x121 output at (512,784).
    thumb = Image.new("RGB", (144, 121), (30, 90, 110))
    td = ImageDraw.Draw(thumb)
    for i in range(121):
        td.line([(0, i), (144, i)],
                fill=(30 + i // 3, 90 - i // 4, 110 - i // 5))
    img.paste(thumb, (512, 784))
    d.rounded_rectangle([512, 784, 656, 905], radius=14, outline=CARD_BG,
                        width=2)
    d.polygon([(572, 822), (572, 868), (600, 845)], fill=TXT)
    sf = _font(False, 20)
    d.ellipse([60, 952, 84, 976], fill=(52, 168, 83, 255))
    d.text((98, 950), "Science Daily · 5h", font=sf, fill=TXT_DIM)
    _menu_dots(d, 645, 948)

    # Fix 23: a second news card peeking below the first (his NTP shows
    # the next card starting right under it); the old frame had empty
    # space from y~1052 to the nav bar.
    _aniso_fill(img, [32, 1043, 688, 1202], 204, 48, CARD_BG)
    d.rectangle([50, 1093, 200, 1180], fill=(30, 60, 90, 255))
    d.text((220, 1098), "Why Your Phone Battery", font=_font(True, 26),
           fill=TXT)
    d.text((220, 1132), "Dies So Fast", font=_font(True, 26), fill=TXT)
    d.text((220, 1168), "Android Authority  ·  3h", font=_font(False, 18),
           fill=TXT_DIM)

    _draw_nav_bar(d, bg=(18, 18, 18, 255), img=img)  # V3 (SMALL #40): NTP nav bg #121212 (state-dependent)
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
        # WAVE2-MENUS: measured — list Bookmarks glyph is a FILLED star
        # (the top-row star is outline; the original conflated them).
        _pts = []
        for _i in range(10):
            _r = 14 if _i % 2 == 0 else 14 * 0.42
            _a = math.radians(-90 + _i * 36)
            _pts.append((cx + _r * math.cos(_a), cy + _r * math.sin(_a)))
        d.polygon(_pts, fill=color)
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
        # WAVE2-MENUS: plain Material magnifier (was a phone outline
        # with a tiny lens — reads as "mobile search", not Find).
        d.ellipse([cx - 9, cy - 9, cx + 5, cy + 5], outline=color, width=3)
        d.line([cx + 3, cy + 3, cx + 12, cy + 12], fill=color, width=3)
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
        # WAVE2-MENUS: measured — real gear is FILLED with a
        # panel-coloured centre hole (Fix 23 outline ring + teeth
        # read as a sun/cog hybrid at video scale).
        for a in range(0, 360, 45):
            r = math.radians(a)
            tx = cx + 12 * math.cos(r)
            ty = cy + 12 * math.sin(r)
            d.rounded_rectangle([tx - 3, ty - 3, tx + 3, ty + 3], radius=1,
                                fill=color)
        d.ellipse([cx - 11, cy - 11, cx + 11, cy + 11], fill=color)
        d.ellipse([cx - 5, cy - 5, cx + 5, cy + 5], fill=MENU_BG)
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


def _menu_font(size: int) -> ImageFont.FreeTypeFont:
    """WAVE2-MENUS: menu labels are Roboto Regular on the real phone
    (06-menus.md §2/§4.11 — glyph band matches, family does not).
    Prefer Roboto when the host has it (install fonts-roboto);
    fall back to the existing Noto Sans. Size stays measured 23."""
    for cand in (Path(__file__).resolve().parents[2] / "fonts" / "Roboto-Regular.ttf",
                 Path("/usr/share/fonts/truetype/roboto/Roboto-Regular.ttf"),
                 Path("/usr/share/fonts/truetype/roboto/unhinted/RobotoTTF/Fonts/Roboto-Regular.ttf")):
        if cand.exists():
            return ImageFont.truetype(str(cand), size)
    return _font(False, size)



def _menu_icon_real(kind: str, cx: int, cy: int, color, target: int = 36):
    """INTEGRATION (menus): _menu_icon drawn on a tile and scaled so the
    glyph bbox is `target` REAL px (measured list icons ~36 real px;
    the native glyph is ~28). Returns (tile, paste_xy)."""
    tile = Image.new("RGBA", (56, 56), (0, 0, 0, 0))
    _menu_icon(ImageDraw.Draw(tile), kind, 28, 28, color)
    s = round(56 * target / 28)
    tile = tile.resize((s, s), Image.LANCZOS)
    return tile, (round(cx - s / 2), round(cy - s / 2))



# ---- DIRECT menu layer (review-loop/menu/direct, namespaced _md_) ----
MD_RW, MD_RH = 720, 1640  # real phone px (menu-direct)
MD_LABEL     = (227, 227, 227, 255)     # #e3e3e3 MEASURED (was TXT #e8eaed)
MD_ICON      = (196, 199, 197, 255)     # #c4c7c5 MEASURED list-icon core
MD_CIRCLE    = (30, 31, 32, 255)        # #1e1f20 MEASURED (was BG #131314)
MD_CIRCLE_OFF= (76, 78, 80, 255)        # #4c4e50 MEASURED disabled-forward circle
MD_ARROW_OFF = (133, 135, 136, 255)     # #858789 MEASURED forward arrow
MD_DIVIDER_C = (68, 71, 70, 255)        # #444746 MEASURED (was #3c3c3e, invisible)
MD_PANEL_BOX = (196, 92, 707, 1506)     # MEASURED (was 195,72,720,1202 in out-px)
MD_PANEL_R   = 48                       # MEASURED arc fit (was 27 out-px)
MD_ROW_PITCH = 96                       # MEASURED (was 54 out-px = 69 real)
MD_DIV_EXTRA = 21                       # MEASURED extra gap at a divider
MD_FIRST_ROW_CY = 270                   # REC2-R2: was 267; ink band 268 in both 224059 and rec-2 f019 (drift <=3px)
MD_ICON_CX, MD_LABEL_X = 252, 301          # MEASURED
MD_TOP_CY, MD_TOP_DX0, MD_TOP_PITCH, MD_TOP_D = 156, 260, 96, 80   # DIRECT-MEASURED (D1: was 163/78)
_MD_ROBOTO_DIR = Path.home() / "workspace/headed-browser-2-local/fonts"
_MD_FONT_CANDIDATES = [
    _MD_ROBOTO_DIR,                                            # local Roboto (setup S2, verified)
    Path("/usr/share/fonts/truetype/roboto"),
    Path("/usr/share/fonts/truetype/roboto/unhinted/RobotoTTF/Fonts"),
]

def _md_font(bold: bool, size: int):
    """REVIEW R2: Roboto first (06-menus.md §4.11 — real phone is Roboto;
    Noto Sans shifts label widths). Falls back to Noto Sans."""
    name = "Roboto-Bold.ttf" if bold else "Roboto-Regular.ttf"
    for d in _MD_FONT_CANDIDATES:
        f = d / name
        if f.exists():
            return ImageFont.truetype(str(f), size)
    f = FONT_DIR / ("NotoSans-Bold.ttf" if bold else "NotoSans-Regular.ttf")
    return ImageFont.truetype(str(f), size)

def _md_finish(layer_real: Image.Image) -> Image.Image:
    """Real-res layer -> output frame (vertical squash only)."""
    return layer_real.resize((W, H), Image.LANCZOS)

def _md_panel(d: ImageDraw.ImageDraw) -> None:
    d.rounded_rectangle(MD_PANEL_BOX, radius=MD_PANEL_R, fill=MENU_BG)

def _md_shadow(base: Image.Image) -> None:
    """Soft elevation shadow: blurred panel silhouette, NO scrim.
    Measured darkening is only ~2-3 levels — keep alpha low."""
    sh = Image.new("RGBA", (MD_RW, MD_RH), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sh)
    sd.rounded_rectangle([MD_PANEL_BOX[0] - 4, MD_PANEL_BOX[1] + 2,
                          MD_PANEL_BOX[2] - 4, MD_PANEL_BOX[3] + 2],
                         radius=MD_PANEL_R, fill=(0, 0, 0, 90))
    base.alpha_composite(sh.filter(ImageFilter.GaussianBlur(10)))

def _md_menu_icon(d, kind, cx, cy, color=MD_ICON, s=36):
    """List icons at MEASURED ~36px bbox (was ~24-28 output px).
    Only the corrections vs the original are re-implemented here;
    kinds not listed fall through to the original _menu_icon shapes
    scaled to s=36 (import and call it with a scaled draw)."""
    h = s // 2
    if kind == "bookmarks":            # real: FILLED star (top-row star stays outline)
        pts = []
        for i in range(10):
            r = h if i % 2 == 0 else h * 0.42
            a = math.radians(-90 + i * 36)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
        d.polygon(pts, fill=color)
    elif kind == "settings":           # real: FILLED gear, hole in panel colour
        for i in range(8):
            a = math.radians(i * 45)
            x, y = cx + (h - 2) * math.cos(a), cy + (h - 2) * math.sin(a)
            d.rounded_rectangle([x - 4, y - 4, x + 4, y + 4], radius=2, fill=color)
        d.ellipse([cx - h + 4, cy - h + 4, cx + h - 4, cy + h - 4], fill=color)
        d.ellipse([cx - 6, cy - 6, cx + 6, cy + 6], fill=MENU_BG)
    else:
        raise ValueError(f"use original _menu_icon scaled to {s}px for {kind!r}")

def _md_plus(d, cx, cy, half=6, color=(255,255,255,255), width=3):
    d.line([cx - half, cy, cx + half, cy], fill=color, width=width)
    d.line([cx, cy - half, cx, cy + half], fill=color, width=width)

def _md_clock_icon(d, cx, cy, color):
    d.ellipse([cx - 12, cy - 12, cx + 12, cy + 12], outline=color, width=4)
    d.line([cx, cy, cx, cy - 8], fill=color, width=4)
    d.line([cx, cy, cx + 6, cy], fill=color, width=4)

def _md_glyph(d, kind, cx, cy, color):
    """Glyph shapes copied from the repo _menu_icon (native ~28px box,
    centred). bookmarks/settings are handled by _md_menu_icon() at s=36.
    DIRECT D8: outline strokes bumped +1 (3->4, 2->3) — at output
    scale the exact-colour counts of outline glyphs (group, history,
    incognito, trash) measured 15-40% of the real frames' counts."""
    if kind == "back":
        d.arc([cx - 11, cy - 11, cx + 11, cy + 11], start=90, end=270, fill=color, width=3)
        d.polygon([(cx - 11, cy - 11), (cx - 11, cy + 1), (cx - 1, cy - 5)], fill=color)
    elif kind == "forward":
        d.arc([cx - 11, cy - 11, cx + 11, cy + 11], start=270, end=90, fill=color, width=3)
        d.polygon([(cx + 11, cy - 11), (cx + 11, cy + 1), (cx + 1, cy - 5)], fill=color)
    elif kind == "star":
        d.polygon([(cx, cy - 12), (cx + 4, cy - 4), (cx + 12, cy - 3), (cx + 6, cy + 3),
                   (cx + 8, cy + 12), (cx, cy + 7), (cx - 8, cy + 12), (cx - 6, cy + 3),
                   (cx - 12, cy - 3), (cx - 4, cy - 4)], outline=color, width=3)
    elif kind == "download":
        d.line([cx, cy - 12, cx, cy + 6], fill=color, width=3)
        d.polygon([(cx - 7, cy - 1), (cx + 7, cy - 1), (cx, cy + 9)], fill=color)
        d.line([cx - 11, cy + 12, cx + 11, cy + 12], fill=color, width=3)
    elif kind == "refresh":
        d.arc([cx - 11, cy - 11, cx + 11, cy + 11], start=300, end=210, fill=color, width=3)
        d.polygon([(cx + 8, cy - 13), (cx + 13, cy - 2), (cx + 2, cy - 6)], fill=color)
    elif kind == "newtab":
        d.rounded_rectangle([cx - 12, cy - 12, cx + 12, cy + 12], radius=5, outline=color, width=4)
        _md_plus(d, cx, cy, half=6, color=color, width=3)
    elif kind == "incognito":
        d.arc([cx - 12, cy - 10, cx + 12, cy + 6], start=180, end=360, fill=color, width=3)
        d.line([cx - 14, cy, cx + 14, cy], fill=color, width=3)
        d.ellipse([cx - 10, cy + 3, cx - 2, cy + 11], outline=color, width=3)
        d.ellipse([cx + 2, cy + 3, cx + 10, cy + 11], outline=color, width=3)
    elif kind == "group":
        for ox, oy in ((-7, -7), (7, -7), (-7, 7), (7, 7)):
            d.rounded_rectangle([cx + ox - 5, cy + oy - 5, cx + ox + 5, cy + oy + 5],
                                radius=2, outline=color, width=3)
    elif kind == "history":
        _md_clock_icon(d, cx, cy, color)
    elif kind == "trash":
        d.rectangle([cx - 9, cy - 8, cx + 9, cy + 11], outline=color, width=4)
        d.line([cx - 11, cy - 8, cx + 11, cy - 8], fill=color, width=3)
        d.line([cx - 4, cy - 12, cx + 4, cy - 12], fill=color, width=3)
    elif kind == "sliders":
        for yy, xx in ((-8, -6), (0, 6), (8, -4)):
            d.line([cx - 11, cy + yy, cx + 11, cy + yy], fill=color, width=2)
            d.ellipse([cx + xx - 4, cy + yy - 4, cx + xx + 4, cy + yy + 4], fill=color)
    elif kind == "recent":
        d.rounded_rectangle([cx - 12, cy - 10, cx + 12, cy + 10], radius=3, outline=color, width=4)
        d.line([cx - 4, cy - 10, cx - 4, cy + 10], fill=color, width=2)
    elif kind == "share":
        for px, py in ((-8, -8), (8, 0), (-8, 8)):
            d.ellipse([cx + px - 4, cy + py - 4, cx + px + 4, cy + py + 4], fill=color)
        d.line([cx - 8, cy - 8, cx + 8, cy], fill=color, width=2)
        d.line([cx - 8, cy + 8, cx + 8, cy], fill=color, width=2)
    elif kind == "find":
        d.ellipse([cx - 9, cy - 9, cx + 5, cy + 5], outline=color, width=4)
        d.line([cx + 3, cy + 3, cx + 12, cy + 12], fill=color, width=3)
    elif kind == "translate":
        d.text((cx - 11, cy - 13), "G", font=_md_font(True, 22), fill=color)
        d.line([cx + 2, cy + 8, cx + 11, cy - 8], fill=color, width=2)
        d.line([cx + 11, cy - 8, cx + 11, cy + 8], fill=color, width=2)
    elif kind == "reading":
        d.rounded_rectangle([cx - 9, cy - 12, cx + 9, cy + 12], radius=2, outline=color, width=3)
        for yy in (-6, 0, 6):
            d.line([cx - 5, cy + yy, cx + 5, cy + yy], fill=color, width=2)
    elif kind == "install":
        d.rectangle([cx - 11, cy - 10, cx + 11, cy + 6], outline=color, width=4)
        d.line([cx, cy + 6, cx, cy + 12], fill=color, width=2)
        d.line([cx - 6, cy + 12, cx + 6, cy + 12], fill=color, width=2)
    elif kind == "desktop":
        d.rectangle([cx - 12, cy - 10, cx + 12, cy + 6], outline=color, width=4)
        d.line([cx, cy + 6, cx, cy + 12], fill=color, width=3)
        d.line([cx - 7, cy + 12, cx + 7, cy + 12], fill=color, width=3)
    elif kind == "help":
        d.ellipse([cx - 12, cy - 12, cx + 12, cy + 12], outline=color, width=4)
        d.text((cx - 5, cy - 11), "?", font=_md_font(True, 20), fill=color)
    else:
        raise ValueError(kind)

def _md_paste_icon(img, kind, cx, cy, color, size=36):
    """REVIEW R2: every menu icon at the MEASURED ~36 real px bbox.
    The wave-1 file delegated other kinds to the repo _menu_icon at its
    native ~28px, which measured 27px wide on the real canvas (FAIL).
    Here glyphs are drawn on a 28px tile and scaled to 36px;
    bookmarks/settings are drawn natively at s=36 by _md_menu_icon()."""
    if kind in ("bookmarks", "settings"):
        # REC2-R3: bookmarks star measures 40x40 real -> s=40; settings
        # gear at s=36 measures ~40x44 vs real 40x41.
        _md_menu_icon(ImageDraw.Draw(img), kind, cx, cy, color,
                      s=40 if kind == "bookmarks" else 36)
        return
    # V3 GLYPH-FIX: group/trash/incognito are traced filled-path glyphs
    # (core/menu_glyphs.py). They take the layer IMAGE (adapter: pass
    # `img`, not a Draw) at their measured bbox centres — offsets from
    # the row centre (ICON_CX, cy): group (252.5, cy-3.5), trash
    # (251.5, cy-1.5), incognito (251.5, cy-3.5).
    if kind in ("group", "trash", "incognito") and -50 <= cy <= MD_RH + 50:
        _dy = {"group": -3.5, "incognito": -3.5, "trash": -1.5}[kind]
        _dx = 0.5 if kind == "group" else -0.5
        _menu_glyphs.glyph(img, kind, cx + _dx, cy + _dy, color)
        return
    # (off-canvas rows at large scroll fall through to the legacy tile
    # path below — the traced module needs on-canvas centres; those
    # rows are clipped by the panel mask anyway.)
    tile = Image.new("RGBA", (28, 28), (0, 0, 0, 0))
    _md_glyph(ImageDraw.Draw(tile), kind, 14, 14, color)
    # REVIEW R3: scale the glyph CONTENT to 36px, not the tile — glyphs
    # span only ~26/28 of the tile, so R2 measured 33px wide (FAIL vs
    # the measured 36-40 real px). Crop to content, scale content to 36.
    bb = tile.getbbox()
    if bb:
        tile = tile.crop(bb)
        # DIRECT D7: per-kind target boxes measured directly on the
        # real frames (224059 scroll-0 rows + 224104 Downloads):
        # forcing one box for all glyphs missed by up to +12px in
        # height (sliders). Kinds not listed keep the D3 fit-in-38.
        LIST_BOX = {"newtab": (40, 40), "incognito": (36, 34),
                    "group": (39, 39), "history": (36, 36),
                    "trash": (32, 36), "sliders": (36, 30),
                    "download": (34, 32),
                    # REC2-R2 (recording f019, native): recent 48x32,
                    # translate 44x44, share 36x40, find 32x40.
                    "recent": (48, 32), "translate": (44, 44),
                    "share": (36, 40), "find": (32, 40)}
        if kind in LIST_BOX:
            tile = tile.resize(LIST_BOX[kind], Image.LANCZOS)
        else:
            sc = min(38 / tile.width, 38 / tile.height)
            tile = tile.resize((max(1, round(tile.width * sc)),
                                max(1, round(tile.height * sc))), Image.LANCZOS)
    img.alpha_composite(tile, (cx - tile.width // 2, cy - tile.height // 2))

def _md_top_icon(img, kind, cx, cy, color):
    """DIRECT D2: top-row glyphs drawn directly at real scale.
    Direct measurements in 224059 (bbox / exact-colour px):
      back 31x30 n222, forward 31x30 n222 — Material arrows: shaft
        30x4 at cy (rows 154-157 for cy 156), head arms from the tip
        (cx+15, cy) to (cx, cy-15) / (cx, cy+15), stroke 4.
      star 36x35 n331 (outline star), download 28x34 n438,
      refresh 32x32 n326 — all with much heavier strokes than the
      tile-scaled versions produced (n8 / 64 / 69)."""
    d = ImageDraw.Draw(img)
    if kind in ("back", "forward"):
        # DIRECT D8: exact real bbox 31x30 (D2 drew 33x33 — PIL caps
        # add ~2px); arms to cy+-14, shaft cx-14..cx+14.
        s = 1 if kind == "forward" else -1
        tip = cx + s * 14
        d.line([cx - s * 14, cy, tip, cy], fill=color, width=4)
        d.line([tip, cy, cx, cy - 14], fill=color, width=4)
        d.line([tip, cy, cx, cy + 14], fill=color, width=4)
    elif kind == "star":
        # V3 GLYPH-FIX: traced filled star at measured centre
        # (451.5, 155) for circle centre (452, 156). Off-canvas
        # (scrolled) centres keep the legacy outline star.
        if -50 <= cy <= MD_RH + 50:
            _menu_glyphs.top_icon(img, "star", cx - 0.5, cy - 1, color)
            return
        pts = []
        for i in range(10):
            r = 18 if i % 2 == 0 else 18 * 0.42
            a = math.radians(-90 + i * 36)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
        d.polygon(pts, outline=color, width=4)
    elif kind == "download":
        # D8: real download is bolder (n438 vs D2's 318 native)
        d.line([cx, cy - 16, cx, cy + 7], fill=color, width=7)
        d.polygon([(cx - 10, cy - 2), (cx + 10, cy - 2), (cx, cy + 11)], fill=color)
        d.line([cx - 13, cy + 15, cx + 13, cy + 15], fill=color, width=5)
    elif kind == "refresh":
        # V3 GLYPH-FIX: traced ring-segment + arrowhead at measured
        # centre (643.5, 155.5) for circle centre (644, 156).
        # Off-canvas (scrolled) centres keep the legacy arc.
        if -50 <= cy <= MD_RH + 50:
            _menu_glyphs.top_icon(img, "refresh", cx - 0.5, cy - 0.5, color)
            return
        d.arc([cx - 15, cy - 15, cx + 15, cy + 15], start=300, end=215, fill=color, width=4)
        d.polygon([(cx + 10, cy - 17), (cx + 17, cy - 4), (cx + 3, cy - 9)], fill=color)
    else:
        _md_paste_icon(img, kind, cx, cy, color)

def build_menu(time_str: str, speed: str = "31.3", scroll: int = 0,
               _orig_icon=None, _status=None, _nav=None,
               scrollbar: float = 0.0) -> Image.Image:
    """Overflow menu. `scroll` = content offset in REAL px (0 = top,
    ~452 reproduces screenshot 224104 — DIRECT D5: band/divider fit
    and panel-MAE argmin (450) against the real frame; the earlier
    ~310 figure was wrong by ~140px). Content (incl. top circles)
    scrolls inside a FIXED panel, clipped to it — as on the phone.
    Status/nav bars are NOT part of this layer: the caller composites
    it over the normal frame, so opening the menu never cross-fades
    the clock/nav (original bug)."""
    img = Image.new("RGBA", (MD_RW, MD_RH), (0, 0, 0, 0))
    _md_shadow(img)
    d = ImageDraw.Draw(img)
    _md_panel(d)
    # --- scrollable content, clipped to panel interior ---
    content = Image.new("RGBA", (MD_RW, MD_RH), (0, 0, 0, 0))
    cd = ImageDraw.Draw(content)
    top = [("back", MD_LABEL, MD_CIRCLE), ("forward", MD_ARROW_OFF, MD_CIRCLE_OFF),
           ("star", MD_LABEL, MD_CIRCLE), ("download", MD_LABEL, MD_CIRCLE),
           ("refresh", MD_LABEL, MD_CIRCLE)]
    for i, (kind, col, fill) in enumerate(top):
        cx = MD_TOP_DX0 + i * MD_TOP_PITCH
        cy = MD_TOP_CY - scroll
        cd.ellipse([cx - MD_TOP_D // 2, cy - MD_TOP_D // 2, cx + MD_TOP_D // 2,
                    cy + MD_TOP_D // 2], fill=fill)
        _md_top_icon(content, kind, cx, cy, col)  # DIRECT D2: real-scale top glyphs
    cy = MD_FIRST_ROW_CY - scroll
    f = _md_font(False, 30)   # glyph band 22px MEASURED; original 23 out-px ≈ same
    for item in MENU_ITEMS:
        if item is None:
            dy = cy - MD_ROW_PITCH // 2 + MD_DIV_EXTRA // 2
            cd.line([228, dy, 675, dy], fill=MD_DIVIDER_C, width=2)
            cy += MD_DIV_EXTRA
            continue
        kind, label = item
        _md_paste_icon(content, kind, MD_ICON_CX, cy, MD_ICON)  # REVIEW R2
        cd.text((MD_LABEL_X, cy), label, font=f, fill=MD_LABEL, anchor="lm")
        if kind == "desktop":   # MEASURED checkbox 633-669, 36px, r6, w3
            cd.rounded_rectangle([633, cy - 18, 669, cy + 18], radius=6,
                                 outline=MD_LABEL, width=3)
        cy += MD_ROW_PITCH
    # DIRECT D4: bottom fading edge, measured on 224059 — the Reading
    # row's alpha falls linearly ~0.65 @ y1465 -> ~0.09 @ y1483 and is
    # gone below ~1488, while the panel itself runs to y1505. Scale
    # the content layer's alpha over y1452..1488 (viewport effect:
    # same panel-relative zone at any scroll offset); the panel drawn
    # underneath then shows through, corners handled by the mask.
    FADE_Y0, FADE_Y1 = 1452, 1488
    alpha = content.getchannel("A")
    px = alpha.load()
    for yy in range(FADE_Y0, MD_RH):
        a = 0.0 if yy >= FADE_Y1 else (FADE_Y1 - yy) / (FADE_Y1 - FADE_Y0)
        if a < 1.0:
            row = alpha.crop((0, yy, MD_RW, yy + 1))
            row = row.point(lambda v, a=a: int(v * a))
            alpha.paste(row, (0, yy))
    content.putalpha(alpha)
    mask = Image.new("L", (MD_RW, MD_RH), 0)
    ImageDraw.Draw(mask).rounded_rectangle(MD_PANEL_BOX, radius=MD_PANEL_R, fill=255)
    img.paste(content, (0, 0), Image.composite(content, Image.new("RGBA", (MD_RW, MD_RH)), mask))
    # DIRECT D6: PIL paste interpolates the alpha channel too, so the
    # faded rows come out at alpha ~197 instead of opaque — when the
    # pipeline composites this layer over a page, the page bleeds
    # through the fade (measured: layer px (264,1465) = (147,148,148)
    # at alpha 197; composited over the control page it became
    # (121,128,151) vs real (146,148,147)). The panel is opaque by
    # design: force alpha 255 inside the panel box.
    _a = img.getchannel("A")
    ImageDraw.Draw(_a).rounded_rectangle(MD_PANEL_BOX, radius=MD_PANEL_R, fill=255)
    img.putalpha(_a)
    if scrollbar > 0:
        # REC2-R2 scrollbar thumb (native): x700-706, fill (127,129,129),
        # top = 95 + 0.715*scroll, len = 1042 + 0.055*scroll. Visible on
        # open / just after scrolling, then fades (~0.4-0.6s) — which is
        # why the static screenshots show none. Default 0.0 preserves
        # every screenshot verdict; convert() passes the fade value.
        sb_top = 95 + round(0.715 * scroll)
        sb_len = 1042 + round(0.055 * scroll)
        sb_a = max(0, min(255, round(255 * scrollbar)))
        ImageDraw.Draw(img).rounded_rectangle(
            [700, sb_top, 706, min(sb_top + sb_len, 1505)], radius=3,
            fill=(127, 129, 129, sb_a))
    return _md_finish(img)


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
KEYBOARD_ROW_DY = [83, 161, 240, 319]  # DIRECT (224033 squashed): key band tops 890/968/1047/1126 minus y0 807; pitches 78/79/79 (81 drifted +5px by row 4)
KEYBOARD_KEY_H = 63
KEYBOARD_GAP = 11
KEYBOARD_ROWS = [
    (list("qwertyuiop"), [60] * 10, 9),
    (list("asdfghjkl"), [60] * 9, 45),
    (["shift"] + list("zxcvbnm") + ["back"], [95] + [60] * 7 + [97], 9),
    (["?123", "/", "globe", "English", ".", "go"],
     [90, 60, 60, 274, 60, 97], 9),  # V3 GBOARD: ?123 real w90 nat (was 95)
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
            x += w + KEYBOARD_GAP
    # AUDIT-08: map characters Gboard typists actually send to drawn keys.
    alias = {" ": "English", "\b": "back", "Backspace": "back",
             ".": ".", ",": "/"}
    if char in alias:
        return key_center(alias[char], y0)
    if char.isupper():
        return key_center(char.lower(), y0)
    raise KeyError(f"no drawn key for {char!r}")


# ---- WAVE2-KB: suggestion strip, shift state, backspace semantics ----
# All three work INSIDE the existing event/geometry contract: no new
# touchlog fields, no moved coordinates. The strip reuses the measured
# 81px toolbar band (y0..y0+81); key_center stays the single geometry
# source; suggest_query keeps its name/behaviour for normal typing.

#: Canonical char a caller logs for backspace (touchlog.key("back", ...),
#: coords from key_center("back")). Aliases "Backspace"/"\b" are accepted
#: by the converter for robustness, but "back" is the standard.
BACKSPACE_CHAR = "back"
_BACKSPACE_ALIASES = {"back", "Backspace", "\b"}
#: Named keys that change no text when they appear as a key event.
_NO_TEXT_KEYS = {"shift", "globe", "?123", "go"}


def apply_key_char(text: str, char: str) -> str:
    """One key event applied to the composed text (token-stream semantics).

    backspace pops the last character (the pill text CAN shrink now —
    08-report §4); "English" (the space bar's label) and " " append a
    space; named non-text keys are ignored; "go" is ignored here and
    excluded by callers as before; every other char appends verbatim
    (upper-case preserved)."""
    if char in _BACKSPACE_ALIASES:
        return text[:-1]
    if char == "English":
        return text + " "
    if char in _NO_TEXT_KEYS:
        return text
    return text + char


def suggest_query_from_events(events: list[dict], ft: float) -> str:
    """Composed omnibox text at frame time ft, from the logged key events
    of the most recent suggest window — WITH backspace semantics.
    Drop-in replacement for convert()'s old join-only suggest_query()."""
    opens = [e["t"] for e in events
             if e["kind"] == "suggest_open" and e["t"] <= ft]
    if not opens:
        return ""
    start = opens[-1]
    text = ""
    for e in events:
        if e["kind"] == "key" and start <= e["t"] <= ft:
            text = apply_key_char(text, e["char"])
    return text


def current_word(query: str) -> str:
    """The word currently being composed (after the last space)."""
    return query.rsplit(" ", 1)[-1] if query else ""


def _lev(a: str, b: str) -> int:
    """Tiny Levenshtein (vocab is 8 entries; no dependency needed)."""
    if abs(len(a) - len(b)) > 2:
        return 3
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1,
                           prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def predict_suggestions(query: str,
                        vocab: list[str] = SUGGESTIONS) -> tuple[str, str, str] | None:
    """Gboard's 3-slot prediction for the current composition.

    Returns (left, centre, right) or None when nothing is being composed
    (empty query -> the accessory toolbar stays, as on a real phone
    before typing starts). Centre is the best completion and is drawn
    bold. Rules, in order:
      * trailing space: predict a NEXT word — vocab order, centre first;
      * prefix completions of the current word, in vocab order;
      * an exact word: centre is the word itself (bold composed word);
      * no prefix match: a 1-edit vocab word becomes the centre slot
        (the autocorrect candidate a real Gboard would offer);
      * otherwise centre is the raw word, slots beside it stay empty."""
    if not query:
        return None
    word = current_word(query)
    if word == "":
        top = list(vocab[:3])
        while len(top) < 3:
            top.append("")
        return (top[1], top[0], top[2])
    lw = word.lower()
    cands = [s for s in vocab if s.lower().startswith(lw) and s.lower() != lw]
    if lw in [s.lower() for s in vocab]:
        centre = next(s for s in vocab if s.lower() == lw)
        rest = cands[:2] + ["", ""]
        return (rest[0], centre, rest[1])
    if cands:
        rest = cands[1:3] + ["", ""]
        return (rest[0], cands[0], rest[1])
    close = [s for s in vocab if _lev(lw, s.lower().split(" ")[0]) == 1]
    if close:
        return ("", close[0], "")
    return ("", word, "")


def shift_active_for(query: str) -> bool:
    """Auto-shift state Gboard would be in for this composed text:
    active at the start of a field and after sentence-ending
    punctuation + space. (No 'shift' event exists in the log format,
    so this derivation — plus build_suggestions' explicit override —
    is the honest source; 08-report §5.)"""
    return query.endswith((". ", "! ", "? "))  # DIRECT (224033): at the empty field the real phone shows LOWERCASE labels and an INACTIVE #373c41 shift key — auto-shift is NOT active at field start on this phone, contrary to the earlier spec assumption


def _draw_keyboard(d: ImageDraw.ImageDraw, y0: int = 807,
                   query: str = "",
                   shift_active: bool = False,
                   img: Image.Image | None = None) -> None:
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
    # V2: v1's INTEGRATION FIX re-applied — the keyboard-direct base
    # predates it. At kb_dy = full travel (395) the keyboard is exactly
    # off-screen (y0 = 1202 = H - NAV_H) and the key-area rectangle
    # below would be inverted (PIL ValueError). Fully off-screen =
    # draw nothing; partially on screen = draw the key area only when
    # its top is above the nav bar.
    if y0 >= H - NAV_H:
        return
    d.rectangle([0, y0, W, y0 + KEYBOARD_ROW_DY[0]], fill=KB_TOOLBAR)
    if y0 + KEYBOARD_ROW_DY[0] < H - NAV_H:
        d.rectangle([0, y0 + KEYBOARD_ROW_DY[0], W, H - NAV_H], fill=KB_AREA)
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
    d.ellipse([633, cy - 32, 697, cy + 32], fill=KEY)  # DIRECT (224033): mic circle patch dominant is #484c4f, not #3a3f44
    d.rounded_rectangle([659, cy - 18, 671, cy + 8], radius=6, fill=TXT)
    d.arc([654, cy - 6, 676, cy + 22], start=0, end=180, fill=TXT, width=3)
    d.line([665, cy + 18, 665, cy + 26], fill=TXT, width=3)
    d.line([658, cy + 26, 672, cy + 26], fill=TXT, width=3)
    # WAVE2-KB (08-report §2): once a word is being composed, real Gboard
    # swaps the accessory toolbar for the suggestion strip. The strip
    # lives INSIDE the same measured 81px band — it paints over the
    # toolbar icons just drawn, no geometry moves.
    strip = predict_suggestions(query)
    if strip is not None:
        d.rectangle([0, y0, W, y0 + KEYBOARD_ROW_DY[0]], fill=KB_TOOLBAR)
        for i, slot in enumerate(strip):
            if not slot:
                continue
            sf = _kb_font(i == 1, 24 if i == 1 else 22)
            fill = TXT if i == 1 else TXT_DIM
            d.text((i * (W // 3) + W // 6 - _text_w(d, slot, sf) // 2,
                    cy - 15), slot, font=sf, fill=fill)
        for sx in (W // 3, 2 * W // 3):
            d.line([sx, y0 + 18, sx, y0 + 63], fill=DIVIDER, width=2)
    # V3 GBOARD (recording-2): the hand-drawn toolbar above is replaced
    # by the measured gboard_panels toolbar (ladder centres
    # 45/151/255/359/463/567, mic circle Ø68 #484c4f centre x673 nat,
    # cy out y0+33). In the QUERY state the suggestion strip has painted
    # over the toolbar — SMALL #23: the mic must NOT vanish while
    # typing, so only the mic-circle region (x>=620) of the measured
    # toolbar is re-pasted over the strip.
    if img is not None and _gp_toolbar is not None:
        if strip is None:
            _gp_toolbar(img, y0=y0)
        else:
            _tmp = img.copy()
            _gp_toolbar(_tmp, y0=y0)
            img.paste(_tmp.crop((620, y0, W, y0 + 81)), (620, y0))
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
                # DIRECT (224033) — SETTLED: the go key is an ELLIPSE
                # filling its whole slot (bbox 613..710 x 1126..1187
                # squashed; bbox corners are keyboard bg #292e33 and
                # the blue row-profile narrows to ~52px at the 5%/95%
                # heights vs 96px at centre — a rounded rect would be
                # near-full width there). Fill #5e97f6, arrow WHITE
                # (255,255,255; 0 dark px in the real bbox).
                d.ellipse([x, y, x + w, y + h], fill=GO_BLUE)
                ay = y + h // 2
                d.line([x + 30, ay, x + 66, ay],
                       fill=(255, 255, 255, 255), width=5)
                d.polygon([(x + 68, ay), (x + 54, ay - 10),
                           (x + 54, ay + 10)],
                          fill=(255, 255, 255, 255))
            elif lab == "shift":
                # WAVE2-KB (08-report §5): shift has a visible ACTIVE
                # state — lighter key fill + FILLED arrow — vs the
                # inactive outline arrow. Driven by shift_active
                # (derived in shift_active_for() or passed explicitly).
                d.rounded_rectangle([x, y, x + w, y + h], radius=8,
                                    fill=(95, 100, 105, 255) if shift_active else KEY_DARK)  # DIRECT: inactive shift is #373c41 in 224033 (active fill unverified — no active-shift frame)
                if img is not None and not shift_active:
                    # GLYPH-SWEEP traced outline arrow (see tile def)
                    _paste_native(img, _kb_shift_tile(), x, y / _SQUASH)
                else:
                    tri = [(x + w // 2, y + 16), (x + w // 2 - 12, y + 32),
                           (x + w // 2 + 12, y + 32)]
                    if shift_active:
                        d.polygon(tri, fill=TXT)
                    else:
                        d.polygon(tri, outline=TXT, width=3)
                    d.line([x + w // 2, y + 32, x + w // 2, y + 44],
                           fill=TXT, width=3)
            elif lab == "back":
                d.rounded_rectangle([x, y, x + w, y + h], radius=8, fill=KEY_DARK)  # DIRECT: backspace is #373c41 in 224033
                if img is not None:
                    # GLYPH-SWEEP traced tag glyph (see tile def)
                    _paste_native(img, _kb_backspace_tile(), x, y / _SQUASH)
                else:
                    d.rounded_rectangle([x + 16, y + 19, x + w - 16, y + 40],
                                        radius=4, outline=TXT, width=3)
                    _close_x(d, x + w // 2, y + h // 2, half=7, color=TXT)
            elif lab == "globe":
                d.rounded_rectangle([x, y, x + w, y + h], radius=8, fill=KEY)
                if img is not None:
                    # GLYPH-SWEEP traced grid globe (see tile def)
                    _paste_native(img, _kb_globe_tile(), x, y / _SQUASH)
                else:
                    d.ellipse([x + 18, y + 15, x + w - 18, y + h - 15],
                              outline=TXT, width=3)
                    d.line([x + w // 2, y + 15, x + w // 2, y + h - 15],
                           fill=TXT, width=2)
                    d.line([x + 18, y + h // 2, x + w - 18, y + h // 2],
                           fill=TXT, width=2)
            else:
                # DIRECT (224033): ?123, '/' and '.' are the dark
                # #373c41; globe and space are the letter fill #484c4f.
                # ?123 is a PILL (at top+6 its run is inset ~19px).
                fill = KEY_DARK if lab in ("?123", "/", ".") else KEY
                d.rounded_rectangle([x, y, x + w, y + h],
                                    radius=31 if lab == "?123" else 8,
                                    fill=fill)
                # WAVE2-KB: Roboto labels (§9.7) + upper-case labels
                # while shift is active (§5).
                if lab == "/":
                    # GLYPH-SWEEP: real '/' is a plain stroke [138,1469,
                    # 150,1494] native in (195,197,198), ink 90 — the
                    # Roboto text glyph inked -41.6% in (232,234,237).
                    d.line([x + 37.5, y + 39, x + 30.5, y + 22],
                           fill=KB_GLYPH, width=4)
                elif lab == ".":
                    # GLYPH-SWEEP: real '.' is a 5x4 dot at native
                    # (570,1493)-(574,1496) in (195,197,198).
                    d.ellipse([x + 33, y + 39, x + 37, y + 41],
                              fill=KB_GLYPH)
                else:
                    shown = lab.upper() if (shift_active and len(lab) == 1
                                            and lab.isalpha()) else lab
                    f = _kb_font(False, 24)
                    d.text((x + w // 2 - _text_w(d, shown, f) // 2,
                            y + 17), shown, font=f, fill=TXT)
                if r == 0 and lab not in ("/", "."):
                    nf = _font(False, 11)
                    d.text((x + w - 18, y + 4), nums[labels.index(lab)],
                           font=nf, fill=TXT_DIM)
            x += w + KEYBOARD_GAP


def build_suggestions(time_str: str, speed: str = "31.3",
                      query: str = "", kb_dy: int = 0,
                      caret_on: bool = True,
                      shift_active: bool | None = None) -> Image.Image:  # AUDIT-08
    # WAVE2-KB: shift_active=None derives the auto-shift state from the
    # query (shift_active_for); pass True/False to force a state (e.g. a
    # task that logged a manual shift tap). The query also drives the
    # suggestion strip inside _draw_keyboard.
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
    _draw_status_bar(d, time_str, speed, bg=SUGG_SCREEN, img=img)
    # full-width search pill (real y 70-144)
    # REC2-SEARCH FAIL->FIX: the real FOCUSED pill fill is #1a1a1a —
    # the SAME near-black as the rows panel (f003 + 224037: dominant
    # (26,26,26) inside the pill) — not the NTP pill's #35383b. The
    # pill is only separated from the panel by the #27282b screen gap
    # band (native y184-191) between them.
    d.rounded_rectangle([16, 70, 704, 144], radius=37, fill=(26, 26, 26, 255))
    # REC2-SEARCH: plus is anisotropic on the real phone — ink
    # (59,123)-(84,148) native = 26 wide x 19.5 tall out, centre
    # (71.5, 105.8). The old _plus(half=11) drew a 23x23 square.
    d.line([59, 105, 84, 105], fill=TXT, width=3)
    d.line([71, 96, 71, 116], fill=TXT, width=5)
    # REC2-SEARCH: text starts at ink x129 (was 110/115, ~19px too far
    # left); placeholder core is #c4c7c5 (196,199,197), typed/row text
    # #e3e3e3 (227,227,227) — both Roboto Medium 26, ink y-squashed.
    f = _sugg_font(26)
    _paste_text_ink(img, query or "Search Google or type URL", f,
                    TXT if query else (196, 199, 197, 255), 129, 98)
    if query and caret_on:  # AUDIT-08: real caret blinks (~1.06s period)
        # typing caret just after the last letter
        cx = 129 + int(f.getlength(query)) + 4
        d.line([cx, 96, cx, 118], fill=TXT, width=3)
    # REC2-SEARCH: mic ink centre (559.5, 105) out, lens (655.5, 105.8)
    # — the old _mic/_lens sat at cx 535/620 (24/36px too far left),
    # and both glyphs were the wrong size/shape (see _mic_rs/_lens_rs).
    _mic_rs(img, 559.5, 105, (227, 227, 227, 255))
    _lens_rs(img, 655.5, 105.8, (227, 227, 227, 255))
    # rounded panel behind the rows (real panel top y~150, sides
    # x 16-704); it stretches down to meet the keyboard as it slides.
    d.rounded_rectangle([16, 150, 704, min(1202, 807 + kb_dy)], radius=24,
                        fill=SUGG_BG)
    # suggestion rows: prefix matches first (real Chrome narrows the
    # list as you type), then the remaining generic rows
    pref = (query or "").lower()
    rows = [s for s in SUGGESTIONS if s.lower().startswith(pref)]
    rows += [s for s in SUGGESTIONS if s not in rows]
    # REC2-SEARCH FAIL->FIX: rows started at y=200 — 50 output px too
    # low. Real row 1 spans the panel's first 112 native px: panel top
    # out 150, row-1 clock centre out 193.2, pitch 112 native = 87.4
    # out (code pitch 86 kept, within 1.4). Dividers on the real phone
    # are a 2px band of the SCREEN colour (native (41,40,43) at
    # y302-303), not a #3c3c3e line.
    y = 150.0
    for s in rows:
        yi = round(y)
        _clock_rs(img, 71.5, yi + 43, (196, 199, 197, 255))
        _paste_text_ink(img, s, f, (227, 227, 227, 255), 129, yi + 35)
        _arrow_rs(img, 656.5, yi + 43, (227, 227, 227, 255))
        d.line([16, yi + 85, 704, yi + 85], fill=SUGG_SCREEN, width=2)
        y += 87.4  # real pitch 112 native = 87.4 out (86 drifted -11 by row 8)
        if y > 790:
            break
    if shift_active is None:
        shift_active = shift_active_for(query)
    _draw_keyboard(d, 807 + kb_dy, query=query, shift_active=shift_active,
                   img=img)
    _draw_nav_bar(d, bg=SUGG_SCREEN, keyboard=True, img=img)
    return img


# ---- tab switcher (dark, his screenshot 5) ----
# Fix 23: cards re-measured from his screenshot 5 (224053) — Fix 21
# measured the row height in 1640px (435) and used it as the 1280
# value, so cards were 444 tall and the 2nd row was cut off by the
# nav bar. Real: row1 y 250-589, row2 y 617-940 (scaled), cards
# 320x330, margin 30, row gap 28, col gap 20.
CARD_W, CARD_H = 313, 341
CARD_GAP_X, CARD_GAP_Y, MARGIN = 31, 24, 31
SWITCHER_ROW0_Y = 249
SWITCHER_TOP_H = 110
# Wave2 (tabs/NTP audit 07): output-px -> dp scale for WIDTH is
# 720 native px / 412 dp = 1.75. Measured Fix-23 geometry above is
# KEPT (margin 30 = 17dp, gaps 20/28 = 11/16dp vs generic 12dp spec)
# because it was sampled from screenshot 224053 -- do not "correct"
# it to the generic spec without re-measuring that screenshot.
# Card corner radius was NOT measured, and 24 output px = 14dp is a
# Discover-card radius, not a tab card: real tab cards are 8dp.
CARD_RADIUS = 48          # real px, fitted from corner scans (was 14)
THUMB_RADIUS = 40         # real px, thumbnail bottom corners
SELECTED_CARD_OUTLINE = False  # audit T4: NO blue outline in grid view
FAVICON_D = 36            # real px (was 28, y-squashed in x too)


def card_rect(index: int) -> tuple[int, int, int, int]:
    """Card bounding box (x0, y0, x1, y1) in the 720x1280 frame.
    DIRECT 224053: real cards 313x437 at (31,319) and (375,787);
    output = x unscaled, y x0.7805: 313x341 at (31,249) / (375,614)."""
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
                       speed: str = "31.3",
                       incognito: bool = False) -> Image.Image:
    """Full-screen opaque dark Chrome Android tab grid — his screenshot 5.
    cards: [{"title", "domain", "image", "favicon": (letter, (r,g,b))}]."""
    img = Image.new("RGBA", (W, H), BG)
    d = ImageDraw.Draw(img)
    _draw_status_bar(d, clock or "", speed, img=img)

    # top bar: blue "+" button, centre control, menu dots.
    # DIRECT (224053): "+" button x32-111, y96-175 real, fill #a8c7fa
    # (code used #8ab4f8). Centre control: OUTER pill #1e1f20
    # x268-451, y88-183 real; inner segment #37393b x276-355, y96-175;
    # count = #e3e3e3 rounded-square OUTLINE x298-333, y118-153 real
    # with the digit inside (code drew a bare digit, no box); grid
    # icon = 4 squares spanning x386-421, y118-153 real.
    top = STATUS_H
    d.rounded_rectangle([32, 75, 111, 137], radius=16, fill=SEL_BLUE)
    # (plus glyph itself is drawn below, after the centre control —
    # RECORDING2-D R1 aniso dark-blue version)
    _aniso_fill(img, [268, 69, 451, 143], 96, 48, SWITCHER_OUTER)
    _aniso_fill(img, [276, 75, 355, 137], 80, 28, SWITCHER_SEG)  # GLYPH-SWEEP: real segment radius ~28 native (fill 5289 + outline exclusion), not a 40 stadium (fill -15%)
    d.rounded_rectangle([298, 92, 333, 120], radius=7,
                        outline=(227, 227, 227, 255), width=4)
    cnt = str(len(cards))
    # GLYPH-SWEEP: digit via the DIRECT-measured _paste_tab_digit
    # (squashed Roboto @22) like the toolbar box — the unsquashed
    # text digit + width-3 box inked -9.7%, width 4 alone overshoots.
    _paste_tab_digit(img, 315, 106, cnt, (227, 227, 227, 255))
    # GLYPH-SWEEP: the grid icon is 4 HOLLOW squares 16x16 native,
    # stroke 4, at (386,118)/(406,118)/(386,138)/(406,138) — pre-sweep
    # drew 4 FILLED rounded squares (shape FAIL, ink +36%).
    _gl, _gd = _aniso_layer(720, 200)
    for _gx, _gy in ((386, 118), (406, 118), (386, 138), (406, 138)):
        _gd.rectangle([_gx, _gy, _gx + 15, _gy + 15],
                      outline=(227, 227, 227, 255), width=4)
    _aniso_paste(img, _gl, (0, 0), 156)
    # RECORDING2-D R1: plus glyph is DARK BLUE #052c6f (5,44,111), not
    # near-black (31,31,31); real glyph 32x32 native -> 32 wide x 25
    # tall output, centre (71,106) out. Draw the two arms separately
    # (aniso): horizontal half 16 / vertical half 12, stroke 6.
    # GLYPH-SWEEP: real plus stroke is ~5 native (ink 246); width 6/6
    # output inked +62%. Horizontal arm 4 (y-squashed), vertical 5.
    d.line([71 - 16, 106, 71 + 16, 106], fill=(5, 44, 111, 255), width=3)
    d.line([71, 106 - 12, 71, 106 + 12], fill=(5, 44, 111, 255), width=4)
    # RECORDING2-D R1: switcher dots span output y94-118 (real
    # 120-151), same as the toolbar state — y_top 94, not 101 (+7 bug).
    _menu_dots(d, 668, 94)

    # "Search your tabs" pill — DIRECT: x33-686, y208-287 real, fill
    # (51,53,55), text glyphs x65-262, y237-264 real. No icon.
    # RECORDING2-D R1: real placeholder text colour is (195,197,197)
    # (#c3c5c5, sampled from f015 glyph cores), not #e3e3e3.
    _sp, spd = _aniso_layer(656, 80)
    spd.rounded_rectangle([0, 0, 655, 79], radius=40, fill=SEARCH_TABS)
    spd.text((33, 24), "Search your tabs", font=_roboto(27),
             fill=(195, 197, 197, 255))
    _aniso_paste(img, _sp, (32, 162), 62)

    # grid of tab cards — each card is built at REAL size (313x437)
    # and y-squashed to 313x341, so the 48 real-px corner, 80-tall
    # header, 36px favicon, 20x20 close and 8px frame are all exact.
    for i, card in enumerate(cards):
        x0, y0, x1, y1 = card_rect(i)
        selected = bool(card.get("selected"))
        frame = SEL_BLUE if selected else CARD_FRAME
        fg = SEL_TXT if selected else (227, 227, 227, 255)
        layer, cd = _aniso_layer(CARD_W, 437)
        cd.rounded_rectangle([0, 0, CARD_W - 1, 436], radius=CARD_RADIUS,
                             fill=frame)
        # header: favicon (36x36 real at inset 23,23) + title + close
        # RECORDING2-D R1: the real switcher shows each site's OWN
        # favicon (orange M logo, round Muse avatar, Google G) — not a
        # generated letter tile. If the card carries "favicon_image"
        # (path), paste that image at 36x36; "favicon_circle": True
        # masks it to a circle (avatar/G-style). Letter tile remains
        # only as a fallback when no image was captured.
        fav_img = card.get("favicon_image")
        if fav_img and Path(fav_img).exists():
            fi = Image.open(fav_img).convert("RGBA").resize(
                (FAVICON_D, FAVICON_D), Image.LANCZOS)
            if card.get("favicon_circle"):
                cm = Image.new("L", (FAVICON_D, FAVICON_D), 0)
                ImageDraw.Draw(cm).ellipse(
                    [0, 0, FAVICON_D - 1, FAVICON_D - 1], fill=255)
                layer.paste(fi, (x0 - x0 + 23, 23), cm)
            else:
                layer.paste(fi, (23, 23), fi)
        else:
            letter, col = card.get("favicon", ("W", (120, 120, 120)))
            cd.rounded_rectangle([23, 23, 23 + FAVICON_D, 23 + FAVICON_D],
                                 radius=8, fill=tuple(col[:3]) + (255,))
            lf = _font(True, 22)
            cd.text((23 + FAVICON_D // 2 - _text_w(cd, letter, lf) // 2, 29),
                    letter, font=lf, fill=(255, 255, 255, 255))
        title = card.get("title", "Wikipedia")
        tf = _roboto(22)  # DIRECT: 'Fake internet' = 124x19 real px
        _full_w = _text_w(cd, title, tf)
        # RECORDING2-D R2: real title slot is narrower than the close
        # reserve suggests — in f015 BOTH truncated titles' ink ends
        # at card-relative ~216 (full) fading to ~230, i.e. effective
        # max_w 152, not 177 ('Browser auto…' / 'github - Googl').
        title = _truncate(cd, title, tf, CARD_W - 78 - 83)
        cd.text((78, 26), title, font=tf, fill=fg)
        if _text_w(cd, title, tf) < _full_w:
            # RECORDING2-D R1: real truncated titles FADE OUT over the
            # last ~28 real px before the close button ('Browser
            # auto…' in f015), they do not hard-cut. Blend the header
            # colour in with a rising alpha across the fade zone.
            _fx0 = 78 + (CARD_W - 78 - 83) - 28
            _lay = layer.load()
            for _dx in range(28):
                _t = ((_dx + 1) / 28) ** 1.5
                for _yy in range(14, 67):
                    _px = _lay[_fx0 + _dx, _yy]
                    _lay[_fx0 + _dx, _yy] = tuple(
                        int(frame[k] * _t + _px[k] * (1 - _t))
                        for k in range(3)) + (255,)
        _close_x(cd, 272, 40, half=8, color=(SEL_TXT if selected else (195, 198, 196, 255)))  # GLYPH-SWEEP: real X is 20x20 native in (195,198,196) on unselected cards (was half=10 in fg white, ink +21.6%)
        # thumbnail: inset 8 real px sides/bottom, below the 80 header
        thumb = _fit_thumb(Path(card["image"]), CARD_W - 16, 348)
        mask = Image.new("L", (CARD_W - 16, 348), 0)
        md = ImageDraw.Draw(mask)
        md.rectangle([0, 0, CARD_W - 16, 348 - THUMB_RADIUS], fill=255)
        md.rounded_rectangle([0, 348 - 2 * THUMB_RADIUS, CARD_W - 16, 348],
                             radius=THUMB_RADIUS, fill=255)
        layer.paste(thumb, (8, 80), mask)
        _aniso_paste(img, layer, (x0, y0), CARD_H)

    if incognito and not cards:
        # Audit 1.3: incognito empty state = hat + heading, sole page.
        # Regular cards must never be passed with incognito=True --
        # the two tab sets are strictly separate (functional tell).
        _draw_incognito_empty(d, 360, 420)

    _draw_nav_bar(d, img=img)
    return img


# ---- Wave2 additions: incognito + undo snackbar (audit 07) ----
def _draw_incognito_hat(d: ImageDraw.ImageDraw, cx: int, cy: int,
                        scale: float = 1.0, color=TXT) -> None:
    """Hat + glasses glyph (same construction as the menu icon)."""
    s = scale
    d.arc([cx - 52*s, cy - 40*s, cx + 52*s, cy + 28*s], start=180,
          end=360, fill=color, width=max(2, int(7*s)))
    d.line([cx - 64*s, cy - 6*s, cx + 64*s, cy - 6*s], fill=color,
           width=max(2, int(7*s)))
    d.ellipse([cx - 44*s, cy + 6*s, cx - 10*s, cy + 40*s], outline=color,
              width=max(2, int(5*s)))
    d.ellipse([cx + 10*s, cy + 6*s, cx + 44*s, cy + 40*s], outline=color,
              width=max(2, int(5*s)))


def _draw_incognito_empty(d: ImageDraw.ImageDraw, cx: int, cy: int) -> None:
    """Incognito switcher empty state (audit 1.3): 64dp hat = 112
    output px glyph, centred heading + body in secondary text."""
    _draw_incognito_hat(d, cx, cy, scale=1.6)
    hf = _font(False, 35)  # 20sp x 1.75
    s = "You've gone incognito"
    d.text((cx - _text_w(d, s, hf) // 2, cy + 90), s, font=hf, fill=TXT)


def _draw_incognito_toggle(d: ImageDraw.ImageDraw, x0: int, y0: int,
                           incognito: bool = False) -> None:
    """Switcher incognito pill toggle (audit 1.3), output px:
    h 32dp = 56, w ~96dp = 168, radius 28 (full round). NOT wired into
    the measured top bar (32,75)-(688,137) -- that bar was sampled
    from screenshot 224053 and has no toggle; the integrator must
    place this only if a reference frame shows the toggle."""
    d.rounded_rectangle([x0, y0, x0 + 168, y0 + 56], radius=28,
                        fill=PANEL)
    sel = (x0 + 84, x0 + 168) if incognito else (x0, x0 + 84)
    d.rounded_rectangle([sel[0], y0, sel[1], y0 + 56], radius=28,
                        fill=(95, 99, 104, 255) if incognito else TXT)
    glyph = (31, 31, 31, 255) if not incognito else TXT
    _draw_incognito_hat(d, x0 + 126, y0 + 28, scale=0.42, color=glyph)


def _draw_tab_closed_snackbar(d: ImageDraw.ImageDraw) -> None:
    """Undo snackbar (audit T7): bg #202124 -- on this dark theme that
    is PANEL-adjacent (46,46,46 is #2e2e2e, too light), so use the
    literal (32,33,36); 14sp = 25px text, radius 4dp = 7, margin
    8dp = 14, drawn above the nav bar. Call from the frame loop for
    ~5s after a close event; no such event kind exists yet."""
    d.rounded_rectangle([14, H - NAV_H - 98, W - 14, H - NAV_H - 14],
                        radius=7, fill=(32, 33, 36, 255))
    f = _font(False, 25)
    d.text((38, H - NAV_H - 70), "Tab closed", font=f, fill=TXT)
    uf = _font(True, 25)
    s = "Undo"
    d.text((W - 38 - _text_w(d, s, uf), H - NAV_H - 70), s, font=uf,
           fill=BLUE)


def build_incognito_ntp(time_str: str, speed: str = "31.3",
                        tab_count: int = 1) -> Image.Image:
    """Incognito NTP (audit 1.7) -- previously MISSING entirely: the
    only incognito in the code was a pill button on the regular NTP.
    Dark bg (this project's measured BG #131314, not generic
    #202124), centred column, NO logo / shortcuts / Discover.
    Sizes are audit dp x 1.75 output scale: hat circle 96dp = 168,
    hat 72dp = 126 glyph, heading 20sp = 35, body 14sp = 25/35 lh,
    link #8ab4f8 = BLUE."""
    img = Image.new("RGBA", (W, H), BG)
    d = ImageDraw.Draw(img)
    _draw_status_bar(d, time_str, speed, img=img)
    d.rectangle([0, STATUS_H, W, STATUS_H + ADDR_H], fill=BG)
    _home_icon(img, 47, STATUS_H + 47)
    _menu_dots(d, 668, STATUS_H + 36)
    cx = W // 2
    d.ellipse([cx - 84, 300, cx + 84, 468], fill=CARD_BG)
    _draw_incognito_hat(d, cx, 384, scale=1.8)
    hf = _font(False, 35)
    s = "You've gone incognito"
    d.text((cx - _text_w(d, s, hf) // 2, 516), s, font=hf, fill=TXT)
    bf = _font(False, 25)
    body = ["Pages you view in incognito tabs", "won't stick around in your browser",
            "history, cookie store, or search history."]
    y = 584
    for ln in body:
        d.text((cx - _text_w(d, ln, bf) // 2, y), ln, font=bf,
               fill=TXT_DIM)
        y += 35
    lf = _font(False, 25)
    s = "Learn more"
    d.text((cx - _text_w(d, s, lf) // 2, y + 12), s, font=lf, fill=BLUE)
    _draw_nav_bar(d, img=img)
    return img


# ---- touch ripple (LIGHT — pages are dark now) ----
def _ease_out(t: float) -> float:
    return 1.0 - (1.0 - t) ** 3


def _ease_android(t: float) -> float:
    """WAVE2-MENUS (same helper as code-behaviour wave): Android
    FastOutSlowIn = cubic-bezier(0.4, 0.0, 0.2, 1.0), sampled.
    Interim only — the full fix (06-menus.md §4.10) is to composite
    the menu layer with its own alpha and drop status/nav from it."""
    return t * t * (3 - 2 * t) * 0.35 + (1 - (1 - t) ** 3) * 0.65


def _fast_out_slow_in(t: float) -> float:
    """cubic-bezier(.4,0,.2,1) -- Material FastOutSlowIn (audit T6).
    Newton-solved x(u)=t, returns y(u). Monotonic, exact at 0/1."""
    if t <= 0.0:
        return 0.0
    if t >= 1.0:
        return 1.0
    u = t
    for _ in range(5):
        x = 3*(1-u)**2*u*0.4 + 3*(1-u)*u*u*0.2 + u**3
        dx = 3*(1-u)**2*0.4 + 6*(1-u)*u*(0.2-0.4) + 3*u*u*(1-0.2)
        u -= (x - t) / max(dx, 1e-6)
    return 3*(1-u)*u*u*1.0 + u**3


def _draw_ripple(layer: ImageDraw.ImageDraw, cx: float, cy: float,
                 radius: float, alpha: int, color=RIPPLE) -> None:
    """Phone touch circle: soft filled disc ONLY.
    INTEGRATION (behaviour, report 09): the old hard ring outline
    (alpha+60, width 4) is not an Android show-taps artefact -- real
    blob is a soft disc with no ring. Light grey, visible on dark pages."""
    if alpha <= 0 or radius <= 0:
        return
    layer.ellipse([cx - radius, cy - radius, cx + radius, cy + radius],
                  fill=color + (alpha,))


def _ripple_frame(events: list[dict], ft: float, layer: ImageDraw.ImageDraw,
                  switcher_cards: list[dict],
                  ripple_color=RIPPLE) -> None:
    """Draw every ripple active at frame time ft (seconds into the clip)."""
    for ev in events:
        kind = ev["kind"]
        if kind == "tap":
            dt = ft - ev["t"]
            if 0 <= dt < 0.32:  # INTEGRATION (behaviour): Android show-taps ~0.32s (was 0.6s)
                p = _ease_out(dt / 0.32)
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
                _draw_ripple(layer, cx, cy, 16 + 14 * p,
                             int(100 * (1 - p)), ripple_color)  # INTEGRATION (behaviour): 16->30px (was 18->60)
        elif kind == "key":
            # Fix 22 — a keypress on the drawn Gboard: the key lights up
            # (lighter fill for 0.25s) and a ripple blooms on it, exactly
            # like a finger tapping that key. Without this the keyboard
            # was a static picture and the typing was fake.
            dt = ft - ev["t"]
            if 0 <= dt < 0.35:
                p = _ease_out(dt / 0.35)
                cx, cy = ev["x"], ev["y"]
                w = ev.get("w", 64)
                h = ev.get("h", KEYBOARD_KEY_H)
                if ev.get("char") != "go":
                    layer.rounded_rectangle(
                        [cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2],
                        radius=8, fill=(95, 100, 105, int(90 * (1 - p))))
                else:
                    # WAVE2-KB (08-report §8.5): pressing 'go' showed NO
                    # state change on the button itself. Highlight in the
                    # button's own (current, ellipse) shape — if the go
                    # shape is ever redrawn per the README decision, this
                    # must switch to that shape with it.
                    layer.ellipse(
                        [cx - w / 2 + 6, cy - h / 2 + 6,
                         cx + w / 2 - 6, cy + h / 2 - 6],
                        fill=(255, 255, 255, int(70 * (1 - p))))
                # AUDIT-08: Gboard key-popup preview (default on): the
                # pressed character enlarged in a bubble above the key,
                # for the first ~0.18s. A highlight alone is not Gboard.
                ch = ev.get("char")
                if dt < 0.18 and ch and len(ch) == 1 and ch.isprintable():
                    pw, ph = w + 10, h + 16
                    layer.rounded_rectangle(
                        [cx - pw / 2, cy - h / 2 - ph - 4,
                         cx + pw / 2, cy - h / 2 - 4],
                        radius=10, fill=(95, 100, 105, 235))
                    _pf = _kb_font(False, 34)  # WAVE2-KB: Roboto popup glyph
                    layer.text((cx - _text_w(layer, ch, _pf) / 2,
                                cy - h / 2 - ph + 6), ch, font=_pf, fill=TXT)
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
            if 0 <= dt < 0.32:  # INTEGRATION (behaviour): Android show-taps ~0.32s (was 0.6s)
                p = _ease_out(dt / 0.32)
                if kind == "tabs_open":
                    cx, cy = ev["x"], ev["y"]
                else:
                    x0, y0, x1, y1 = card_rect(ev["card"])
                    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
                _draw_ripple(layer, cx, cy, 16 + 14 * p,
                             int(100 * (1 - p)), ripple_color)  # INTEGRATION (behaviour): 16->30px (was 18->60)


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
    # V3 (SMALL #36): webpage scrollbar — swipe events mark scrolling;
    # the thumb is visible while scrolling and fades ~1s after the
    # last swipe ends.
    _swipes = sorted([(e["t"], e["t"] + float(e.get("dur", 0.3)))
                      for e in events if e["kind"] == "swipe"])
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
        # Fix 22: pill text grows letter by letter from logged key events.
        # INTEGRATION (WAVE2-KB, 08-report section 4): delegate to the
        # token-stream version -- backspace POPS a character instead of
        # being joined in. No event-format change ('go' is a no-text
        # key in apply_key_char()).
        return suggest_query_from_events(events, ft)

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
                # INTEGRATION slide: FULL keyboard height 395px
                # (1202-807; KB wave2 -- the old 220px travel left the
                # bottom 175px popping in on frame 1), FastOutSlowIn
                # (behaviour wave -- ease-out cubic in KB copy replaced
                # by the exact cubic-bezier(.4,0,.2,1) helper already
                # in this file), UNQUANTISED (was //22*22 = 22px steps).
                # Durations keep Fix 22/KB 0.30s open / 0.25s close.
                KB_H = 395
                open_dy = int((1 - _fast_out_slow_in(min(1.0, (ft - a) / 0.30))) * KB_H) \
                    if ft - a < 0.30 else 0
                close_dy = int((1 - _fast_out_slow_in(min(1.0, (b - ft) / 0.25))) * KB_H) \
                    if b - ft < 0.25 else 0
                kb_dy = max(open_dy, close_dy)
                q = suggest_query(ft)
                # caret blink 530ms on/off (behaviour C4 / AUDIT-08),
                # phase from frame time; part of the cache key.
                caret_on = int(ft / 0.53) % 2 == 0
                skey = ("sug", clk, spd, q, kb_dy, caret_on)
                if skey not in screen_cache:
                    screen_cache[skey] = build_suggestions(
                        clk, spd, q, kb_dy, caret_on=caret_on)
                canvas = screen_cache[skey]
            elif menu is not None:
                a, b = menu
                # V3 (SMALL #46/#47, transitions T5/T6): the real menu
                # PANEL slides in from the right (~250ms ease-out,
                # left edge 296->196) while fading in — the page
                # underneath does NOT move, dim or cross-fade (no
                # scrim) — and closes in <=100ms (quick fade, minimal
                # slide). The old whole-frame blend cross-faded the
                # clock/nav too. Scrollbar thumb: visible on open,
                # fading ~0.5s after (REC2-R2).
                _open_p = _fast_out_slow_in(min(1.0, (ft - a) / 0.25))
                _close_p = min(1.0, (b - ft) / 0.10) if b - ft < 0.10 else 1.0
                _dx = int((1 - _open_p) * 100 + (1 - _close_p) * 20)
                _alpha = min(_open_p, _close_p)
                _sb = 1.0 if ft - a < 0.6 else max(0.0, 1.0 - (ft - a - 0.6) / 0.5)
                _sbq = round(_sb * 20) / 20
                skey = ("menu", clk, spd, _dx, round(_alpha, 3), _sbq)
                if skey not in screen_cache:
                    _layer = build_menu(clk, spd, scrollbar=_sbq)
                    if _dx:
                        _shifted = Image.new("RGBA", (W, H), (0, 0, 0, 0))
                        _shifted.alpha_composite(_layer, (_dx, 0))
                        _layer = _shifted
                    if _alpha < 1.0:
                        _la = _layer.getchannel("A").point(
                            lambda v, k=_alpha: int(v * k))
                        _layer.putalpha(_la)
                    screen_cache[skey] = _layer
                canvas = Image.alpha_composite(canvas.convert("RGBA"),
                                               screen_cache[skey])
            elif switcher_win and switcher_win[0] <= ft < switcher_win[1]:
                a, b = switcher_win
                skey = ("switcher", clk, spd)
                if skey not in screen_cache:
                    screen_cache[skey] = build_tab_switcher(cards, clk, spd)
                # RECORDING2-D R1: the whole-frame 250ms crossfade is
                # WRONG vs the real recording (f015 area, 10fps
                # extraction 13.9-14.2s): the card grid is at final
                # geometry and FULLY OPAQUE from the first switcher
                # frame; only the CHROME morphs — webpage toolbar
                # crossfades into the switcher top bar + search pill
                # over ~0.35s — and the selected card's header/frame
                # fades in over its (already visible) thumbnail over
                # ~0.2s. Exit is the same morph reversed (~0.3s).
                _sw = screen_cache[skey].convert("RGBA")
                _base = canvas.convert("RGBA")
                _enter = _fast_out_slow_in((ft - a) / 0.35)
                _exit = _fast_out_slow_in((b - ft) / 0.30)
                _m = min(_enter, _exit)
                if _m >= 1.0:
                    canvas = _sw
                else:
                    _out = _sw.copy()
                    # cards region (y >= SWITCHER_ROW0_Y): opaque at
                    # once, except the selected card's header band,
                    # which blends from the page over 0.2s enter.
                    _sel = next((i for i, c in enumerate(cards)
                                 if c.get("selected")), None)
                    if _sel is not None and (ft - a) < 0.20:
                        _sx0, _sy0, _sx1, _sy1 = card_rect(_sel)
                        _ha = _fast_out_slow_in((ft - a) / 0.20)
                        _band = Image.blend(
                            _base.crop((_sx0, _sy0, _sx1, _sy0 + 62)),
                            _sw.crop((_sx0, _sy0, _sx1, _sy0 + 62)), _ha)
                        _out.paste(_band, (_sx0, _sy0))
                    # chrome region (status + top bar + search pill):
                    # eased morph over the full enter/exit duration.
                    _chrome = Image.blend(
                        _base.crop((0, 0, _sw.width, SWITCHER_ROW0_Y)),
                        _sw.crop((0, 0, _sw.width, SWITCHER_ROW0_Y)), _m)
                    _out.paste(_chrome, (0, 0))
                    canvas = _out
            # V3 webpage scrollbar thumb (SMALL #36): colour
            # (79,80,83) #4F5053, x712-719, ~206 native px tall.
            # Visible only in the webpage state (no full-screen
            # window), while a swipe is running and for ~1s after.
            if ntp is None and sug is None and menu is None and not (
                    switcher_win and switcher_win[0] <= ft < switcher_win[1]):
                _sb_alpha = 0.0
                _n_swipes = 0
                for _s0, _s1 in _swipes:
                    if _s0 <= ft:
                        _n_swipes += 1
                    if _s0 <= ft <= _s1:
                        _sb_alpha = 1.0
                    elif _s1 < ft <= _s1 + 1.0:
                        _sb_alpha = max(_sb_alpha, 1.0 - (ft - _s1))
                if _sb_alpha > 0:
                    _thumb_h = 161  # 206 native x 0.7805
                    _thumb_top = min(265 + 90 * max(0, _n_swipes - 1),
                                     H - NAV_H - _thumb_h)
                    _sb_img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
                    ImageDraw.Draw(_sb_img).rounded_rectangle(
                        [712, _thumb_top, 719, _thumb_top + _thumb_h],
                        radius=3,
                        fill=(79, 80, 83, int(255 * _sb_alpha)))
                    canvas = Image.alpha_composite(
                        canvas.convert("RGBA"), _sb_img)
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
