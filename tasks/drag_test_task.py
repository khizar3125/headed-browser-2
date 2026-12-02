"""LOCAL ONLY test: drag_slider overshoot-and-correct runs without error."""


def run(bot) -> None:
    bot.goto("http://127.0.0.1:8788/challenge.html", read_seconds=1.0)
    from core.free_solver import drag_slider
    ok = drag_slider(bot.page, "#submit", 60)
    print("[drag-test] drag_slider returned:", ok)
    assert ok, "drag_slider failed"
    print("[drag-test] PASS")
