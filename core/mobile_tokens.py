"""mobile_tokens — INTEGRATION copy (Wave2-6, local audit).

INTEGRATION DEFAULT: USE_MEASURED_DEVICE = True — scheme("dark")
defaults to Khizar's screenshot-MEASURED palette (#131314 / #35383B /
#333537 / #37393B), NOT the generic Report-12 #202124/#303134.
Set USE_MEASURED_DEVICE = False to get the generic palette.

Single source of truth for Chrome-for-Android theme: colours (light+dark),
fonts, icon geometry and elevation, taken from Report 12
(``12-theme-fonts-icons.md`` Sec. B/C/D + ``code-theme-icons/
chrome-android-theme-tokens.css``).

⚠️  PARENT REVIEW GATE — read before applying ``mobile_overlay_theme.patch``
---------------------------------------------------------------------------
Report 12 is a *generic* real-Chrome reference. The local
``mobile_overlay.py`` copies instead carry a palette *measured from
Khizar's own screenshots* (Fix 21/23 comments) that DIVERGES from it:

    element        Report-12 dark   overlay measured (dark)
    -------------  ---------------  -----------------------
    surface / BG   #202124          #131314
    omnibox pill   #303134          #35383B (NTP) / #333537 (address)
    menu surface   #2D2E30          #37393B
    divider        #3C4043          #3C3C3E (60,60,62 — effectively same)

Do NOT silently overwrite the measured values. First re-sample the
reference screenshots locally (Report 12 Sec. G step 1) and decide, per
element, whether the phone is a newer/older Chrome build (or an
OEM/theme variant) or whether Report 12's generic value wins. Until
then the measured values are preserved verbatim in
``MEASURED_DARK_DEVICE`` below and the patch leaves a one-line switch.

Values are in dp / sp (CSS px), exactly as Report 12 states them.
The PIL overlay works in *output* px: convert with the overlay's own
scale (its comments use real_px x 0.78 for the 720-wide output), never
by baking a second scale in here.
Fix-23: this module touches no recorder, viewport, DPR or FPS setting.
"""

from __future__ import annotations

# ---------------------------------------------------------------- colours
# Canonical dict — light+dark pairs, Report 12 Sec. C (+ CSS token file).
# ``None`` = Chrome defines no separate token for that element/mode in
# Report 12; callers must use the noted fallback, not invent a colour.

MOBILE_TOKENS: dict = {
    "light": {
        "color_scheme": "light",
        # surfaces
        "surface": "#FFFFFF",
        "toolbar": "#FFFFFF",
        "ntp_background": "#FFFFFF",
        "tab_inactive_background": "#F0F4F9",
        "menu_surface": "#FFFFFF",
        "sheet_surface": "#FFFFFF",
        # omnibox
        "omnibox": "#E9EEF6",            # resting pill — NOT old #F1F3F4
        "omnibox_focused": "#FFFFFF",    # + shadow (see "elevation")
        # text / icons
        "on_surface": "#1F1F1F",         # primary text
        "icon": "#444746",
        "secondary_text": "#444746",
        "accent": "#0B57D0",             # GM3 link/action blue (cf. Rpt 07)
        "accent_on_dark_surface": "#8AB4F8",
        # lines / states
        "divider": "#E0E3E7",            # 1 dp, never 1 css-px @ DPR 3
        "ripple": "#1F1F1F",             # at ripple_alpha
        "ripple_alpha": 0.10,            # Report 12: ~8-12 %
        "scrim": "#000000",              # tab-switcher / sheet scrim only
        "scrim_alpha": 0.40,
    },
    "dark": {
        "color_scheme": "dark",
        # surfaces
        "surface": "#202124",            # NOT #000000, NOT #121212
        "toolbar": "#202124",
        "ntp_background": "#202124",
        "tab_inactive_background": "#292A2D",
        "menu_surface": "#2D2E30",       # NOT #303134 (that is the omnibox)
        "sheet_surface": "#2D2E30",
        # omnibox
        "omnibox": "#303134",
        "omnibox_focused": "#303134",
        # text / icons
        "on_surface": "#E8EAED",
        "icon": "#E8EAED",
        "secondary_text": "#9AA0A6",
        "accent": "#8AB4F8",
        "accent_on_dark_surface": "#8AB4F8",
        # lines / states
        "divider": "#3C4043",            # 1 dp
        "ripple": "#E8EAED",
        "ripple_alpha": 0.10,            # Report 12: ~8-12 %
        "scrim": "#000000",
        "scrim_alpha": 0.40,
    },
}

# Device-measured values in the CURRENT overlay copies (dark only; the
# overlay has no light scheme at all — Report 12 finding A1). Kept for
# the parent decision above; NOT used by ``scheme()`` by default.
MEASURED_DARK_DEVICE: dict = {
    "_source": "mobile_overlay.py Fix 21/23 comments: sampled from "
               "Khizar's screenshots (720-wide output copies, wave1)",
    "_status": "DIVERGENT from Report 12 — verify, do not drop",
    "ntp_background": "#131314",         # BG
    "switcher_centre_pill": "#2E2E2E",   # PANEL
    "omnibox_ntp": "#35383B",            # PILL
    "omnibox_address": "#333537",        # ADDR_PILL (webpage pill)
    "ai_incognito_pill": "#292E36",      # AI_PILL
    "card_background": "#1E1F20",        # CARD_BG
    "menu_surface": "#37393B",           # MENU_BG
    "search_tabs_pill": "#333537",       # SEARCH_TABS
    "suggestions_background": "#1B1B1B",  # SUGG_BG
    "suggestions_screen": "#282A2C",     # SUGG_SCREEN
    "tab_card": "#1D1C21",               # CARD
    "shortcut_circle": "#282A2C",        # CIRCLE_BG
    "on_surface": "#E8EAED",             # TXT — agrees with Report 12
    "secondary_text": "#9AA0A6",         # TXT_DIM — agrees with Report 12
    "accent": "#8AB4F8",                 # BLUE — agrees with Report 12
    "divider": "#3C3C3E",                # DIVIDER (60,60,62)
    # Keyboard colours belong to Gboard, not Chrome — out of scope here:
    # KB_TOOLBAR #292E33, KB_AREA #1E2125, KEY #373C41, KEY_SPACE #292E33.
}

# ------------------------------------------------------------------ fonts
# Report 12 Sec. B: Roboto everywhere; Linux fallback to Liberation /
# DejaVu widens metrics and shifts every ellipsis — a pixel tell.
FONTS: dict = {
    "family_css": 'Roboto, "Noto Sans", sans-serif',  # never Arial/Helvetica alone
    # PIL / host file candidates, in preference order. First existing
    # file wins (see ``font_files()`` in the patch). The overlay today
    # hard-codes NotoSans-Regular/Bold — that is the bug this replaces.
    "file_candidates": {
        "regular": [
            "/usr/share/fonts/truetype/roboto/Roboto-Regular.ttf",
            "/usr/share/fonts/truetype/roboto/unhinted/RobotoTTF-Regular.ttf",
            "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
        ],
        "medium": [
            "/usr/share/fonts/truetype/roboto/Roboto-Medium.ttf",
            "/usr/share/fonts/truetype/roboto/unhinted/RobotoTTF-Medium.ttf",
            "/usr/share/fonts/truetype/noto/NotoSans-Medium.ttf",
        ],
        "bold": [
            "/usr/share/fonts/truetype/roboto/Roboto-Bold.ttf",
            "/usr/share/fonts/truetype/roboto/unhinted/RobotoTTF-Bold.ttf",
            "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
        ],
    },
    "emoji_family": "Noto Color Emoji",  # bitmap colour, never monochrome
    "font_scale": 1.0,                   # Android font-scale to emulate
    # sp sizes (Report 12 Sec. B/D)
    "sizes_sp": {
        "omnibox": 16, "omnibox_secondary": 14, "menu_item": 16,
        "tab_title": 14, "tab_count": 14,   # tab_count is Medium weight
        "status_clock": 14,                 # Roboto Medium
        "ntp_search": 16,
    },
    "weights": {  # which file weight each role uses
        "omnibox": "regular", "menu_item": "regular",
        "tab_title": "regular", "tab_count": "medium",
        "status_clock": "medium",
    },
    "letter_spacing_sp": 0,
    "host_requirement": "install fonts-roboto + fonts-noto-core; "
                        "verify `fc-match Roboto` -> Roboto-Regular.ttf",
}

# ------------------------------------------------------------------ icons
# Report 12 Sec. D: Material (filled) glyphs, tinted per scheme.
ICONS: dict = {
    "set": "Material Icons / Material Symbols (filled)",
    "size_dp": 24,
    "touch_target_dp": 48,
    "tint_role": "icon",                 # -> scheme()["icon"]
    "per_icon": {
        "search":    {"glyph": "search", "size_dp": 24, "stroke_dp": 2},
        "lock":      {"glyph": "lock", "size_dp": 17,   # 16-18 in omnibox only
                      "note": "filled shackle; never 24dp/outline in pill"},
        "star":      {"glyph": "star_border", "glyph_active": "star",
                      "size_dp": 24, "note": "outline until bookmarked"},
        "share":     {"glyph": "share", "size_dp": 24,
                      "note": "Android node share (3 dots + lines), NOT iOS"},
        "more_vert": {"glyph": "more_vert", "size_dp": 24,
                      "dot_dp": 4, "gap_dp": 4,
                      "note": "drawn dots must match; never the '…' char"},
        "tab_count": {"glyph": None, "size_dp": 21,     # 20-22 box
                      "stroke_dp": 2, "radius_dp": 4,
                      "font_role": "tab_count",         # Roboto Medium, centred
                      "note": "rounded-square outline, number INSIDE; "
                              "not a badge/circle/filled box"},
        "add":       {"glyph": "add", "size_dp": 24, "stroke_dp": 2},
        "favicon":   {"size_dp": 16, "note": "site icon, rounded"},
        # same 24dp grid, no mixed sets: home, back, forward, refresh,
        # download, info, mic, lens, close, incognito (hat+glasses)
    },
    "failure_tell": "missing Material font renders ligature text / tofu",
}

# --------------------------------------------------------------- geometry
GEOMETRY_DP: dict = {
    "toolbar_height": 56,
    "omnibox_height": 48,
    "omnibox_radius": 24,                # = half the pill height
    "menu_radius": 8,                    # Report 12 Sec. C / CSS tokens
    "status_bar_height": 24,
    "divider_thickness": 1,              # dp — hairline scales with DPR
    "tab_count_box": 21, "tab_count_radius": 4, "tab_count_stroke": 2,
}

ELEVATION: dict = {
    "texture": "flat",                   # no grain, no gradient on
                                         # toolbar / NTP (scrim excepted)
    "shadow_on": ["menu", "sheet", "omnibox_focused"],
    "shadow_off": ["toolbar", "omnibox_resting", "ntp"],
    "text_shadow": "none",
}

EMULATION: dict = {
    # Set BOTH, consistently with the reference phone's actual mode
    # (Report 12 Sec. A2/C). Changing viewport/DPR is a Fix-23-sensitive
    # change and is deliberately NOT part of the overlay patch.
    "color_scheme_key": "color_scheme",  # CSS color-scheme: light|dark
    "cdp_emulated_media": "prefers-color-scheme",
}

# ---------------------------------------------------------------- helpers
def _rgba(hex_colour: str, alpha: int = 255) -> tuple[int, int, int, int]:
    h = hex_colour.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), alpha)


USE_MEASURED_DEVICE = True  # INTEGRATION: measured device palette is the default


def scheme(mode: str = "dark", *, use_measured_device: bool = USE_MEASURED_DEVICE) -> dict:
    """Return one scheme as PIL-ready RGBA tuples + scalars.

    ``mode``: 'light' | 'dark'. ``use_measured_device`` (dark only,
    default USE_MEASURED_DEVICE=True per integration instruction)
    overlays MEASURED_DARK_DEVICE; ignored for light (measured values
    are dark-only).
    """
    if mode not in MOBILE_TOKENS:
        raise ValueError(f"unknown mode {mode!r}")
    raw = dict(MOBILE_TOKENS[mode])
    if use_measured_device and mode == "dark":
        for key, value in MEASURED_DARK_DEVICE.items():
            if not key.startswith("_"):
                raw[key] = value
    out: dict = {}
    for key, value in raw.items():
        if isinstance(value, str) and value.startswith("#"):
            out[key] = _rgba(value)
            out[key + "_hex"] = value
        else:
            out[key] = value
    out["ripple_rgba"] = _rgba(
        raw["ripple"], round(255 * float(raw["ripple_alpha"])))
    return out


def font_files() -> dict[str, str]:
    """First existing candidate per weight (Roboto preferred)."""
    from pathlib import Path

    chosen: dict[str, str] = {}
    for weight, candidates in FONTS["file_candidates"].items():
        chosen[weight] = next(
            (c for c in candidates if Path(c).exists()), candidates[0])
    return chosen


if __name__ == "__main__":  # self-check, no side effects
    for _mode in ("light", "dark"):
        _s = scheme(_mode)
        assert _s["toolbar"] == _s["surface"]
        print(_mode, _s["toolbar_hex"], _s["omnibox_hex"],
              _s["menu_surface_hex"], _s["on_surface_hex"])
    print("measured dark BG:", MEASURED_DARK_DEVICE["ntp_background"],
          "vs report-12:", MOBILE_TOKENS["dark"]["ntp_background"])
