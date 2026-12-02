"""Probe 7: where does the touch tap REALLY land on Wikipedia? (LOCAL ONLY)

Listeners log every click/touch into localStorage (survives reloads), so
we see what the tap hit even if the page navigates/reloads."""
from __future__ import annotations

import time


def run(bot) -> None:
    page = bot.page
    bot.goto("https://en.m.wikipedia.org/wiki/Cat", read_seconds=2.0)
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
    print("[probe7] link box:", box)
    cx = box["x"] + box["width"] / 2
    cy = box["y"] + box["height"] / 2
    print(f"[probe7] elementFromPoint at tap point:",
          page.evaluate(
              """([x, y]) => { const el = document.elementFromPoint(x, y);
                return el ? el.tagName + ' href=' +
                  (el.getAttribute('href') || '') + ' text=' +
                  (el.textContent || '').slice(0, 25) : 'null'; }""",
              [cx, cy]))
    print("[probe7] tapping...")
    bot.tap(sel)
    time.sleep(2)
    print("[probe7] url:", page.url)
    log = page.evaluate("JSON.parse(localStorage.getItem('__log') || '[]')")
    print("[probe7] events:")
    for line in log:
        print("   ", line)
    print("[probe7] done")
