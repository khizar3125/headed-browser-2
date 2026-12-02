"""Probe 9: is the touch CDP session alive at tap time? (LOCAL ONLY)

Bypasses tap_locator: dispatches a raw touch directly at the link centre
and prints the session state + what the page saw."""
from __future__ import annotations

import time


def run(bot) -> None:
    page = bot.page
    # Direct navigation (no bot.goto read/scroll) to keep the page still.
    page.goto("https://en.m.wikipedia.org/wiki/Cat",
              wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(1500)
    page.evaluate("""() => {
      localStorage.clear();
      window.__log = [];
      const save = () => localStorage.setItem('__log', JSON.stringify(window.__log));
      ['touchstart','touchend','click','mousedown'].forEach(t =>
        document.addEventListener(t, e => {
          const el = e.target;
          window.__log.push(t + ' @' + Math.round(e.clientX) + ',' +
            Math.round(e.clientY) + ' on ' + el.tagName + ' href=' +
            (el.getAttribute && el.getAttribute('href') || '') + ' text=' +
            (el.textContent || '').slice(0, 20));
          save();
        }, {capture: true, passive: true}));
    }""")
    sel = "#mw-content-text a[href='https://en.wikipedia.org/wiki/Felidae']"
    loc = page.locator(sel).first
    loc.wait_for(state="visible", timeout=10000)
    box = loc.bounding_box()
    print("[probe9] link box:", box)
    cx = box["x"] + box["width"] / 2
    cy = box["y"] + box["height"] / 2
    te = bot.touch_engine
    print("[probe9] touch session before:", type(te._cdp).__name__, te._cdp)
    print(f"[probe9] raw touch at ({cx:.1f}, {cy:.1f})...")
    te._touch_sequence([(cx, cy)], down_ms=100, move_ms=[])
    time.sleep(2)
    print("[probe9] touch session after:", type(te._cdp).__name__)
    print("[probe9] url:", page.url)
    log = page.evaluate("JSON.parse(localStorage.getItem('__log') || '[]')")
    print("[probe9] events after raw touch:")
    for line in log:
        print("   ", line)
    # Control: a swipe through the same session — does the page scroll?
    y_before = page.evaluate("window.scrollY")
    te.swipe(0, -300)
    time.sleep(1)
    y_after = page.evaluate("window.scrollY")
    print(f"[probe9] swipe scrollY: {y_before} -> {y_after}")
    print("[probe9] done")
