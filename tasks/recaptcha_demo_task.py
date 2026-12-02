"""Live reCAPTCHA demo test (LOCAL ONLY task file).

Target: Google's OFFICIAL reCAPTCHA demo page ONLY —
https://www.google.com/recaptcha/api2/demo
No other live site, no login, no real service.

Flow: open demo -> click "I'm not a robot" human-like ->
if a challenge appears, try the FREE audio solver ->
if that fails, switch to the image challenge and save an agent-vision
pack (no manual-takeover wait).

Recording (FIX 14): the full-browser x11grab recording starts ONLY once
the demo page is loaded and the checkbox is visible — never on a blank /
new-tab screen. First frame = demo page + address bar + tabs.
"""

import time
from pathlib import Path

from core.captcha import detect_challenge
from core.free_solver import (
    save_agent_pack,
    solve_recaptcha_audio,
    try_image_challenge,
)

DEMO = "https://www.google.com/recaptcha/api2/demo"


def _token(page) -> bool:
    try:
        return bool(page.evaluate(
            "() => { const e = document.querySelector"
            "('textarea[name=g-recaptcha-response]');"
            " return !!(e && e.value); }"
        ))
    except Exception:
        return False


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
        print("[demo] title:", page.title())
        print("[demo] detect:", detect_challenge(page))
        page.wait_for_timeout(3000)

        # FIX 14: start the full-browser (x11grab) recording ONLY once the
        # demo page is loaded and the checkbox is visible — so the recording
        # never opens on a blank / new-tab screen.
        anchor_seen = any(
            "recaptcha/api2/anchor" in (f.url or "") for f in page.frames
        )
        if anchor_seen:
            try:
                from core.recorder import Recorder

                recorder = Recorder(fps=10)
                rec_path = recorder.start()
                print(f"[demo] x11 recording started (page loaded): {rec_path}")
            except Exception as exc:
                print("[demo] recorder start failed:", exc)
                recorder = None
        else:
            print("[demo] anchor not seen after load — recording NOT started")

        clicked = False
        for f in page.frames:
            if "recaptcha/api2/anchor" in (f.url or ""):
                print("[demo] anchor frame found")
                try:
                    box = f.locator("#recaptcha-anchor").bounding_box()
                    print("[demo] checkbox box:", box)
                    if box:
                        x = box["x"] + box["width"] / 2
                        y = box["y"] + box["height"] / 2
                        page.mouse.move(x - 40, y - 20)
                        page.wait_for_timeout(400)
                        page.mouse.move(x, y, steps=8)
                        page.wait_for_timeout(300)
                        page.mouse.click(x, y)
                        clicked = True
                except Exception as exc:
                    print("[demo] checkbox click error:", exc)
                break
        print("[demo] checkbox clicked:", clicked)

        solved = False
        challenge = False
        for i in range(10):
            page.wait_for_timeout(2000)
            if _token(page) or _anchor_checked(page):
                solved = True
                break
            if _bframe_present(page):
                challenge = True
                print(f"[demo] challenge frame appeared after {(i + 1) * 2}s")
                break
        print("[demo] solved after checkbox:", solved,
              "| challenge appeared:", challenge)

        if solved:
            print("[demo] RESULT: checkbox passed directly, no challenge shown")
        elif challenge:
            print("[demo] trying free audio solver (max 2 rounds)...")
            try:
                ok = solve_recaptcha_audio(page, max_rounds=2)
            except Exception as exc:
                ok = False
                print("[demo] audio solver error:", exc)
            print("[demo] audio solver returned:", ok)
            page.wait_for_timeout(3000)
            if _token(page):
                print("[demo] RESULT: audio challenge SOLVED")
            else:
                print("[demo] audio did not solve; saving agent-vision pack")
                pack = save_agent_pack(page, "demo_challenge")
                print("[demo] agent pack:", pack)
                # FIX 14: image-challenge route ready — switch to the grid
                # and save a pack with tiles, so an operator/agent can
                # solve it.
                img = try_image_challenge(page)
                if img is not None:
                    print("[demo] image challenge pack:", img.get("grid"),
                          "| tiles:", len(img.get("tiles", [])))
                else:
                    print("[demo] no image challenge available to switch to")
                print("[demo] RESULT: challenge NOT solved by free solvers "
                      "(vision pack saved, no human here to solve it)")
        else:
            print("[demo] RESULT: neither solved nor challenge after 20s wait")

        page.screenshot(path="data/demo_final.png")
        print("[demo] final detect:", detect_challenge(page))
        print("[demo] DONE")
    finally:
        if recorder is not None:
            out = recorder.stop()
            if out:
                stamp = time.strftime("%Y%m%d_%H%M%S")
                dest = Path(out).with_name(f"x11_fullbrowser_{stamp}.mp4")
                try:
                    Path(out).rename(dest)
                    print(f"[demo] full-browser recording saved: {dest}")
                except Exception as exc:
                    print(f"[demo] recording rename failed ({exc}): {out}")
