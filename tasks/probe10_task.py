"""Probe 10: does the SWIPE log events while the TAP logs none? (LOCAL ONLY)

Uses both a plain window variable and localStorage for the event log, and
tests raw touch, bot.tap, and swipe in one run."""
from __future__ import annotations

import time

INSTALL = """() => {
  window.__ev = [];
  const save = () => { try { localStorage.setItem('__ev', JSON.stringify(window.__ev)); } catch(e) {} };
  ['touchstart','touchend','touchmove','click','mousedown','pointerdown'].forEach(t =>
    document.addEventListener(t, e => {
      const el = e.target;
      window.__ev.push(t + ' @' + Math.round(e.clientX) + ',' +
        Math.round(e.clientY) + ' on ' + el.tagName);
      save();
    }, {capture: true, passive: true}));
  return 'installed, log len=' + window.__ev.length;
}"""


def run(bot) -> None:
    page = bot.page
    page.goto("https://en.m.wikipedia.org/wiki/Cat",
              wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(1500)
    print("[probe10] install:", page.evaluate(INSTALL))
    sel = "#mw-content-text a[href='https://en.wikipedia.org/wiki/Felidae']"
    loc = page.locator(sel).first
    loc.wait_for(state="visible", timeout=10000)
    box = loc.bounding_box()
    cx = box["x"] + box["width"] / 2
    cy = box["y"] + box["height"] / 2
    print("[probe10] link box:", box)

    print(f"[probe10] 1) raw touch at ({cx:.1f}, {cy:.1f})")
    bot.touch_engine._touch_sequence([(cx, cy)], down_ms=100, move_ms=[])
    time.sleep(1.5)
    print("[probe10]   events:", page.evaluate("window.__ev"))

    print("[probe10] 2) bot.tap on the link")
    bot.tap(sel)
    time.sleep(1.5)
    print("[probe10]   events:", page.evaluate("window.__ev"))
    print("[probe10]   url:", page.url)

    print("[probe10] 3) swipe (control)")
    y0 = page.evaluate("window.scrollY")
    bot.touch_engine.swipe(0, -200)
    time.sleep(1)
    print("[probe10]   scrollY:", y0, "->", page.evaluate("window.scrollY"))
    print("[probe10]   events:", page.evaluate("window.__ev"))
    print("[probe10] done")
