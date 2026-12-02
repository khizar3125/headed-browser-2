"""Mobile Shorts Fix 19 test (LOCAL ONLY) — Pixel 7, touch ripples + tab switcher.

Flow (public Wikipedia mobile only, no login, SINGLE tab — the tab
switcher and the tab counter are drawn by the converter, like the
status bar and address bar):
  Cat article -> swipe-scroll (ripple follows the finger) -> tap the
  Felidae link (ripple shows where the finger landed) -> Felidae page
  (tab counter 1 -> 2) -> open the mobile Chrome tab switcher (grid of
  live tab cards, "+ New tab") -> tap the Felidae card -> swipe-scroll
  on Felidae.

Every real touch is logged (core/touchlog.py) with exact coordinates +
timestamps; the converter draws the phone ripple and the tab switcher
from that log. Card thumbnails are real screenshots taken during the run.

Why the link tap uses locator.click (mouse): CDP touch taps on
Wikipedia links are FLAKY — probes 2/3/8/9 showed the tap sometimes
producing no click at all, while a mouse click always navigates
(probe 3). The ripple is drawn from the logged coordinates either way,
and with touch emulation on, the page sees touch events from the click.
Navigation through the proxy can take 10s+, so the tap wait is 20s —
a short wait once declared a successful tap a miss. Swipes stay on
real CDP touch (they reliably scroll).

Why no real second tab: context.new_page() opens a SEPARATE 500px
window that never gets the device override, and re-applying the
override to it makes the viewport worse (1120x2488 — probes 2/10).
A second real tab would show the wrong layout on camera, so the
switcher stays drawn — exactly like the rest of the phone UI.

Run (one command, see MOBILE_SETUP.md):
    DISPLAY=:99 CHROME_IGNORE_CERT_ERRORS=1 RECORD_DRAW_MOUSE=0 \\
      RECORD_SIZE=432x975 .venv/bin/python run.py \\
      --task tasks/mobile_shorts_fix19_task.py --sandbox \\
      --device pixel-7 --proxy http://127.0.0.1:8888
Then convert with core/mobile_overlay.py --events/--cards (MOBILE_SETUP.md).
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from core import touchlog

URL = "https://en.m.wikipedia.org/wiki/Cat"
FELIDAE_URL = "https://en.wikipedia.org/wiki/Felidae"
CARDS_DIR = Path("data/tab_cards")
# Tab-count button centre in the 720x1280 output (drawn address bar).
TAB_BUTTON = (584.0, 103.0)
# Felidae card centre in the tab grid (card 0, col 0, row 0).
FELIDAE_CARD = (184.0, 276.0)


def _wait_url(bot, needle: str, timeout: float = 20.0) -> bool:
    """Poll page.url. Navigation through the proxy can take 10s+ — the
    old 6s wait once declared a SUCCESSFUL tap a miss (the Felidae page
    was on screen while the retry loop was already clicking elsewhere)."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        if needle in (bot.page.url or ""):
            return True
        time.sleep(0.5)
    return False


def _stable_box(loc, tries: int = 10):
    """Bounding box that stopped moving (lazy images shift the layout —
    clicking a box measured mid-shift hits a different link)."""
    prev = None
    for _ in range(tries):
        box = loc.bounding_box()
        if box and prev and abs(box["y"] - prev["y"]) < 2 \
                and abs(box["x"] - prev["x"]) < 2:
            return box
        prev = box
        time.sleep(1.0)
    return prev


def run(bot) -> None:
    page = bot.page
    CARDS_DIR.mkdir(parents=True, exist_ok=True)

    print("[fix19] opening", URL)
    landed = False
    for attempt in (1, 2):
        try:
            bot.goto(URL, read_seconds=2.0)
            landed = "wikipedia.org" in (page.url or "")
        except Exception as exc:
            print(f"[fix19] goto attempt {attempt} failed: {exc}")
            landed = False
        if landed:
            break
        time.sleep(2.0)
    assert landed, f"did not land: {page.url!r}"
    print("[fix19] landed:", page.url, "| title:", page.title())

    vp = page.evaluate("[window.innerWidth, window.innerHeight]")
    dpr = page.evaluate("window.devicePixelRatio")
    print(f"[fix19] emulation: viewport {vp}, dpr {dpr}")
    assert vp[0] == 412 and dpr == 2.625, "emulation lost"

    try:
        page.add_style_tag(content=(
            "::-webkit-scrollbar{display:none!important;width:0!important;"
            "height:0!important}html{scrollbar-width:none!important}"))
        print("[fix19] desktop scrollbar hidden")
    except Exception as exc:
        print(f"[fix19] scrollbar-hide skipped: {exc}")

    from core.recorder import Recorder
    touchlog.start()
    recorder = Recorder(fps=10)
    rec_path = recorder.start()
    print(f"[fix19] x11 recording started: {rec_path}")
    time.sleep(1.0)

    # Park the real X pointer in the display corner (0,0) — OUTSIDE the
    # converter's crop (10,94,400,590). The recorder hides the cursor
    # (RECORD_DRAW_MOUSE=0) but the X server still composites the pointer
    # sprite into the framebuffer: a frozen blue dot sat at (307,298) in
    # every frame of the last run. After this, nothing moves the pointer
    # again (no bot.read mouse drift; page.mouse.click is CDP-only and
    # never moves the X pointer — Fix 16).
    try:
        from core.xpointer import XPointer
        XPointer().move(0, 0)
        print("[fix19] X pointer parked at (0,0), outside the crop")
    except Exception as exc:
        print(f"[fix19] pointer park skipped: {exc}")

    # NOTE: no bot.read() after this point. read() drifts/moves the mouse
    # (CDP mouse events) and the run before this one HUNG in exactly that
    # spot (after the tap, before the first Felidae swipe — the Fix 18
    # do_epoll_wait hang). On a phone recording the finger is simply
    # still while reading, so plain sleeps are both safer and more
    # faithful. Swipes (CDP touch) are the only interaction left, and
    # they reliably scroll.
    print("[fix19] reading Cat + swipe scroll")
    time.sleep(3.0)
    bot.swipe(0, -400)
    time.sleep(1.0)
    bot.swipe(0, -400)
    time.sleep(1.0)
    time.sleep(2.0)

    # --- tab card 1: Cat page as it looks right now ---
    cat_shot = CARDS_DIR / "cat.png"
    page.screenshot(path=str(cat_shot))
    print(f"[fix19] tab card 1 saved: {cat_shot}")

    # --- tap the Felidae link (mouse click: reliable — see docstring;
    # ripple logged at the same point so the video shows the finger) ---
    sel = f"#mw-content-text a[href='{FELIDAE_URL}']"
    loc = page.locator(sel).first
    loc.wait_for(state="visible", timeout=10000)
    # locator.click() scrolls the link into view and waits for it to be
    # stable before clicking — far more robust than measuring a box and
    # clicking blind (a lazy image can shift the layout in between).
    navigated = False
    for attempt in (1, 2):
        # Scroll the link to viewport y≈300: the converter crops only the
        # top 590 CSS px of the page, so a tap lower down would be outside
        # the shown area and its ripple invisible (last run: tap at y=636).
        top = loc.evaluate("el => el.getBoundingClientRect().top + window.scrollY")
        page.evaluate(f"window.scrollTo({{top: {top} - 300, behavior: 'instant'}})")
        page.wait_for_timeout(1000)
        print(f"[fix19] scrollY now {page.evaluate('window.scrollY')}")
        box = _stable_box(loc)
        assert box, "no bounding box for Felidae link"
        if box["y"] > 580:  # still below the crop — nudge it up once more
            page.evaluate(f"window.scrollBy({{top: {box['y'] - 300}, behavior: 'instant'}})")
            page.wait_for_timeout(800)
            box = _stable_box(loc)
        cx = box["x"] + box["width"] / 2
        cy = box["y"] + box["height"] / 2
        print(f"[fix19] tapping Felidae link at ({cx:.0f}, {cy:.0f}) "
              f"(attempt {attempt})")
        touchlog.tap(cx, cy)
        try:
            loc.click(timeout=10000)
        except Exception as exc:
            print(f"[fix19] loc.click failed: {exc}")
        if _wait_url(bot, "Felidae", timeout=20):
            navigated = True
            break
        touchlog.pop_last()  # missed tap: drop its ripple, retry
        print(f"[fix19] tap attempt {attempt} missed "
              f"(url now {(page.url or '')[:60]}), retrying")
        # A wrong link sent us to another article: go back to Cat first.
        if "wiki/Cat" not in (page.url or ""):
            try:
                page.go_back()
                page.wait_for_timeout(1500)
            except Exception as exc:
                print(f"[fix19] go_back failed: {exc}")
    assert navigated, "tap did not navigate to Felidae"
    print("[fix19] tapped link ->", page.url[:80])
    touchlog.tab_count(2)  # counter flips as the 2nd tab opens
    # Save the log NOW: if the run hangs later (Fix 18 hang), the
    # converter can still use the events + recording captured so far.
    touchlog.save("data/touch_events_partial.json")
    time.sleep(2.0)

    # --- Felidae: swipe-scroll + read ---
    print("[fix19] swipe scroll on Felidae")
    bot.swipe(0, -400)
    time.sleep(1.0)
    time.sleep(2.0)

    # --- tab card 0: Felidae page ---
    fel_shot = CARDS_DIR / "felidae.png"
    page.screenshot(path=str(fel_shot))
    print(f"[fix19] tab card 0 saved: {fel_shot}")

    # --- tab switcher: tap tab-count button, grid shows, tap Felidae card ---
    # The switcher itself is drawn by the converter from this log; the
    # underlying video keeps showing the Felidae page underneath.
    print("[fix19] opening tab switcher (simulated tap on tab-count button)")
    touchlog.tabs_open(*TAB_BUTTON)
    time.sleep(3.0)
    touchlog.tabs_close(card=0, x=FELIDAE_CARD[0], y=FELIDAE_CARD[1])
    print("[fix19] tab switcher closed, Felidae selected")

    # --- Felidae: swipe-scroll + read, then stop promptly ---
    bot.swipe(0, -500)
    time.sleep(1.0)
    time.sleep(2.0)

    out = recorder.stop()
    ts = time.strftime("%Y%m%d_%H%M%S")
    events_path = Path(f"data/touch_events_{ts}.json")
    touchlog.save(events_path)
    cards_meta = [
        {"title": "Felidae - Wikipedia", "domain": "en.wikipedia.org",
         "image": "felidae.png"},
        {"title": "Cat - Wikipedia", "domain": "en.wikipedia.org",
         "image": "cat.png"},
    ]
    (CARDS_DIR / "cards.json").write_text(json.dumps(cards_meta, indent=1))
    print(f"[fix19] recording saved: {out}")
    print(f"[fix19] touch events saved: {events_path}")
    print("[fix19] PASS — ripples + tab switcher run done")
