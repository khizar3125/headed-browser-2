"""Demo task: dismiss the localized cookie/consent banner, then search.

Google shows the consent dialog in the visitor's language and Yandex uses
its own gdpr-popup — core/consent.py handles both. Prewarm shows the
core/tabs.py pattern: slow pages load in background tabs before they're used.

Run: python run.py --sandbox tasks/consent_demo_task.py
"""
from __future__ import annotations

from core.consent import dismiss
from core.tabs import prewarm, show

QUERY = "playwright browser automation"


def run(bot) -> None:
    bot.goto("https://www.google.com", read_seconds=1.0)

    clicked = dismiss(bot.page, os_click=True)
    print("[task] consent banner:",
          f"dismissed via '{clicked['text']}'" if clicked else "not present")

    box = 'textarea[name="q"], input[name="q"]'
    if not bot.exists(box, timeout=8000):
        bot.goto(f"https://www.google.com/search?q={QUERY.replace(' ', '+')}",
                 read_seconds=2.0)
        dismiss(bot.page, os_click=True)
    else:
        bot.type(box, QUERY, submit=True)
    bot.read(2.0)

    slow = [
        "https://yandex.com/images/search?rpt=imageview&url=https%3A%2F%2Fthumb.wikimedia.org%2Fwikipedia%2Fcommons%2Fthumb%2F7%2F74%2FTaj_Mahal%252C_Agra%252C_India_edit2.jpg%2F960px-Taj_Mahal%252C_Agra%252C_India_edit2.jpg",
        "https://duckduckgo.com/?q=headed+chrome+automation",
    ]
    tabs = prewarm(bot.page.context, slow)
    show(tabs[0])
    bot.read(2.0)
    bot.screenshot("consent_demo_done")
