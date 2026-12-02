"""Probe 2: new-tab viewport mystery + Felidae link tap (LOCAL ONLY)."""
from __future__ import annotations

import time


def _vp(page):
    return page.evaluate(
        "[window.innerWidth, window.innerHeight, window.outerWidth,"
        " window.outerHeight, screen.width, screen.height,"
        " window.devicePixelRatio]")


def run(bot) -> None:
    page = bot.page
    bot.goto("https://en.m.wikipedia.org/wiki/Cat", read_seconds=2.0)
    print("[probe2] tab1 vp:", _vp(page))

    # Tap the Felidae link by exact href, wait for the URL to change.
    hrefs = page.evaluate(
        """[...document.querySelectorAll('#mw-content-text a[href]')]
             .map(a => a.getAttribute('href'))
             .filter(h => h && h.includes('/wiki/Felidae'))""")
    print("[probe2] felidae hrefs:", hrefs[:3])
    bot.tap(f"#mw-content-text a[href='{hrefs[0]}']")
    for _ in range(20):
        time.sleep(0.5)
        if "Felidae" in (page.url or ""):
            break
    print("[probe2] after tap url:", page.url, "| vp:", _vp(page))

    # New tab: viewport before and after apply_device.
    bot.new_tab("https://en.wikipedia.org/wiki/Cat")
    print("[probe2] newtab pages:", len(bot.page.context.pages))
    print("[probe2] newtab vp BEFORE re-apply:", _vp(bot.page))
    from core.devices import apply_device, get_device
    apply_device(bot.page.context, bot.page, get_device("pixel-7"))
    bot.page.wait_for_timeout(800)
    print("[probe2] newtab vp AFTER re-apply:", _vp(bot.page))
    print("[probe2] tab1 vp now:", _vp(bot.page.context.pages[0]))
    time.sleep(0.5)
    print("[probe2] done")
