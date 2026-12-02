"""Mobile Shorts setup test (LOCAL ONLY) — Pixel 7 profile, headed Chrome,
full-browser vertical recording for YouTube Shorts (9:16).

Run (one command, see MOBILE_SETUP.md):
    CHROME_IGNORE_CERT_ERRORS=1 RECORD_SIZE=412x975 \
    .venv/bin/python run.py --task tasks/mobile_shorts_setup_task.py \
    --sandbox --device pixel-7 --proxy http://127.0.0.1:8888

Public demo page only (Wikipedia mobile, no login, no personal data).
Recording (x11grab of the whole Xvfb display) starts AFTER the page is
loaded — first frame = mobile browser + page, never blank. Human-like
touch: tap a link, swipe-scroll, read pauses.
"""
from __future__ import annotations

import time

URL = "https://en.m.wikipedia.org/wiki/Cat"


def run(bot) -> None:
    page = bot.page

    print("[mobile-shorts] opening", URL)
    # First navigation through the proxy can fail transiently
    # (ERR_CONNECTION_CLOSED) while Chrome's network service warms up —
    # retry once before giving up.
    landed = False
    for attempt in (1, 2):
        try:
            bot.goto(URL, read_seconds=2.0)
            landed = "wikipedia.org" in (page.url or "")
        except Exception as exc:
            print(f"[mobile-shorts] goto attempt {attempt} failed: {exc}")
            landed = False
        if landed:
            break
        time.sleep(2.0)
    assert landed, f"did not land: {page.url!r}"
    print("[mobile-shorts] landed:", page.url, "| title:", page.title())

    # Emulation must still be active after navigation (412 CSS px, DPR 2.625).
    # If it fell back to the plain window, re-apply it now.
    vp = page.evaluate("[window.innerWidth, window.innerHeight]")
    dpr = page.evaluate("window.devicePixelRatio")
    if vp[0] != 412 or dpr != 2.625:
        print(f"[mobile-shorts] WARNING: emulation lost (viewport {vp}, dpr {dpr}) — re-applying")
        from core.devices import apply_device, get_device
        apply_device(page.context, page, get_device("pixel-7"))
        page.wait_for_timeout(1000)
        print("[mobile-shorts] after re-apply:",
              page.evaluate("[window.innerWidth, window.innerHeight]"),
              page.evaluate("window.devicePixelRatio"))
    else:
        print(f"[mobile-shorts] emulation OK: viewport {vp}, dpr {dpr}")

    fp = {
        "ua_is_mobile": "Mobile" in page.evaluate("navigator.userAgent"),
        "touch_points": page.evaluate("navigator.maxTouchPoints"),
        "viewport": page.evaluate("[innerWidth, innerHeight]"),
        "dpr": page.evaluate("window.devicePixelRatio"),
    }
    print("[mobile-shorts] fingerprint:", fp)
    page.screenshot(path="data/mobile_setup_page.png")

    # FIX 18: hide the desktop scrollbar — a phone screen recording has no
    # persistent scrollbar track on the right edge. Presentation tweak only
    # (the page itself is untouched); if it fails, the converter's
    # crop-w=400 still cuts the scrollbar out of the frame.
    try:
        page.add_style_tag(content=(
            "::-webkit-scrollbar{display:none!important;width:0!important;"
            "height:0!important}html{scrollbar-width:none!important}"))
        print("[mobile-shorts] desktop scrollbar hidden (Fix 18)")
    except Exception as exc:
        print(f"[mobile-shorts] scrollbar-hide skipped: {exc}")

    from core.recorder import Recorder
    recorder = Recorder(fps=10)
    rec_path = recorder.start()
    print(f"[mobile-shorts] x11 recording started: {rec_path}")
    time.sleep(1.0)

    print("[mobile-shorts] reading + swipe scroll (touch)")
    bot.read(3.0)
    bot.swipe(0, -400)
    time.sleep(1.0)
    bot.swipe(0, -400)
    time.sleep(1.0)
    bot.read(2.0)

    print("[mobile-shorts] tapping first article link")
    if bot.exists("#mw-content-text a[href*='/wiki/']", timeout=8000):
        bot.tap("#mw-content-text a[href*='/wiki/']")
        bot.read(3.0)
        print("[mobile-shorts] tapped link ->", page.url[:90])
    else:
        print("[mobile-shorts] no wiki link found; staying on page")

    bot.swipe(0, -500)
    time.sleep(1.0)
    bot.read(2.0)
    page.screenshot(path="data/mobile_setup_done.png")

    out = recorder.stop()
    print(f"[mobile-shorts] recording saved: {out}")
    print("[mobile-shorts] PASS — mobile browser + touch + vertical recording")
