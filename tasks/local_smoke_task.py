"""Local smoke task (LOCAL ONLY, not part of the repo): solve the mock challenge."""


def run(bot) -> None:
    bot.goto("http://127.0.0.1:8788/challenge.html", read_seconds=1.0)
    print("[local-task] title:", bot.page.title())
    from core.captcha import detect_challenge
    print("[local-task] detect:", detect_challenge(bot.page))
    bot.click(".tile >> nth=0")
    bot.click(".tile >> nth=4")
    bot.click(".tile >> nth=8")
    bot.click("#submit")
    bot.page.wait_for_timeout(1000)
    solved = bot.page.locator("#result.show").count() > 0
    print("[local-task] mock solved:", solved)
    assert solved, "mock challenge was not solved"
