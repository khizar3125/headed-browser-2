"""Recorded-session demo: full-screen recording of a human-like browsing flow.

A screen recording captures the whole display, but Playwright's synthetic cursor
is not visible on the X screen — this task mirrors every synthetic mouse move to
the real X cursor with xdotool, so the recorded MP4 shows a real gliding cursor.

Run it in sandbox mode (headed Chrome on Xvfb) so the recording captures
everything: browser UI, tabs, address bar, page content.
"""
from __future__ import annotations

import os
import subprocess
import time

XDTOOL = os.path.expanduser("~/rootfs/usr/bin/xdotool")
_RFS = os.path.expanduser("~/rootfs/usr/lib/x86_64-linux-gnu")
XENV = {
    **os.environ,
    "DISPLAY": ":99",
    "LD_LIBRARY_PATH": f"{_RFS}/pulseaudio:{_RFS}:{os.path.expanduser('~/rootfs/usr/lib')}",
}


def _xmove(x: float, y: float) -> None:
    try:
        subprocess.run([XDTOOL, "mousemove", str(int(x)), str(int(y))],
                       env=XENV, capture_output=True, timeout=2)
    except Exception:
        pass


class _SyncMouse:
    """Mirror Playwright's synthetic cursor onto the visible X cursor."""

    def __init__(self, mouse, offset_fn):
        self._mouse = mouse
        self._offset = offset_fn

    def move(self, x, y, **kw):
        self._mouse.move(x, y, **kw)
        sx, sy, topbar = self._offset()
        _xmove(sx + x, sy + topbar + y)

    def __getattr__(self, name):
        return getattr(self._mouse, name)


class _SyncPage:
    def __init__(self, page):
        self._page = page
        self.mouse = _SyncMouse(page.mouse, self._offset)

    def _offset(self):
        try:
            return self._page.evaluate(
                "() => [window.screenX, window.screenY, window.outerHeight - window.innerHeight]")
        except Exception:
            return (0, 0, 200)

    def __getattr__(self, name):
        return getattr(self._page, name)


def run(bot) -> None:
    if os.path.exists(XDTOOL):
        bot.mouse.page = _SyncPage(bot.mouse.page)
        bot.mouse.x, bot.mouse.y = 960, 540

    bot.goto("https://duckduckgo.com/")
    bot.type("textarea[name='q'], input[name='q']", "mechanical keyboard", submit=True)
    for _ in range(3):
        bot.page.wait_for_timeout(3000)
        if bot.exists("article a[data-testid='result-title-a']", timeout=3000):
            break
        bot.page.reload(wait_until="domcontentloaded")

    bot.read(seconds=3.0)
    bot.click("article a[data-testid='result-title-a']")
    bot.page.wait_for_timeout(5000)

    for _ in range(6):
        if bot.page.locator("a[href*='/products/']").count() > 0:
            break
        bot.page.wait_for_timeout(1500)
    bot.read(seconds=3)
    bot.scroll(700)
    bot.read(seconds=2.5)
    bot.scroll(700)
    bot.read(seconds=2)

    products = bot.page.eval_on_selector_all(
        "a[href*='/products/']",
        "els => [...new Set(els.map(e => e.textContent.trim()).filter(Boolean))].slice(0, 6)",
    )
    print("[demo] extracted:", products)
    first = bot.page.locator("a[href*='/products/']")
    if first.count() > 0:
        bot.mouse.click(first.first)
        bot.page.wait_for_timeout(5000)
        bot.read(seconds=2.5)
        bot.scroll(600)
    bot.screenshot("recorded_session_done")
