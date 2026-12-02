"""Keep-alive + health task: for systemd / Docker always-on nodes.

Loops forever: browses, keeps the session warm. The live sharing link stays up
so a human can jump in any time.
"""
import time


def run(bot) -> None:
    n = 0
    while True:
        n += 1
        try:
            bot.goto("https://example.com", read_seconds=2.0)
            title = bot.page.title()
            print(f"[heartbeat] cycle {n}: page OK - {title}")
        except Exception as exc:
            print(f"[heartbeat] cycle {n} failed: {str(exc)[:100]}")
        time.sleep(60)
