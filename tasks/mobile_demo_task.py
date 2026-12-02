"""Mobile demo task: touch browsing on Wikipedia mobile (run with a mobile device profile).

    python run.py --task tasks/mobile_demo_task.py --sandbox --device pixel-7

Shows the touch API: tap, swipe-scroll, and reading behavior in phone mode.
"""
from __future__ import annotations


def run(bot) -> None:
    bot.goto("https://en.m.wikipedia.org/wiki/Cat", read_seconds=1.5)

    print("[mobile] fingerprint:", {
        "ua_is_mobile": "Mobile" in bot.page.evaluate("navigator.userAgent"),
        "touch_points": bot.page.evaluate("navigator.maxTouchPoints"),
        "viewport": bot.page.evaluate("[innerWidth, innerHeight]"),
    })

    bot.swipe(0, -500)
    bot.read(2.0)
    bot.swipe(0, -700)
    bot.read(2.0)

    link = bot.page.locator("#mw-content-text a[href*='/wiki/']").first
    if bot.exists("#mw-content-text a[href*='/wiki/']", timeout=8000):
        bot.tap("#mw-content-text a[href*='/wiki/']")
        bot.read(2.5)
        print("[mobile] tapped link ->", bot.page.url[:90])
    else:
        print("[mobile] no wiki link found; staying on page")

    bot.screenshot("mobile_demo_done")
