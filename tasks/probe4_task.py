"""Probe 4: which tap method navigates? (LOCAL ONLY)"""
from __future__ import annotations

import time


def run(bot) -> None:
    page = bot.page
    bot.goto("https://en.m.wikipedia.org/wiki/Cat", read_seconds=2.0)
    sel = "#mw-content-text a[href='https://en.wikipedia.org/wiki/Felidae']"
    loc = page.locator(sel).first
    loc.wait_for(state="visible", timeout=10000)
    box = loc.bounding_box()
    cx = box["x"] + box["width"] / 2
    cy = box["y"] + box["height"] / 2
    print("[probe4] box:", box)

    # A) Playwright touchscreen.tap (proper touch pipeline)
    print("[probe4] A) touchscreen.tap...")
    page.touchscreen.tap(cx, cy)
    time.sleep(3)
    print("[probe4] url after A:", page.url)
    if "Felidae" in (page.url or ""):
        print("[probe4] A WORKS")
        return

    # B) raw CDP touch with radius + longer press
    print("[probe4] B) CDP touch with radius...")
    cdp = page.context.new_cdp_session(page)
    cdp.send("Input.dispatchTouchEvent", {
        "type": "touchStart",
        "touchPoints": [{"x": cx, "y": cy, "id": 1, "radiusX": 8,
                         "radiusY": 8, "force": 1.0}]})
    time.sleep(0.15)
    cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
    time.sleep(3)
    print("[probe4] url after B:", page.url)
    if "Felidae" in (page.url or ""):
        print("[probe4] B WORKS")
        return
    print("[probe4] neither worked — will use mouse click + manual log")
