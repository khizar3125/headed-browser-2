"""Demo task: search on DuckDuckGo like a human.

The homepage sometimes shows a promo landing page — in that case jump straight
to the results URL. Works with every device profile (desktop + mobile).
"""
from __future__ import annotations

import random

QUERY = "playwright browser automation"


def run(bot) -> None:
    bot.goto("https://duckduckgo.com", read_seconds=1.0)

    box = 'input[name="q"], textarea[name="q"]'
    if not bot.exists(box, timeout=6000):
        print("[task] promo landing detected — using the direct results URL")
        bot.goto(f"https://duckduckgo.com/?q={QUERY.replace(' ', '+')}", read_seconds=2.0)
    else:
        bot.type(box, QUERY, submit=True)
        bot.read(3.0)

    bot.scroll(random.randint(600, 1000))
    results = bot.page.locator("article h2")
    n = results.count()
    print(f"[task] got {n} results")
    for i in range(min(n, 3)):
        print(f"  {i + 1}.", results.nth(i).inner_text()[:80])
    bot.screenshot("ddg_done")
