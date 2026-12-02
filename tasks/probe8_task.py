"""Probe 8: scroll to top first, then tap — does the click land? (LOCAL ONLY)"""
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
    # Force the lead paragraph into view before tapping.
    page.evaluate("window.scrollTo(0, 0)")
    page.wait_for_timeout(800)
    sel = "#mw-content-text a[href='https://en.wikipedia.org/wiki/Felidae']"
    loc = page.locator(sel).first
    loc.wait_for(state="visible", timeout=10000)
    box = loc.bounding_box()
    print("[probe8] link box after scrollTo(0,0):", box)
    print("[probe8] tapping...")
    bot.tap(sel)
    time.sleep(3)
    print("[probe8] url:", page.url)
    log = page.evaluate("JSON.parse(localStorage.getItem('__log') || '[]')")
    print("[probe8] events:")
    for line in log:
        print("   ", line)
    print("[probe8] done")
