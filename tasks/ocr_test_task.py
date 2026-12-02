"""LOCAL ONLY test: bot.ocr_captcha() on the local mock OCR page."""


def run(bot) -> None:
    bot.goto("http://127.0.0.1:8788/ocr_test.html", read_seconds=1.0)
    text = bot.ocr_captcha("#captcha-img", "#captcha-input")
    print("[ocr-test] recognised:", repr(text))
    bot.click("#check")
    bot.page.wait_for_timeout(800)
    out = bot.page.locator("#out").inner_text()
    print("[ocr-test] check result:", out)
    assert out == "OK", f"OCR answer wrong: {text!r}"
