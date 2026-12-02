"""Probe 6: what happens when we touch-tap the Wikipedia Felidae link? (LOCAL ONLY)

Attaches capturing listeners that record every click/touch event with
target + coordinates, then taps the Felidae link via bot.tap."""
from __future__ import annotations

import time


def run(bot) -> None:
    page = bot.page
    bot.goto("https://en.m.wikipedia.org/wiki/Cat", read_seconds=2.0)
    page.evaluate("""() => {
      window.__log = [];
      ['touchstart','touchend','click','mousedown'].forEach(t =>
        document.addEventListener(t, e => {
          const el = e.target;
          window.__log.push(t + ' @' + Math.round(e.clientX) + ',' +
            Math.round(e.clientY) + ' on ' + el.tagName + '#' +
            (el.id || '') + ' ' + (el.textContent || '').slice(0, 25));
        }, {capture: true, passive: true}));
    }""")
    sel = "#mw-content-text a[href='https://en.wikipedia.org/wiki/Felidae']"
    loc = page.locator(sel).first
    loc.wait_for(state="visible", timeout=10000)
    box = loc.bounding_box()
    print("[probe6] box:", box)
    print("[probe6] tapping...")
    bot.tap(sel)
    time.sleep(2)
    print("[probe6] url:", page.url)
    print("[probe6] events:")
    for line in page.evaluate("window.__log"):
        print("   ", line)
    print("[probe6] done")
