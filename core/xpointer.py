"""Real X11 pointer: make the VISIBLE OS cursor follow the bot's mouse.

Why this exists (Fix 16): Playwright/CDP mouse events are synthetic — they
move the *page's* mouse position but NEVER move the X11 pointer. A screen
recording (x11grab) shows the X pointer, so in every recording so far the
visible cursor sat frozen in one place while things got clicked somewhere
else entirely: to a viewer it looks like clicks happen by themselves, like
no human is driving. The I-beam cursor has the same cause — the X pointer
never actually hovered a text field, so Chrome never showed the I-beam.

This module drives the real X pointer with XTest (python-xlib, in-process,
microseconds per call) so the cursor in the recording travels the same
bezier path the bot's mouse takes, pauses where it pauses, and rests where
it clicks. When Xlib or the display is unavailable every method degrades
to a no-op — the CDP mouse still drives the page, only the visible cursor
won't follow (and `enabled` is False so callers can log that).

Coordinates: page.mouse works in viewport CSS pixels; the X pointer works
in physical screen pixels. Conversion uses window.screenX/screenY (window
position), outerHeight-innerHeight (tab bar + address bar height) and
devicePixelRatio, cached per page (a window does not move mid-run).
"""
from __future__ import annotations

import os

try:
    from Xlib import X
    from Xlib.display import Display
    from Xlib.ext import xtest
    _XLIB_OK = True
except Exception:  # pragma: no cover - Xlib missing
    _XLIB_OK = False


class XPointer:
    """Drive the real X pointer. No-op (enabled=False) without Xlib/display."""

    def __init__(self, display_name: str | None = None):
        self.enabled = False
        self._disp = None
        self._root = None
        self._metrics = None  # (screen_x, screen_y, top_chrome, dpr)
        if not _XLIB_OK:
            return
        try:
            self._disp = Display(display_name or os.getenv("DISPLAY", ":99"))
            self._root = self._disp.screen().root
            # Probe: reading the pointer proves display + XTest work.
            self.pos()
            self.enabled = True
        except Exception:
            self.enabled = False
            self._disp = None

    # ------------------------------------------------------------ pointer
    def pos(self) -> tuple[int, int]:
        """Current pointer position in physical screen pixels."""
        if self._disp is None:
            return (0, 0)
        try:
            p = self._root.query_pointer()
            return (int(p.root_x), int(p.root_y))
        except Exception:
            return (0, 0)

    def move(self, x: float, y: float) -> None:
        """Move the real pointer to physical screen pixels (x, y)."""
        if not self.enabled:
            return
        try:
            xtest.fake_input(self._disp, X.MotionNotify,
                             x=int(round(x)), y=int(round(y)))
            self._disp.flush()
        except Exception:
            pass

    # ------------------------------------------------------------ mapping
    def metrics(self, page) -> tuple[float, float, float, float]:
        """(screen_x, screen_y, top_chrome, dpr) for the page's window."""
        if self._metrics is None:
            try:
                m = page.evaluate(
                    "() => ({sx: window.screenX, sy: window.screenY,"
                    " top: window.outerHeight - window.innerHeight,"
                    " dpr: window.devicePixelRatio || 1})")
                self._metrics = (float(m["sx"]), float(m["sy"]),
                                 float(m["top"]), float(m["dpr"]))
            except Exception:
                self._metrics = (0.0, 0.0, 0.0, 1.0)
        return self._metrics

    def refresh_metrics(self) -> None:
        self._metrics = None

    def to_screen(self, page, x: float, y: float) -> tuple[float, float]:
        """Viewport CSS pixels -> physical screen pixels."""
        sx, sy, top, dpr = self.metrics(page)
        return (sx + x) * dpr, (sy + top + y) * dpr

    def to_css(self, page, px: float, py: float) -> tuple[float, float]:
        """Physical screen pixels -> viewport CSS pixels."""
        sx, sy, top, dpr = self.metrics(page)
        return px / dpr - sx, py / dpr - sy - top

    def move_to_css(self, page, x: float, y: float) -> None:
        """Move the real pointer to a viewport-CSS-pixel position."""
        if not self.enabled:
            return
        sx, sy = self.to_screen(page, x, y)
        self.move(sx, sy)
