#!/usr/bin/env python3
"""AI-in-loop challenge solver — toolkit for the operator (AI agent).

When a task gets stuck on a challenge (`ensure_clear` keeps polling and fresh
screenshots keep arriving in `data/challenge/`), the operator runs this CLI in
parallel to solve the puzzle:

    python3 agent_solve.py status                     # detect + screenshots + tile-map
    python3 agent_solve.py recaptcha --tiles 4,5      # reCAPTCHA image grid + Verify
    python3 agent_solve.py hcaptcha --tiles 2,6       # hCaptcha image grid + Submit
    python3 agent_solve.py grid --grid ".tile" --tiles 1,5 --submit   # any custom grid
    python3 agent_solve.py rotate --angle 120         # AWS/rotate puzzle (slider drag)
    python3 agent_solve.py slider --px 180            # slider captcha (dx pixels)
    python3 agent_solve.py click --x 700 --y 420      # any absolute human click
    python3 agent_solve.py audio                      # run the reCAPTCHA audio solver
    python3 agent_solve.py reload                     # new challenge (reload / Try Again)
    python3 agent_solve.py type "AB12" --input "#captcha-input"   # text captcha

Workflow (for an AI agent):
1. Run `status` -> inspect `data/challenge/latest_*.png` with your own vision
   (+ `data/challenge/pack.json` has tile boxes and the prompt text).
2. Decide the correct tiles/answer and click/type with the commands above.
3. Verify with `status` again; if wrong, `reload` and take the next round.
As soon as the challenge clears, the background task resumes by itself.

Tile numbers are 1-based (row-major, top-left = 1).
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from patchright.sync_api import sync_playwright

CDP_URL = "http://localhost:9222"
OUT_DIR = Path("data/challenge")
OUT_DIR.mkdir(parents=True, exist_ok=True)

sys.path.insert(0, str(Path(__file__).parent))


def connect(page_hint: str = ""):
    pw = sync_playwright().start()
    chrome = pw.chromium.connect_over_cdp(CDP_URL)
    ctx = chrome.contexts[0]
    page = None
    if ctx.pages:
        if page_hint:
            for p in ctx.pages:
                if page_hint in (p.url or ""):
                    page = p
                    break
        if page is None:
            from core.captcha import detect_challenge
            for p in reversed(ctx.pages):
                try:
                    if detect_challenge(p):
                        page = p
                        break
                except Exception:
                    continue
        page = page or ctx.pages[-1]
    else:
        page = ctx.new_page()
    return pw, chrome, page


def challenge_frame(page, needle):
    for f in page.frames:
        if needle in (f.url or ""):
            return f
    return None


def detect(page):
    # Prefer the core detector: it trusts solved-state tokens, so a cleared
    # widget (which keeps its iframe around) is not reported as unsolved.
    try:
        from core.captcha import detect_challenge
        kind = detect_challenge(page)
        if kind:
            return kind
    except Exception:
        pass
    url = page.url or ""
    if "/sorry/" in url:
        return "google-sorry"
    for needle, kind in [
        ("challenges.cloudflare.com", "turnstile"),
        ("hcaptcha.com/captcha/v1", "hcaptcha"),
        ("google.com/recaptcha", "recaptcha"),
        ("funcaptcha.com", "funcaptcha"),
        ("arkoselabs", "funcaptcha"),
        ("geetest", "geetest"),
    ]:
        if challenge_frame(page, needle):
            return kind
    return None


def _human_click(page, x, y):
    # Raw CDP press: works inside challenge iframes that intercept pointer
    # events (breaks Playwright's hit-tested clicks) and on touch-emulated pages.
    from core.free_solver import raw_press
    raw_press(page, x, y)


def save_status(page, label="status"):
    try:
        from core.free_solver import save_agent_pack
        return save_agent_pack(page, label)
    except Exception:
        page.screenshot(path=str(OUT_DIR / f"{label}_page.png"))
        info = {"kind": detect(page), "url": page.url[:100], "tiles": []}
        (OUT_DIR / "pack.json").write_text(json.dumps(info, indent=2))
        return info


def _frame_tiles(frame, selector):
    return frame.evaluate(
        """sel => [...document.querySelectorAll(sel)].map(t => {
            const r = t.getBoundingClientRect();
            return {x: r.x, y: r.y, w: r.width, h: r.height};})""",
        selector,
    )


def click_tiles(page, grid: str, tiles_1based, submit: bool, submit_selector: str = "") -> None:
    """Click tiles. `grid` = recaptcha | hcaptcha | any CSS selector."""
    frame_needle = {
        "recaptcha": "recaptcha/api2/bframe",
        "hcaptcha": "hcaptcha.com/captcha/v1",
    }.get(grid)
    if frame_needle:
        f = challenge_frame(page, frame_needle)
        fe = f.frame_element()
        fbox = fe.bounding_box()
        sel = {
            "recaptcha": ".rc-imageselect-tile",
            "hcaptcha": ".task-image, .challenge-answer .image",
        }.get(grid, grid)
        local = _frame_tiles(f, sel)
        for idx in tiles_1based:
            if idx > len(local):
                continue
            t = local[idx - 1]
            ax, ay = fbox["x"] + t["x"] + t["w"] / 2, fbox["y"] + t["y"] + t["h"] / 2
            _human_click(page, ax, ay)
            time.sleep(0.6)
        if submit:
            _submit_frame(page, grid, f, fbox)
    else:
        sel = grid if (grid.startswith(".") or grid.startswith("#") or grid.startswith("[")) else None
        if not sel:
            print(f"unknown grid: {grid}")
            return
        loc = page.locator(sel)
        n = loc.count()
        for idx in tiles_1based:
            if idx > n:
                continue
            box = loc.nth(idx - 1).bounding_box()
            if not box:
                continue
            _human_click(page, box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
            time.sleep(0.6)
        if submit:
            btn = page.locator(submit_selector or 'button:has-text("Submit")').first
            box = btn.bounding_box()
            if box:
                _human_click(page, box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)


def _submit_frame(page, grid, f, fbox):
    sel = {
        "recaptcha": "#recaptcha-verify-button",
        "hcaptcha": ".button-submit",
    }.get(grid)
    if not sel:
        return
    try:
        btn = f.evaluate(
            """sel => { const b = document.querySelector(sel);
                if (!b) return null; const r = b.getBoundingClientRect();
                return {x: r.x, y: r.y, w: r.width, h: r.height}; }""",
            sel,
        )
        if btn:
            time.sleep(0.4)
            _human_click(page, fbox["x"] + btn["x"] + btn["w"] / 2, fbox["y"] + btn["y"] + btn["h"] / 2)
    except Exception as exc:
        print(f"submit fail: {exc}")


def reload_challenge(page):
    kind = detect(page)
    frame_needle = {
        "recaptcha": "recaptcha/api2/bframe",
        "hcaptcha": "hcaptcha.com/captcha/v1",
    }.get(kind)
    if frame_needle:
        f = challenge_frame(page, frame_needle)
        fe = f.frame_element()
        fbox = fe.bounding_box()
        sel = "#recaptcha-reload, .rc-button-reload" if kind == "recaptcha" else ".button-refresh"
        rb = f.evaluate(
            """sel => { const b = document.querySelector(sel);
                if (!b) return null; const r = b.getBoundingClientRect();
                return {x: r.x, y: r.y, w: r.width, h: r.height}; }""",
            sel,
        )
        if rb:
            _human_click(page, fbox["x"] + rb["x"] + rb["w"] / 2, fbox["y"] + rb["y"] + rb["h"] / 2)
            time.sleep(3)
            return
    for name in ["Try Again", "Reload", "Refresh", "Get a new challenge"]:
        btn = page.get_by_role("button", name=name)
        if btn.count():
            box = btn.first.bounding_box()
            if box:
                _human_click(page, box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
                time.sleep(3)
                return
    time.sleep(2)


def run_audio(page):
    from core.free_solver import solve_recaptcha_audio
    ok = solve_recaptcha_audio(page, max_rounds=4)
    print("audio solver:", "clear" if ok else "not solved")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=[
        "status", "recaptcha", "hcaptcha", "grid", "rotate", "slider",
        "click", "audio", "reload", "type",
    ])
    ap.add_argument("--tiles", default="", help="1-based tile numbers, e.g. '2,7'")
    ap.add_argument("--grid", default="", help="custom grid CSS selector (grid command)")
    ap.add_argument("--submit", action="store_true", help="also click submit after the tiles")
    ap.add_argument("--submit-selector", default="", help="custom submit button selector")
    ap.add_argument("--angle", type=float, default=0, help="rotate: degrees (clockwise positive)")
    ap.add_argument("--px", type=float, default=0, help="slider: drag distance in px")
    ap.add_argument("--handle", default="", help="slider/rotate handle selector")
    ap.add_argument("--x", type=float, default=0, help="click: absolute x")
    ap.add_argument("--y", type=float, default=0, help="click: absolute y")
    ap.add_argument("--tab", default="", help="URL substring to pick the target tab (with multiple tabs)")
    ap.add_argument("--text", default="", help="answer for the type command")
    ap.add_argument("--input", default="", help="text captcha input selector")
    args = ap.parse_args()

    pw, chrome, page = connect(args.tab)
    try:
        if args.command == "status":
            info = save_status(page, "latest")
            print(json.dumps(info, indent=2))
        elif args.command in ("recaptcha", "hcaptcha", "grid"):
            grid = args.grid or args.command
            tiles = [int(t) for t in args.tiles.split(",") if t.strip()]
            click_tiles(page, grid, tiles, submit=args.submit, submit_selector=args.submit_selector)
            time.sleep(3)
            info = save_status(page, "after_round")
            print("kind now:", info["kind"], "| solved:", info["kind"] is None)
        elif args.command == "rotate":
            from core.free_solver import drag_slider
            handle = args.handle or ".aws-slider-handle, .slider, .geetest_slider_button"
            dx = args.angle / 360.0 * 260.0
            ok = drag_slider(page, handle, dx)
            time.sleep(2)
            info = save_status(page, "after_round")
            print("drag:", ok, "| kind now:", info["kind"])
        elif args.command == "slider":
            from core.free_solver import drag_slider
            handle = args.handle or ".slider, .btn_slide, .geetest_slider_button, .aws-slider-handle"
            ok = drag_slider(page, handle, args.px)
            time.sleep(2)
            info = save_status(page, "after_round")
            print("drag:", ok, "| kind now:", info["kind"])
        elif args.command == "click":
            _human_click(page, args.x, args.y)
            time.sleep(2)
            save_status(page, "after_click")
            print(f"clicked {args.x},{args.y}")
        elif args.command == "audio":
            run_audio(page)
            save_status(page, "after_audio")
        elif args.command == "reload":
            reload_challenge(page)
            info = save_status(page, "after_reload")
            print("reloaded; kind:", info["kind"])
        elif args.command == "type":
            inp = page.locator(args.input).first
            inp.fill(args.text)
            page.keyboard.press("Enter")
            time.sleep(2)
            print("typed:", args.text)
    finally:
        chrome.close()
        pw.stop()


if __name__ == "__main__":
    main()
