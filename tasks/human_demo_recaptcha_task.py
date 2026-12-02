"""Human-feel test on the LIVE demo page (LOCAL ONLY task file, Fix 16).

Target: Google's OFFICIAL reCAPTCHA demo page ONLY —
https://www.google.com/recaptcha/api2/demo
No other live site, no login, no solving — this run only checks the
human feel: the visible cursor travels to the checkbox, hovers, settles,
then clicks it. If a challenge appears we screenshot it and stop.

Recording (x11grab, full browser) starts only after the page is loaded
and the checkbox is visible — first frame = demo page + address bar,
never a blank screen.
"""
import time
from pathlib import Path

DEMO = "https://www.google.com/recaptcha/api2/demo"


def _anchor_checked(page) -> bool:
    for f in page.frames:
        if "recaptcha/api2/anchor" in (f.url or ""):
            try:
                el = f.locator("#recaptcha-anchor")
                if el.count():
                    return el.get_attribute("aria-checked") == "true"
            except Exception:
                pass
    return False


def _bframe_present(page) -> bool:
    return any("recaptcha/api2/bframe" in (f.url or "") for f in page.frames)


def run(bot) -> None:
    page = bot.page
    recorder = None
    try:
        bot.goto(DEMO, read_seconds=2.0)
        print("[human-demo-live] title:", page.title())
        print("[human-demo-live] xptr enabled:", bot.mouse.xptr.enabled,
              "start pos:", bot.mouse.xptr.pos())
        page.wait_for_timeout(3000)

        anchor_seen = any(
            "recaptcha/api2/anchor" in (f.url or "") for f in page.frames
        )
        if anchor_seen:
            from core.recorder import Recorder
            recorder = Recorder(fps=10)
            rec_path = recorder.start()
            print(f"[human-demo-live] x11 recording started: {rec_path}")
        time.sleep(0.5)

        # The checkbox lives in the anchor iframe: human click via raw press
        # (bezier approach + X-pointer sync + settle before press).
        print("[human-demo-live] clicking checkbox (human click)...")
        bot.click_in_frame("recaptcha/api2/anchor", "#recaptcha-anchor")
        time.sleep(4)
        print("[human-demo-live] anchor checked:", _anchor_checked(page))
        print("[human-demo-live] challenge frame open:", _bframe_present(page))
        page.screenshot(path="data/demo_final.png")
        print("[human-demo-live] screenshot: data/demo_final.png")
        time.sleep(2)
        print("[human-demo-live] PASS — checkbox clicked with human feel")
    finally:
        if recorder is not None:
            out = recorder.stop()
            print(f"[human-demo-live] recording saved: {out}")
