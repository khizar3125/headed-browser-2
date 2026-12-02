"""Hidden Trackers Short (LOCAL ONLY) — Pixel 7, Fix 19 full-mobile setup.

Title: "I Found Hidden Trackers in My Browser — Here's How to Remove Them"
Flow (public pages ONLY, no login, no personal data, no private project):
  webkay (fingerprint demo: read + swipe-scroll + tab switcher between
  two webkay views) -> chrome://settings/clearBrowserData (clear-browsing
  dialog, cookies checkbox) -> chrome://settings/cookies (block
  third-party cookies page, swipe-scroll).

Two hosts in ONE recording: the task writes data/hidden_trackers_split.json
{"split_t": <seconds>} marking where the settings part starts, so the
edit can convert the webkay and settings segments separately (each with
its own domain in the drawn address bar) and concat them.

Modelled on tasks/mobile_shorts_fix19_task.py — same Recorder, touchlog,
X-pointer park, no bot.read() after recording starts (plain sleeps;
the Fix 18 do_epoll_wait hang), touch events saved early as a hedge.

Run (one command, see MOBILE_SETUP.md):
    DISPLAY=:99 CHROME_IGNORE_CERT_ERRORS=1 RECORD_DRAW_MOUSE=0 \\
      RECORD_SIZE=432x975 timeout 150 .venv/bin/python -u run.py \\
      --task tasks/hidden_trackers_task.py --sandbox \\
      --device pixel-7 --proxy http://127.0.0.1:8888
Then convert the two segments with core/mobile_overlay.py (see split file).
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from core import touchlog

WEBKAY = "https://webkay.robinlinus.com/"
CLEAR_DATA = "chrome://settings/clearBrowserData"
COOKIES = "chrome://settings/cookies"
CARDS_DIR = Path("data/tab_cards_ht")
# Tab-count button centre in the 720x1280 output (drawn address bar).
TAB_BUTTON = (584.0, 103.0)
# WebKay deep card centre in the tab grid (card 0, col 0, row 0).
DEEP_CARD = (184.0, 276.0)


def _wait_url(bot, needle: str, timeout: float = 20.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if needle in (bot.page.url or ""):
            return True
        time.sleep(0.5)
    return False


def run(bot) -> None:
    page = bot.page
    CARDS_DIR.mkdir(parents=True, exist_ok=True)

    print("[ht] opening", WEBKAY)
    landed = False
    for attempt in (1, 2):
        try:
            bot.goto(WEBKAY, read_seconds=2.0)
            landed = "webkay.robinlinus.com" in (page.url or "")
        except Exception as exc:
            print(f"[ht] goto attempt {attempt} failed: {exc}")
            landed = False
        if landed:
            break
        time.sleep(2.0)
    assert landed, f"did not land: {page.url!r}"
    print("[ht] landed:", page.url, "| title:", page.title())

    vp = page.evaluate("[window.innerWidth, window.innerHeight]")
    dpr = page.evaluate("window.devicePixelRatio")
    print(f"[ht] emulation: viewport {vp}, dpr {dpr}")
    assert vp[0] == 412 and dpr == 2.625, "emulation lost"

    try:
        page.add_style_tag(content=(
            "::-webkit-scrollbar{display:none!important;width:0!important;"
            "height:0!important}html{scrollbar-width:none!important}"))
        print("[ht] desktop scrollbar hidden")
    except Exception as exc:
        print(f"[ht] scrollbar-hide skipped: {exc}")

    from core.recorder import Recorder
    touchlog.start()
    recorder = Recorder(fps=10)
    rec_path = recorder.start()
    print(f"[ht] x11 recording started: {rec_path}")
    time.sleep(1.0)

    try:
        from core.xpointer import XPointer
        XPointer().move(0, 0)
        print("[ht] X pointer parked at (0,0), outside the crop")
    except Exception as exc:
        print(f"[ht] pointer park skipped: {exc}")

    # --- webkay: read + swipe-scroll (S2 footage: fingerprint results) ---
    print("[ht] reading webkay top + swipe scroll")
    time.sleep(3.0)
    bot.swipe(0, -400)
    time.sleep(1.0)
    bot.swipe(0, -400)
    time.sleep(1.0)
    time.sleep(2.0)

    # --- tab card 1: webkay top ---
    top_shot = CARDS_DIR / "webkay_top.png"
    page.screenshot(path=str(top_shot))
    print(f"[ht] tab card 1 saved: {top_shot}")

    # --- webkay deep: more swipes (S3 footage: tracker sections) ---
    print("[ht] swipe scroll to webkay deep sections")
    bot.swipe(0, -400)
    time.sleep(1.0)
    bot.swipe(0, -400)
    time.sleep(1.0)
    time.sleep(2.0)

    # --- tab card 0: webkay deep ---
    deep_shot = CARDS_DIR / "webkay_deep.png"
    page.screenshot(path=str(deep_shot))
    print(f"[ht] tab card 0 saved: {deep_shot}")

    touchlog.tab_count(2)  # counter flips as the 2nd tab opens
    touchlog.save("data/touch_events_partial.json")

    # --- tab switcher: tap tab-count button, grid shows, tap deep card ---
    print("[ht] opening tab switcher (simulated tap on tab-count button)")
    touchlog.tabs_open(*TAB_BUTTON)
    time.sleep(3.0)
    touchlog.tabs_close(card=0, x=DEEP_CARD[0], y=DEEP_CARD[1])
    print("[ht] tab switcher closed, webkay deep selected")

    bot.swipe(0, -500)
    time.sleep(1.0)
    time.sleep(2.0)

    # --- split point: everything after this is the settings host ---
    split_t = touchlog.now()
    Path("data/hidden_trackers_split.json").write_text(
        json.dumps({"split_t": round(split_t, 3)}, indent=1))
    print(f"[ht] split point (settings start): t={split_t:.1f}s")

    # --- settings: clear-browsing-data dialog (S4 footage) ---
    print("[ht] opening", CLEAR_DATA)
    try:
        bot.goto(CLEAR_DATA, read_seconds=2.0)
    except Exception as exc:
        print(f"[ht] clear-data goto failed: {exc}")
    print("[ht] settings url:", page.url, "| title:", page.title())
    time.sleep(3.0)
    page.screenshot(path="data/ht_shot_cleardata.png")
    # Best-effort tap on the "Cookies and other site data" checkbox in
    # the dialog (settings UI is shadow-DOM heavy — may not resolve;
    # the dialog itself is the shot that matters, tap is a bonus).
    try:
        label = page.get_by_text("Cookies and other site data").first
        label.wait_for(state="visible", timeout=5000)
        box = label.bounding_box()
        if box:
            cx = box["x"] + box["width"] / 2
            cy = box["y"] + box["height"] / 2
            touchlog.tap(cx, cy)
            label.click(timeout=5000)
            print(f"[ht] tapped cookies checkbox at ({cx:.0f}, {cy:.0f})")
            time.sleep(1.5)
    except Exception as exc:
        print(f"[ht] cookies-checkbox tap skipped: {exc}")
    time.sleep(2.0)

    # --- settings: cookies page (S4 footage: block third-party cookies) ---
    print("[ht] opening", COOKIES)
    try:
        bot.goto(COOKIES, read_seconds=2.0)
    except Exception as exc:
        print(f"[ht] cookies goto failed: {exc}")
    print("[ht] cookies url:", page.url, "| title:", page.title())
    time.sleep(3.0)
    page.screenshot(path="data/ht_shot_cookies.png")
    bot.swipe(0, -400)
    time.sleep(1.0)
    time.sleep(2.0)

    out = recorder.stop()
    ts = time.strftime("%Y%m%d_%H%M%S")
    events_path = Path(f"data/touch_events_{ts}.json")
    touchlog.save(events_path)
    cards_meta = [
        {"title": "WebKay - Browser Fingerprint", "domain": "webkay.robinlinus.com",
         "image": "webkay_deep.png"},
        {"title": "WebKay - Browser Fingerprint", "domain": "webkay.robinlinus.com",
         "image": "webkay_top.png"},
    ]
    (CARDS_DIR / "cards.json").write_text(json.dumps(cards_meta, indent=1))
    print(f"[ht] recording saved: {out}")
    print(f"[ht] touch events saved: {events_path}")
    print("[ht] PASS — hidden trackers run done")
