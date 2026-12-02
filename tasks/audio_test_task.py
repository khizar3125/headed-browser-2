"""LOCAL ONLY test: solve_recaptcha_audio() against the mock audio frame."""


def run(bot) -> None:
    bot.goto("http://127.0.0.1:8788/audio_test.html", read_seconds=1.0)
    from core.free_solver import solve_recaptcha_audio
    ok = solve_recaptcha_audio(bot.page, max_rounds=2)
    print("[audio-test] solved:", ok)
    token = bot.page.evaluate(
        "() => (document.querySelector('textarea[name=g-recaptcha-response]')||{}).value || ''")
    print("[audio-test] token:", token)
    assert ok and token == "mock-token-123", "audio solver did not solve the mock"
