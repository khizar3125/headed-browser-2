"""Gboard panels measured from Khizar's real recording (2026-12-02).

New builders for states the earlier screenshots never showed:
  * the Gboard accessory toolbar in its CORRECT geometry (drop-in
    painter, output 720x1280 coords) — icon centres native x =
    45/151/255/359/463/567, mic circle centre 673, all on cy native
    1077 (output y0+33, NOT y0+40 as final-v2 drew it);
  * build_gboard_menu()  — Theme/Resize/Floating/One-handed/
    Text editing/Share Gboard panel (frame f007);
  * build_clipboard()    — Clipboard popup (video frame ~3.5 s).

Panels are drawn at NATIVE 720x1640 (the real frame size) and
squashed to 720x1280 output (y * 0.7805), exactly how the real
frames map to the project's output — circles stay correct.
All values below are measured; see REPORT.md for the tables.
Nothing here touches final-v2/.
"""
from __future__ import annotations

import math
import os
from PIL import Image, ImageDraw, ImageFont

W, H_OUT = 720, 1280
HN = 1640                      # native frame height
SY = H_OUT / HN                # 0.78049
KB_TOP_N = 1034                # native y where the Gboard panel starts
NAV_TOP_N = 1559               # native y where the nav bar starts

KB_BG = (41, 46, 51, 255)      # #292e33 panel background
KEY = (72, 76, 79, 255)        # #484c4f key / mic-circle fill
BTN = (71, 75, 79, 255)        # #474b4f Gboard-menu button fill
CARD = (103, 107, 111, 255)    # #676b6f clipboard card fill
GLYPH = (168, 169, 172, 255)   # toolbar glyph grey (sampled mean)
TXT = (227, 227, 227, 255)     # #e3e3e3
DIM = (105, 108, 112, 255)     # GIF (disabled) + pressed pill is #686c70
PRESSED = (104, 108, 112, 255)
X_CIRCLE = (54, 59, 65, 255)   # #363b41 circle behind the menu X

_FONT_DIR = os.path.expanduser("~/workspace/headed-browser-2-local/fonts")
_FALLBACK = "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf"
_FALLBACK_B = "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf"


def _font(bold: bool, size: int) -> ImageFont.FreeTypeFont:
    name = "Roboto-Bold.ttf" if bold else "Roboto-Regular.ttf"
    p = os.path.join(_FONT_DIR, name)
    if os.path.exists(p):
        return ImageFont.truetype(p, size)
    return ImageFont.truetype(_FALLBACK_B if bold else _FALLBACK, size)


def _tw(d: ImageDraw.ImageDraw, s: str, f) -> int:
    return int(d.textlength(s, font=f))


# ---------------------------------------------------------------- toolbar
# Native geometry (frame f003): centres x = 45,151,255,359,463,567,
# mic 673; cy = 1077.  Icon ink boxes are in REPORT.md.
def _toolbar_native(d: ImageDraw.ImageDraw, first: str = "grid",
                    pressed: str | None = None) -> None:
    cy = 1077
    centres = {"grid": 45, "sticker": 151, "gif": 255, "clipboard": 359,
               "emoji": 463, "gear": 567}
    if pressed in centres:  # pill native x c-45..c+46, y 1046..1109
        cx = centres[pressed]
        d.rounded_rectangle([cx - 45, 1046, cx + 46, 1109], radius=31,
                            fill=PRESSED)
    if first == "x":
        d.ellipse([7, 1039, 83, 1115], fill=X_CIRCLE)  # Ø76 measured
        d.line([32, 1064, 59, 1091], fill=TXT, width=5)
        d.line([59, 1064, 32, 1091], fill=TXT, width=5)
    else:
        # grid: 4 rounded squares 17x17 at x 27/48, y 1059/1080
        # GLYPH-SWEEP: PIL coords are inclusive — gx+17 drew 18x18 px
        # (ink +22% vs the real 17x17 ink [27,1059,43,1075] n261).
        for gx in (27, 48):
            for gy in (1059, 1080):
                d.rounded_rectangle([gx, gy, gx + 16, gy + 16], radius=4,
                                    fill=GLYPH)
    # sticker: outline square x136..168, y1062..1093, folded corner + face
    d.rounded_rectangle([136, 1062, 168, 1093], radius=5, outline=GLYPH,
                        width=3)
    d.polygon([(168, 1062), (168, 1074), (156, 1062)], fill=GLYPH)
    d.ellipse([145, 1073, 149, 1077], fill=GLYPH)
    d.ellipse([155, 1073, 159, 1077], fill=GLYPH)
    d.arc([144, 1072, 160, 1086], start=20, end=160, fill=GLYPH, width=2)
    # GIF: dim bold text, ink x234..276, y1069..1086
    f = _font(True, 25)
    d.text((255 - _tw(d, "GIF", f) // 2, cy - 13), "GIF", font=f, fill=DIM)
    # clipboard: board x343..376, y1058..1094 + clip tab + 3 lines
    d.rounded_rectangle([345, 1062, 373, 1094], radius=4, outline=GLYPH,
                        width=3)
    d.rounded_rectangle([353, 1058, 365, 1066], radius=2, outline=GLYPH,
                        width=3)
    for ly in (1072, 1079, 1086):
        d.line([351, ly, 367, ly], fill=GLYPH, width=2)
    # emoji: circle outline Ø36 centre (463,1077)
    d.ellipse([445, 1059, 481, 1095], outline=GLYPH, width=3)
    d.ellipse([455, 1071, 459, 1075], fill=GLYPH)
    d.ellipse([467, 1071, 471, 1075], fill=GLYPH)
    d.arc([454, 1070, 472, 1088], start=20, end=160, fill=GLYPH, width=3)
    # gear: toothed cog centre (567,1077), outer Ø ~36
    for a in range(0, 360, 45):
        r = math.radians(a)
        tx, ty = 567 + 17 * math.cos(r), cy + 17 * math.sin(r)
        d.rectangle([tx - 3, ty - 3, tx + 3, ty + 3], fill=GLYPH)
    d.ellipse([567 - 13, cy - 13, 567 + 13, cy + 13], outline=GLYPH,
              width=5)
    # mic: FILLED circle Ø68 centre (673,1077), fill #484c4f, white mic
    d.ellipse([639, 1043, 707, 1111], fill=KEY)
    d.rounded_rectangle([666, 1058, 680, 1084], radius=7,
                        fill=(255, 255, 255, 255))
    d.arc([660, 1070, 686, 1096], start=0, end=180,
          fill=(255, 255, 255, 255), width=3)
    d.line([673, 1092, 673, 1100], fill=(255, 255, 255, 255), width=3)
    d.line([666, 1100, 680, 1100], fill=(255, 255, 255, 255), width=3)


def draw_gboard_toolbar(img: Image.Image, y0: int = 807,
                        pressed: str | None = None) -> Image.Image:
    """Drop-in corrected toolbar for _draw_keyboard (output coords).

    Draws the native 720x104 strip and squashes it into the
    y0..y0+81 band, then pastes it over whatever toolbar was drawn.
    """
    strip = Image.new("RGB", (W, KB_TOP_N and 104), KB_BG[:3])
    # native strip spans y 1034..1138; draw shifted by -1034
    big = Image.new("RGB", (W, HN), KB_BG[:3])
    _toolbar_native(ImageDraw.Draw(big), pressed=pressed)
    strip = big.crop((0, KB_TOP_N, W, KB_TOP_N + 104)).resize((W, 81))
    img.paste(strip, (0, y0))
    return img


# ---------------------------------------------------------------- panels
def _panel_frame(base: Image.Image | None) -> Image.Image:
    if base is not None:
        img = base.convert("RGB").copy()
        if img.size != (W, HN):
            img = img.resize((W, HN))
    else:
        img = Image.new("RGB", (W, HN), (26, 26, 26))
    d = ImageDraw.Draw(img)
    d.rectangle([0, KB_TOP_N, W, NAV_TOP_N], fill=KB_BG[:3])
    d.rectangle([0, NAV_TOP_N, W, HN], fill=KB_BG[:3])
    return img


def _squash(img: Image.Image) -> Image.Image:
    return img.resize((W, H_OUT))


def build_gboard_menu(base: Image.Image | None = None,
                      native: bool = False) -> Image.Image:
    """Gboard menu state (f007): X toolbar + 6 feature buttons."""
    img = _panel_frame(base)
    d = ImageDraw.Draw(img)
    _toolbar_native(d, first="x")
    labels = [("Theme", True), ("Resize", False), ("Floating", False),
              ("One-handed", False), ("Text edit..", True),
              ("Share Gboard", False)]
    bands = [(1162, 1248), (1265, 1351), (1368, 1454)]
    segs = [(48, 345), (374, 671)]  # measured at band centre row
    f = _font(False, 34)
    for i, (lab, chev) in enumerate(labels):
        x0, x1 = segs[i % 2]
        y0, y1 = bands[i // 2]
        d.rounded_rectangle([x0, y0, x1, y1], radius=43, fill=BTN)
        _menu_icon(d, i, x0 + 30, (y0 + y1) // 2)
        # measured label starts: left col x161, right col x461
        d.text((161 if i % 2 == 0 else 461, (y0 + y1) // 2 - 17), lab,
               font=f, fill=TXT)
        if chev:
            cx = x0 + 238
            d.line([cx, (y0 + y1) // 2 - 10, cx + 9, (y0 + y1) // 2],
                   fill=TXT, width=4)
            d.line([cx + 9, (y0 + y1) // 2, cx, (y0 + y1) // 2 + 10],
                   fill=TXT, width=4)
    # page dots: two dots, centres (350,1503) and (369,1503), Ø ~11
    d.ellipse([344, 1497, 355, 1508], fill=(210, 210, 210, 255))
    d.ellipse([363, 1497, 374, 1508], fill=(120, 120, 120, 255))
    # pencil edit pill: outline x496..676, y1468..1538
    d.rounded_rectangle([496, 1468, 676, 1538], radius=35,
                        outline=(190, 190, 190, 255), width=3)
    # pencil glyph, diagonal, centred (586,1503)
    d.line([568, 1521, 596, 1493], fill=(230, 230, 230, 255), width=7)
    d.polygon([(563, 1526), (566, 1514), (574, 1522)], fill=(230, 230, 230, 255))
    d.line([600, 1489, 608, 1497], fill=(230, 230, 230, 255), width=5)
    return img if native else _squash(img)


def _menu_icon(d: ImageDraw.ImageDraw, i: int, x: int, cy: int) -> None:
    """Simple primitive icons, ink box ~x..x+48, cy-24..cy+24 native."""
    c = GLYPH
    if i == 0:      # Theme: palette
        d.ellipse([x, cy - 24, x + 48, cy + 24], outline=c, width=4)
        for dx, dy in ((12, -10), (28, -12), (10, 8), (30, 6)):
            d.ellipse([x + dx, cy + dy, x + dx + 7, cy + dy + 7], fill=c)
    elif i == 1:    # Resize: corner brackets
        for sx, sy in ((0, 0), (1, 0), (0, 1), (1, 1)):
            bx, by = x + sx * 32, cy - 24 + sy * 32
            d.line([bx, by, bx + (16 if sx == 0 else -16), by], fill=c,
                   width=4)
            d.line([bx, by, bx, by + (16 if sy == 0 else -16)], fill=c,
                   width=4)
    elif i == 2:    # Floating: keyboard + lift arrow
        d.rounded_rectangle([x, cy - 16, x + 48, cy + 16], radius=5,
                            outline=c, width=4)
        for r in range(2):
            for k in range(4):
                d.rectangle([x + 7 + k * 10, cy - 8 + r * 12,
                             x + 12 + k * 10, cy - 3 + r * 12], fill=c)
    elif i == 3:    # One-handed: phone + arrow
        d.rounded_rectangle([x + 8, cy - 24, x + 40, cy + 24], radius=6,
                            outline=c, width=4)
        d.polygon([(x + 44, cy), (x + 34, cy - 8), (x + 34, cy + 8)],
                  fill=c)
    elif i == 4:    # Text editing: I-beam with side triangles
        d.line([x + 24, cy - 22, x + 24, cy + 22], fill=c, width=5)
        d.line([x + 14, cy - 22, x + 34, cy - 22], fill=c, width=5)
        d.line([x + 14, cy + 22, x + 34, cy + 22], fill=c, width=5)
        d.polygon([(x + 2, cy), (x + 12, cy - 9), (x + 12, cy + 9)], fill=c)
        d.polygon([(x + 46, cy), (x + 36, cy - 9), (x + 36, cy + 9)],
                  fill=c)
    else:           # Share Gboard: 3 nodes
        for nx, ny in ((40, -16), (40, 16), (6, 0)):
            d.ellipse([x + nx - 8, cy + ny - 8, x + nx + 8, cy + ny + 8],
                      outline=c, width=4)
        d.line([x + 13, cy - 3, x + 33, cy - 13], fill=c, width=3)
        d.line([x + 13, cy + 3, x + 33, cy + 13], fill=c, width=3)


def build_clipboard(clips: dict | None = None,
                    base: Image.Image | None = None,
                    native: bool = False) -> Image.Image:
    """Clipboard popup (video ~3.5 s). Header circles Ø60 native at
    centres (45,1077) back, (573,1077) toggle, (673,1077) pencil;
    cards #676b6f x13..350 / 369..706, row1 y1173..1301,
    row2 y1318..1526."""
    clips = clips or {
        "num1": "715695", "num2": "467972",
        "text1": ["Work on this repo: https:",
                  "//github.com/khizar3125",
                  "/headed-browser-2", "",
                  "Your job: make the mobile..."],
        "text2": ["https://github.com",
                  "/khizar3125/headed",
                  "-browser-2"],
    }
    img = _panel_frame(base)
    d = ImageDraw.Draw(img)
    cy = 1077
    for cx in (45, 573, 673):  # Ø68 measured (row 1077 fill x12..79)
        d.ellipse([cx - 34, cy - 34, cx + 34, cy + 34], fill=KEY)
    # back arrow (white)
    d.line([61, cy, 34, cy], fill=(255, 255, 255, 255), width=5)
    d.line([34, cy, 45, cy - 11], fill=(255, 255, 255, 255), width=5)
    d.line([34, cy, 45, cy + 11], fill=(255, 255, 255, 255), width=5)
    # toggle glyph in middle circle
    d.rounded_rectangle([556, cy - 11, 590, cy + 11], radius=11,
                        outline=(255, 255, 255, 255), width=3)
    d.ellipse([560, cy - 7, 574, cy + 7], fill=(255, 255, 255, 255))
    # pencil in right circle
    d.line([662, cy + 12, 682, cy - 12], fill=(255, 255, 255, 255),
           width=5)
    d.polygon([(659, cy + 15), (661, cy + 6), (668, cy + 13)],
              fill=(255, 255, 255, 255))
    fh = _font(False, 38)
    d.text((105, cy - 19), "Clipboard", font=fh, fill=TXT)
    fr = _font(False, 24)
    d.text((19, 1140), "Recent", font=fr, fill=(154, 160, 166, 255))
    cards = [(13, 1173, 350, 1301), (369, 1173, 706, 1301),
             (13, 1318, 350, 1526), (369, 1318, 706, 1526)]
    for (x0, y0, x1, y1) in cards:
        d.rounded_rectangle([x0, y0, x1, y1], radius=16, fill=CARD)
    fn = _font(False, 30)
    for (x0, y0, x1, y1), num in zip(cards[:2], (clips["num1"],
                                                 clips["num2"])):
        # phone glyph (primitive handset arc) + number below
        d.arc([x0 + 25, y0 + 30, x0 + 49, y0 + 54], start=90, end=270,
              fill=(255, 255, 255, 255), width=5)
        d.text((x0 + 25, y0 + 68), num, font=fn,
               fill=(255, 255, 255, 255))
    ft = _font(False, 26)
    for k, (x0, y0, x1, y1) in enumerate(cards[2:]):
        lines = clips["text1"] if k == 0 else clips["text2"]
        if k == 1:  # link glyph above the URL text
            d.ellipse([x0 + 25, y0 + 28, x0 + 41, y0 + 44],
                      outline=(255, 255, 255, 255), width=3)
            d.ellipse([x0 + 37, y0 + 28, x0 + 53, y0 + 44],
                      outline=(255, 255, 255, 255), width=3)
        ty = y0 + (62 if k == 1 else 24)
        for ln in lines:
            if ln:
                d.text((x0 + 25, ty), ln, font=ft,
                       fill=(232, 234, 237, 255))
            ty += 40
    return img if native else _squash(img)
