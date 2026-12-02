"""Interactive image-grid solve for the Google reCAPTCHA demo (LOCAL ONLY).

Target: Google's OFFICIAL reCAPTCHA demo page ONLY —
https://www.google.com/recaptcha/api2/demo
No other live site, no login, no real service.

Flow: open demo -> click "I'm not a robot" -> if a challenge appears,
switch to the image grid -> save screenshot + pack.json -> WAIT for the
operator/agent to write data/challenge/choice.json with the tile numbers
to click -> click them -> re-check the grid (new tiles may appear) ->
click Verify -> check the token. Up to 3 challenge rounds.

Recording (FIX 14): the full-browser x11grab recording starts ONLY once
the demo page is loaded and the checkbox is visible — never on a blank /
new-tab screen. First frame = demo page + address bar + tabs.

Choice file protocol (data/challenge/choice.json):
  {"round": <int>, "pass": <int>, "tiles": [<1-based tile numbers>],
   "verify": <bool>}   # verify=true -> click Verify after these tiles
"""

import json
import time
from pathlib import Path

from core.free_solver import save_agent_pack, solve_recaptcha_audio

DEMO = "https://www.google.com/recaptcha/api2/demo"
CHOICE = Path("data/challenge/choice.json")
NEED = Path("data/challenge/need_choice.json")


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
        if "recaptcha/api2/bframe" in (f.url or ""):
            continue
        if "recaptcha/api2/anchor" in (f.url or ""):
            try:
                el = f.locator("#recaptcha-anchor")
                if el.count():
                    return el.get_attribute("aria-checked") == "true"
            except Exception:
                pass
    return False


def _bframe(page):
    for f in page.frames:
        if "recaptcha/api2/bframe" in (f.url or ""):
            return f
    return None


def _prompt(frame) -> str:
    for sel in [".rc-imageselect-desc-wrapper",
                ".rc-imageselect-desc", "#rc-imageselect-desc"]:
        try:
            el = frame.locator(sel).first
            if el.count():
                t = el.inner_text(timeout=2000).strip().replace("\n", " ")
                if t:
                    return t
        except Exception:
            pass
    return ""


def _wait_choice(round_no, pass_no, timeout=150):
    """Wait for choice.json matching this round/pass. Returns dict or None."""
    if CHOICE.exists():
        CHOICE.unlink()
    deadline = time.time() + timeout
    while time.time() < deadline:
        if CHOICE.exists():
            try:
                d = json.loads(CHOICE.read_text())
            except Exception:
                time.sleep(1)
                continue
            if d.get("round") == round_no and d.get("pass") == pass_no:
                return d
        time.sleep(1)
    return None


def _click_tiles(page, tiles):
    clicked = []
    for t in tiles:
        try:
            cx, cy = t["x"] + t["w"] / 2, t["y"] + t["h"] / 2
            page.mouse.move(cx - 15, cy - 10)
            page.wait_for_timeout(150)
            page.mouse.move(cx, cy, steps=4)
            page.wait_for_timeout(150)
            page.mouse.click(cx, cy)
            clicked.append(t.get("n"))
            page.wait_for_timeout(400)
        except Exception as exc:
            print(f"[solve] tile click error {t.get('n')}: {exc}")
    return clicked


def _click_verify(frame) -> bool:
    # FIX 15: the 3x3 grid is tall — Playwright's normal click can time out
    # with "element is outside of the viewport" even though the button is
    # visible. Fall back to a force click, then a plain JS click.
    try:
        btn = frame.locator("#recaptcha-verify-button").first
        if btn.is_visible(timeout=3000):
            try:
                btn.click(timeout=4000)
                return True
            except Exception:
                pass
            try:
                btn.click(timeout=4000, force=True)
                return True
            except Exception:
                pass
    except Exception as exc:
        print("[solve] verify click error:", exc)
    try:
        return bool(frame.evaluate(
            "() => { const b = document.querySelector"
            "('#recaptcha-verify-button');"
            " if (b) { b.click(); return true; } return false; }"))
    except Exception as exc:
        print("[solve] verify JS click error:", exc)
    return False


def run(bot) -> None:
    page = bot.page
    recorder = None
    solved = False
    try:
        bot.goto(DEMO, read_seconds=2.0)
        print("[solve] title:", page.title())
        page.wait_for_timeout(3000)

        anchor_seen = any(
            "recaptcha/api2/anchor" in (f.url or "") for f in page.frames
        )
        if anchor_seen:
            try:
                from core.recorder import Recorder

                recorder = Recorder(fps=10)
                rec_path = recorder.start()
                print(f"[solve] x11 recording started (page loaded): {rec_path}")
            except Exception as exc:
                print("[solve] recorder start failed:", exc)
                recorder = None

        clicked = False
        for f in page.frames:
            if "recaptcha/api2/anchor" in (f.url or ""):
                try:
                    box = f.locator("#recaptcha-anchor").bounding_box()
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
                    print("[solve] checkbox click error:", exc)
                break
        print("[solve] checkbox clicked:", clicked)

        for i in range(10):
            page.wait_for_timeout(2000)
            if _token(page) or _anchor_checked(page):
                solved = True
                break
            if _bframe(page) is not None:
                print(f"[solve] challenge frame after {(i + 1) * 2}s")
                break
        if solved:
            print("[solve] RESULT: checkbox passed directly, no challenge")
            page.screenshot(path="data/demo_final.png")
            return

        frame = _bframe(page)
        if frame is None:
            print("[solve] RESULT: no challenge frame after 20s")
            page.screenshot(path="data/demo_final.png")
            return

        # If an audio challenge is showing, switch to the image grid.
        prompt = _prompt(frame)
        print("[solve] initial prompt:", prompt or "(none)")
        try:
            img_btn = frame.locator("#recaptcha-image-button").first
            if img_btn.is_visible(timeout=3000):
                print("[solve] switching audio -> image challenge")
                img_btn.click(timeout=5000)
                page.wait_for_timeout(3000)
                frame = _bframe(page) or frame
        except Exception as exc:
            print("[solve] image-button check:", exc)

        for round_no in range(1, 4):
            frame = _bframe(page)
            if frame is None:
                break
            prompt = _prompt(frame)
            print(f"[solve] ROUND {round_no} prompt: {prompt!r}")
            for pass_no in (1, 2):
                pack = save_agent_pack(page, f"round{round_no}_pass{pass_no}")
                tiles = pack.get("tiles", [])
                grid = pack.get("grid") or {}
                print(f"[solve] round {round_no} pass {pass_no}: "
                      f"{len(tiles)} tiles grid={grid} prompt={prompt!r}")
                NEED.write_text(json.dumps({
                    "round": round_no, "pass": pass_no,
                    "prompt": prompt, "grid": grid,
                    "tiles": len(tiles),
                    "shot": f"data/challenge/round{round_no}_pass{pass_no}_page.png",
                }, indent=1))
                print(f"[solve] WAITING for choice.json "
                      f"(round {round_no} pass {pass_no})...")
                choice = _wait_choice(round_no, pass_no)
                if choice is None:
                    print("[solve] no choice received in 150s — stopping")
                    page.screenshot(path="data/demo_final.png")
                    return
                want = set(choice.get("tiles") or [])
                by_n = {t.get("n"): t for t in tiles}
                picked = [by_n[n] for n in sorted(want) if n in by_n]
                print(f"[solve] choice tiles={sorted(want)} "
                      f"-> clicking {len(picked)}")
                _click_tiles(page, picked)
                page.wait_for_timeout(2500)
                if choice.get("verify"):
                    if _click_verify(frame):
                        print("[solve] Verify clicked")
                    page.wait_for_timeout(3000)
                    if _token(page) or _anchor_checked(page):
                        solved = True
                    break
                # not verifying yet: re-read grid (new tiles may have
                # replaced the clicked ones) and ask again on pass 2.
                frame = _bframe(page) or frame
                prompt = _prompt(frame) or prompt
            if solved:
                break
            # After verify: a fresh challenge may have appeared.
            page.wait_for_timeout(2000)
            if _token(page) or _anchor_checked(page):
                solved = True
                break
            if _bframe(page) is None:
                break
            print(f"[solve] round {round_no} done, not solved yet")

        page.screenshot(path="data/demo_final.png")
        if solved:
            print("[solve] RESULT: SOLVED — token present / checkbox checked")
        else:
            print("[solve] RESULT: NOT solved after image rounds; "
                  "trying audio once as backup")
            try:
                ok = solve_recaptcha_audio(page, max_rounds=1)
                print("[solve] audio backup returned:", ok)
            except Exception as exc:
                print("[solve] audio backup error:", exc)
            page.wait_for_timeout(3000)
            solved = _token(page) or _anchor_checked(page)
            print("[solve] RESULT after audio backup:",
                  "SOLVED" if solved else "NOT solved")
    finally:
        if recorder is not None:
            out = recorder.stop()
            if out:
                stamp = time.strftime("%Y%m%d_%H%M%S")
                dest = Path(out).with_name(f"x11_fullbrowser_{stamp}.mp4")
                try:
                    Path(out).rename(dest)
                    print(f"[solve] full-browser recording saved: {dest}")
                except Exception as exc:
                    print(f"[solve] recording rename failed ({exc}): {out}")
