"""Smoke test task: basic bot API on a stable page."""


def run(bot) -> None:
    bot.goto("https://example.com", read_seconds=1.0)
    print("[test] title:", bot.page.title())
    print("[test] has body text:", len(bot.page.evaluate("document.body.innerText")) > 0)
