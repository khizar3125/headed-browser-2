"""Probe 3: why doesn't the touch tap navigate? (LOCAL ONLY)"""
from __future__ import annotations

import time


def run(bot) -> None:
    page = bot.page
    bot.goto("https://en.m.wikipedia.org/wiki/Cat", read_seconds=2.0)
    sel = "#mw-content-text a[href='https://en.wikipedia.org/wiki/Felidae']"
    loc = page.locator(sel).first
    loc.wait_for(state="visible", timeout=10000)
    box = loc.bounding_box()
    print("[probe3] box:", box)
    cx = box["x"] + box["width"] / 2
    cy = box["y"] + box["height"] / 2
    hit = page.evaluate(
        """([x, y]) => { const el = document.elementFromPoint(x, y);
            return el ? (el.tagName + '|' + (el.getAttribute('href') || '') +
              '|text=' + (el.textContent || '').slice(0, 30)) : 'null'; }""",
        [cx, cy])
    print("[probe3] elementFromPoint at center:", hit)
    print("[probe3] trying touch tap...")
    bot.tap(sel)
    time.sleep(3)
    print("[probe3] url after touch tap:", page.url)
    if "Felidae" not in (page.url or ""):
        print("[probe3] trying Playwright mouse click...")
        page.mouse.click(cx, cy)
        time.sleep(3)
        print("[probe3] url after mouse click:", page.url)
    if "Felidae" not in (page.url or ""):
        print("[probe3] trying locator.click()...")
        loc.click(timeout=5000)
        time.sleep(3)
        print("[probe3] url after locator.click:", page.url)
    print("[probe3] done")
