"""GLYPH FIX — menu glyphs traced DIRECTLY from the real frames.

Drop-in glyph module for the menu layer in
``mobile_overlay_menu_direct.py``.  It replaces five glyphs whose
shape family / stroke weight was wrong in the direct round (see
../direct/DIRECT_menu.md §3 residuals):

  list glyphs (colour #c4c7c5 = ``color``):
    draw_group(img, cx, cy, color)
    draw_trash(img, cx, cy, color)
    draw_incognito(img, cx, cy, color)

  top-row glyphs (colour #e3e3e3 = ``color``):
    draw_star(img, cx, cy, color)
    draw_refresh(img, cx, cy, color)

  plus drop-in dispatchers:
    glyph(img, kind, cx, cy, color)     — group / trash / incognito
    top_icon(img, kind, cx, cy, color)  — star / refresh

All five take the layer *image* (the ``_top_icon(img, ...)`` style
of the menu layer) because of how they are built — see below; a
one-line adapter in ``_paste_icon`` (pass the tile image instead of
its Draw) is all the list glyphs need.

``(cx, cy)`` is the glyph's BOUNDING-BOX CENTRE in native 720x1640
px.  Measured bboxes in Screenshot_20261201-224059.png:

  group     centre (252.5, 458.5)  bbox x234-271  y440-477 (38x38)
  trash     centre (251.5, 673.5)  bbox x236-267  y656-691 (32x36)
  incognito centre (251.5, 362.5)  bbox x234-269  y346-379 (36x34)
  star      centre (451.5, 155.0)  bbox x433-470  y137-173 (38x37)
  refresh   centre (643.5, 155.5)  bbox x628-659  y140-171 (32x32)

HOW THEY ARE DRAWN (and why) — every glyph is a FILLED PATH WITH
HOLES, exactly like the Android vector icons they trace:

  1. The shape is drawn as a filled alpha mask on a small tile,
     in INTEGER local coordinates anchored at the measured bbox
     (no tile rescaling, no fractional placement — both washed
     exact colour out of the old glyphs).
  2. The tile is composited with an Android-like ~1px AA ramp.
     This is load-bearing: under the menu layer's y*0.7805
     LANCZOS downscale, PIL's hard 0px edges keep only ~27-30%
     of their native exact-colour px at output scale, while the
     real glyphs keep ~44-62%.  No single ramp works for all
     five glyphs (all variants measured — see GLYPH_FIX.md), so
     each glyph uses the mode that matches its family:

       mode "aa"   (group, incognito, star): the tile's ALPHA
                   is blurred (r=0.6) and then level-adjusted
                   (0.30->0, 0.70->1) before compositing.  The
                   levels step is essential: a plain alpha blur
                   erodes a 4px band's alpha to ~0.9 everywhere,
                   the composited colour lands ~10 counts off
                   the exact colour, and the counts collapse;
                   the curve restores band interiors to full
                   alpha while keeping a 1px ramp.
       mode "blur" (refresh): hard tile composited, then a
                   local crop of the layer is blurred (r=0.55).
                   The refresh ring is a thin curved band; it
                   is the one glyph where image blur beats
                   alpha AA (155 vs 113 output exact px).
       mode "hard" (trash): no ramp at all.  The bin is pure
                   axis-aligned rectangles; its hard render is
                   already exact-optimal (native exact 600 =
                   real 600) and any blur only destroys pixels.

SHAPES (measured by row/column run scans of 224059 / 224104):

  group — Chrome's tab-group glyph: THREE 16x16 squares, stroke 4,
    hole 8x8, cell pitch 20 (top-left / bottom-left / bottom-
    right), and a DIAMOND (vertices +-10.5) at the top-right cell.
    (Repo glyph: four small rounded squares, stroke 3.)
  trash — Material delete, thick-walled: lid 32x4, handle 12x2,
    side walls 4 thick, bottom 4 with 1-2px corner taper, TWO
    interior bars 4 wide x 18 tall.  (Repo: thin rectangle
    outline, no bars.)
  incognito — fedora: TRAPEZOID crown (top x246-257 @y347, sides
    sloping out to x240/263 @y360), brim 36x3 @y361-363, two ring
    glasses (outer 13x14, stroke ~3.5) joined by a 3-tall bridge
    at ring-centre height y371-373.  (Repo: dome arc + ellipse
    outlines.)
  star — Material star path (viewBox points, legs elongated:
    tips at (+-19.2,-4.3) and (+-11.9,+18.3) relative — NOT a
    regular star), filled, with the inner star cut out by a true
    edge-offset inset (t=4.3), matching the measured hole.
  refresh — filled RING SEGMENT (outer r15.5, inner r10.5, gap
    wedge 302deg->33deg) + arrowhead: 4-wide vertical leg
    (x656-659, y140-153), 4-tall horizontal leg (x646-659,
    y150-153) and the measured trapezoid web between them.
    (Repo/direct: a 4-5px arc stroke + bare triangle.)
"""
from __future__ import annotations

import math

from PIL import Image, ImageDraw, ImageFilter

# Rasterisation modes per glyph (see module docstring, point 2).
# All values tuned in verify_glyphs.py against the real frames.
AA_R = 0.6    # alpha blur radius for mode "aa"
AA_LO = 0.30  # levels curve: alpha <= AA_LO -> 0
AA_HI = 0.70  #               alpha >= AA_HI -> 1
_AA_LUT = [0 if i / 255 <= AA_LO else
           255 if i / 255 >= AA_HI else
           int((i / 255 - AA_LO) / (AA_HI - AA_LO) * 255)
           for i in range(256)]
REFRESH_BLUR = 0.55  # image-crop blur radius for mode "blur"
_M = 12  # tile margin around the bbox, native px


def _inset_polygon(pts, t):
    """Offset a simple polygon inward by t: offset each edge toward
    the centroid and intersect consecutive offset edges."""
    n = len(pts)
    area = sum(pts[i][0] * pts[(i + 1) % n][1]
               - pts[(i + 1) % n][0] * pts[i][1] for i in range(n)) / 2
    s = 1 if area > 0 else -1
    cxm = sum(p[0] for p in pts) / n
    cym = sum(p[1] for p in pts) / n
    lines = []
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        ex, ey = x2 - x1, y2 - y1
        ln = math.hypot(ex, ey)
        ex, ey = ex / ln, ey / ln
        nx, ny = ey * s, -ex * s
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2
        if (cxm - mx) * nx + (cym - my) * ny < 0:
            nx, ny = -nx, -ny
        lines.append(((x1 + nx * t, y1 + ny * t), (ex, ey)))
    out = []
    for i in range(n):
        (p1, d1), (p2, d2) = lines[i - 1], lines[i]
        den = d1[0] * d2[1] - d1[1] * d2[0]
        if abs(den) < 1e-9:
            out.append(p2)
            continue
        tt = ((p2[0] - p1[0]) * d2[1] - (p2[1] - p1[1]) * d2[0]) / den
        out.append((p1[0] + tt * d1[0], p1[1] + tt * d1[1]))
    return out


def _render(img, cx, cy, span, draw_mask, color, mode="aa",
            blur=REFRESH_BLUR):
    """Build the glyph tile for a glyph whose bbox span is
    ``span`` = (max-min) in x/y, centred at (cx, cy); ``draw_mask``
    receives (ImageDraw, M) and draws the filled shape in integer
    local coords whose (0,0) is the bbox min.  ``mode`` selects
    the AA ramp (module docstring, point 2): "aa" alpha blur +
    levels, "blur" image-crop blur, "hard" none."""
    sw, sh = span
    w, h = sw + 1 + 2 * _M, sh + 1 + 2 * _M
    mask = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(mask)
    draw_mask(d, _M)
    if mode == "aa":
        mask = mask.filter(ImageFilter.GaussianBlur(AA_R))
        mask = mask.point(_AA_LUT)
    tile = Image.new("RGBA", (w, h), tuple(color[:3]) + (255,))
    tile.putalpha(mask)
    x0 = round(cx - sw / 2 - _M)
    y0 = round(cy - sh / 2 - _M)
    img.alpha_composite(tile, (x0, y0))
    if mode == "blur":
        # AA ramp on the composited image: blur a crop around
        # the glyph and paste it back.  The glyph sits >= _M-3
        # px inside the crop, so nothing else in the crop is
        # non-flat.
        box = (max(0, x0 - 3), max(0, y0 - 3),
               min(img.width, x0 + w + 3), min(img.height, y0 + h + 3))
        crop = img.crop(box).filter(ImageFilter.GaussianBlur(blur))
        img.paste(crop, (box[0], box[1]))


# ------------------------------------------------------------------
# list glyphs
# ------------------------------------------------------------------

def draw_group(img, cx, cy, color):
    """Tab-group: 3 squares 16x16 / stroke 4 / pitch 20 + diamond
    r10.5 at the top-right cell.  Local coords: bbox min (234,440)
    in the reference frame."""
    def fn(d, m):
        for bx, by in ((0, 2), (0, 22), (20, 22)):       # squares
            d.rectangle([m + bx, m + by, m + bx + 15, m + by + 15],
                        fill=255)
            d.rectangle([m + bx + 4, m + by + 4, m + bx + 11,
                         m + by + 11], fill=0)           # 8x8 hole
        dcx, dcy = m + 26.5, m + 10.5                    # diamond
        outer = [(dcx, dcy - 10.5), (dcx + 10.5, dcy),
                 (dcx, dcy + 10.5), (dcx - 10.5, dcy)]
        d.polygon(outer, fill=255)
        # inset of a diamond = smaller diamond, r' = r - t*sqrt(2)
        r2 = 10.5 - 4.56 * math.sqrt(2)
        d.polygon([(dcx, dcy - r2), (dcx + r2, dcy),
                   (dcx, dcy + r2), (dcx - r2, dcy)], fill=0)
    _render(img, cx, cy, (37, 37), fn, color, mode="aa")


def draw_trash(img, cx, cy, color):
    """Delete bin.  Local coords: bbox min (236,656)."""
    def fn(d, m):
        for x0, y0, x1, y1 in (
                (10, 0, 21, 1),      # handle 12x2
                (0, 2, 31, 5),       # lid 32x4
                (2, 6, 5, 33),       # left wall (bottom incl.)
                (26, 6, 29, 33),     # right wall
                (2, 32, 29, 33),     # bottom 4 (rows 32-35 w/ taper)
                (3, 34, 28, 34),     # taper
                (4, 35, 27, 35),     # taper
                (10, 10, 13, 27),    # interior bar L 4x18
                (18, 10, 21, 27)):   # interior bar R 4x18
            d.rectangle([m + x0, m + y0, m + x1, m + y1], fill=255)
    _render(img, cx, cy, (31, 35), fn, color, mode="hard")


def draw_incognito(img, cx, cy, color):
    """Incognito: trapezoid crown + brim + ring glasses + bridge.
    Local coords: bbox min (234,346)."""
    def fn(d, m):
        crown = [(m + 12, m + 0), (m + 23, m + 0),
                 (m + 29, m + 14), (m + 6, m + 14)]
        d.polygon(crown, fill=255)
        d.polygon(_inset_polygon(crown, 4.2), fill=0)
        d.rectangle([m + 0, m + 15, m + 35, m + 17], fill=255)  # brim
        for gx in (m + 2, m + 21):                              # glasses
            d.ellipse([gx, m + 20, gx + 12, m + 33], fill=255)
            d.ellipse([gx + 3, m + 23, gx + 9, m + 30], fill=0)
        d.rectangle([m + 15, m + 25, m + 20, m + 27], fill=255)  # bridge
    _render(img, cx, cy, (35, 33), fn, color, mode="aa")


# ------------------------------------------------------------------
# top-row glyphs
# ------------------------------------------------------------------

# Material star path (24 viewBox), recentred, x scaled 0.97*1.92,
# y scaled 1.92 — measured tips: top (0,-18.2), sides (+-19.2,-4.3)
# (x squashed to fit the measured 433-470 bbox), legs (+-11.9,+18.3),
# bottom inner vertex (0,+12).
_STAR = [(0, -18.2), (5.9, -6.2), (19.2, -4.3), (9.6, 5.1),
         (11.9, 18.3), (0, 12.0), (-11.9, 18.3), (-9.6, 5.1),
         (-19.2, -4.3), (-5.9, -6.2)]
_STAR_SX = 0.96
_STAR_SY = 0.985
STAR_INSET = 4.3
REFRESH_R_IN = 10.5


def draw_star(img, cx, cy, color):
    """Material star, filled, inner star cut by edge-offset inset
    t=4.3.  Local coords: bbox min (433,137)."""
    def fn(d, m):
        ox, oy = m + 18.5, m + 18.0
        outer = [(ox + dx * _STAR_SX, oy + dy * _STAR_SY)
                 for dx, dy in _STAR]
        d.polygon(outer, fill=255)
        d.polygon(_inset_polygon(outer, STAR_INSET), fill=0)
    _render(img, cx, cy, (37, 36), fn, color, mode="aa")


def draw_refresh(img, cx, cy, color):
    """Refresh: filled ring segment (r_out 15.5, r_in 10.5, gap
    wedge 302deg->33deg) + arrowhead.  Local coords: bbox min
    (628,140); centre at local (15.5,15.5)."""
    def fn(d, m):
        ox, oy = m + 15.5, m + 15.5
        d.ellipse([ox - 15.5, oy - 15.5, ox + 15.5, oy + 15.5],
                  fill=255)
        d.ellipse([ox - REFRESH_R_IN, oy - REFRESH_R_IN,
                   ox + REFRESH_R_IN, oy + REFRESH_R_IN], fill=0)
        p1 = (ox + 20 * math.cos(math.radians(302)),
              oy + 20 * math.sin(math.radians(302)))
        p2 = (ox + 20 * math.cos(math.radians(33)),
              oy + 20 * math.sin(math.radians(33)))
        d.polygon([(ox, oy), p1, p2], fill=0)            # gap wedge
        # arrowhead: L legs (4 thick) + measured trapezoid web.
        # Real bright runs: vbar x656-659 y140-153, hbar
        # x646-659 y150-153, and between them a filled trapezoid
        # whose hypotenuse steps +1px/row from (650,145) to
        # (655,150) — i.e. local (6.5,-10.5),(15.5,-10.5),
        # (15.5,-5.5),(11.5,-5.5).  (A full triangle and a
        # long diagonal web were both tried; both are visibly
        # wrong against the real frame.)
        d.polygon([(ox + 2.5, oy - 2.5), (ox + 15.5, oy - 2.5),
                   (ox + 15.5, oy - 15.5), (ox + 12.5, oy - 15.5),
                   (ox + 12.5, oy - 5.5), (ox + 2.5, oy - 5.5)],
                  fill=255)
        d.polygon([(ox + 6.5, oy - 10.5), (ox + 15.5, oy - 10.5),
                   (ox + 15.5, oy - 5.5), (ox + 11.5, oy - 5.5)],
                  fill=255)
    _render(img, cx, cy, (31, 31), fn, color, mode="blur")


# ------------------------------------------------------------------
# drop-in dispatchers (menu layer's kind-based calling style)
# ------------------------------------------------------------------

def glyph(img, kind, cx, cy, color):
    """Drop-in for the group/trash/incognito branches of the menu
    layer's list-icon drawing (``_glyph`` / ``_paste_icon`` in
    mobile_overlay_menu_direct.py — pass the image, not its Draw)."""
    if kind == "group":
        draw_group(img, cx, cy, color)
    elif kind == "trash":
        draw_trash(img, cx, cy, color)
    elif kind == "incognito":
        draw_incognito(img, cx, cy, color)
    else:
        raise ValueError(kind)


def top_icon(img, kind, cx, cy, color):
    """Drop-in for the star/refresh branches of ``_top_icon`` in
    mobile_overlay_menu_direct.py (same signature)."""
    if kind == "star":
        draw_star(img, cx, cy, color)
    elif kind == "refresh":
        draw_refresh(img, cx, cy, color)
    else:
        raise ValueError(kind)
