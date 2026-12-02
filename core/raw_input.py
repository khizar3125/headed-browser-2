"""Raw CDP input: press at page coordinates without hit-testing.

Playwright's `frame.click` / `locator.click` fail when an overlay or a
cross-origin iframe intercepts pointer events, and on touch-emulated pages
plain CDP mouse events are ignored entirely. Raw CDP input events bypass both
problems:
- touch pages  -> Input.dispatchTouchEvent (real touchstart/touchend)
- desktop      -> Input.dispatchMouseEvent with a human approach
"""
from __future__ import annotations

import random
import time

from patchright.sync_api import Page


def _cdp_session(page: Page):
    try:
        return page.context.new_cdp_session(page)
    except Exception:
        return None


def _is_touch_page(page: Page) -> bool:
    try:
        return bool(page.evaluate("() => navigator.maxTouchPoints > 0"))
    except Exception:
        return False


def _human_click(page: Page, x: float, y: float) -> None:
    # FIX 16: reuse the shared human mouse (it starts from the REAL pointer
    # position) instead of a throwaway one — a fresh HumanMouse used to
    # start from a random point and teleport the visible cursor.
    from core.human import HumanMouse
    m = HumanMouse(page)
    m.click_at(x, y)


def raw_press(page: Page, x: float, y: float, touch: bool | None = None) -> None:
    """Press at page coordinates without any hit-testing."""
    if touch is None:
        touch = _is_touch_page(page)
    cdp = _cdp_session(page)
    if cdp is None:
        _human_click(page, x, y)
        return
    # FIX 16: the visible X pointer follows the approach too — CDP
    # mouseMoved events alone leave the recording cursor frozen, which is
    # exactly why clicks used to look automatic.
    from core.xpointer import XPointer
    xp = XPointer()
    if touch:
        cdp.send("Input.dispatchTouchEvent", {
            "type": "touchStart",
            "touchPoints": [{"x": x, "y": y, "id": 1,
                             "force": random.uniform(0.7, 1.0)}],
        })
        time.sleep(random.uniform(0.07, 0.13))
        cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
        return
    ax, ay = x - random.uniform(14, 24), y - random.uniform(8, 16)
    cdp.send("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": ax, "y": ay})
    xp.move_to_css(page, ax, ay)
    time.sleep(random.uniform(0.12, 0.26))
    cdp.send("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x, "y": y})
    xp.move_to_css(page, x, y)
    # FIX 16: deliberate press — the cursor arrives, settles visibly, and
    # only then presses. Hover never triggers a click by itself.
    time.sleep(random.uniform(0.25, 0.7))
    cdp.send("Input.dispatchMouseEvent", {
        "type": "mousePressed", "x": x, "y": y,
        "button": "left", "clickCount": 1,
    })
    time.sleep(random.uniform(0.06, 0.16))
    cdp.send("Input.dispatchMouseEvent", {
        "type": "mouseReleased", "x": x, "y": y,
        "button": "left", "clickCount": 1,
    })
    time.sleep(random.uniform(0.15, 0.4))
