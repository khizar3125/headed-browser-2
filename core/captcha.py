"""CAPTCHA / human-verification handling — detect, try FREE solvers, else pause.

Solver chain (see README): free audio transcription + OCR live in
`core/free_solver.py`, and the AI-in-loop agent pack in `agent_solve.py`.
No paid service is used anywhere — this project is free-only by design.
When nothing solves it, automation pauses for a human in the visible
browser (or live viewer) and auto-resumes the moment the challenge clears.
"""
from __future__ import annotations

import os
import re
import time
from pathlib import Path

from patchright.sync_api import Page

CHALLENGE_SELECTORS = {
    "turnstile": 'iframe[src*="challenges.cloudflare.com"]',
    "hcaptcha": 'iframe[src*="hcaptcha.com"]',
    "recaptcha": 'iframe[src*="google.com/recaptcha"]',
    "funcaptcha": 'iframe[src*="funcaptcha.com"], iframe[src*="arkoselabs"]',
    "geetest": ".geetest_holder, iframe[src*='geetest']",
}

FRAME_NEEDLES = {
    "turnstile": "challenges.cloudflare.com",
    "hcaptcha": "hcaptcha.com",
    "recaptcha": "google.com/recaptcha",
    "funcaptcha": "funcaptcha.com",
    "geetest": "geetest",
}

SOLVE_WAIT = int(os.getenv("CAPTCHA_WAIT_SECONDS", "300"))


def detect_challenge(page: Page) -> str | None:
    """Return the active challenge kind, or None when the page is clean."""
    if "/sorry/" in (page.url or ""):
        return "google-sorry"
    # A solved Turnstile keeps its iframe on the page - trust the token, not the frame.
    try:
        if page.evaluate(
            "() => { const e = document.querySelector('[name=cf-turnstile-response]');"
            " return !!(e && e.value); }"
        ):
            return None
    except Exception:
        pass
    # Same for a solved reCAPTCHA: the anchor frame stays, the token is what counts.
    try:
        if page.evaluate(
            "() => { const e = document.querySelector('textarea[name=g-recaptcha-response]');"
            " return !!(e && e.value); }"
        ):
            return None
    except Exception:
        pass
    # hCaptcha also keeps its iframe after solving - trust the token fields.
    try:
        if page.evaluate(
            "() => { const e = document.querySelector('[name=h-captcha-response]');"
            " return !!(e && e.value); }"
        ):
            return None
    except Exception:
        pass
    for kind, sel in CHALLENGE_SELECTORS.items():
        try:
            if page.locator(sel).first.is_visible(timeout=1000):
                return kind
        except Exception:
            continue
    for kind, needle in FRAME_NEEDLES.items():
        for f in page.frames:
            if needle in (f.url or ""):
                return kind
    return None


def _bframe_open(page: Page) -> bool:
    """True only when a reCAPTCHA challenge frame (bframe) is actually open.

    The anchor frame ("I'm not a robot" checkbox) is present on every page
    that embeds reCAPTCHA — it is NOT a challenge. Only the bframe means a
    challenge is really showing.
    """
    return any("recaptcha/api2/bframe" in (f.url or "") for f in page.frames)


def ensure_clear(page: Page, timeout: int = SOLVE_WAIT) -> bool:
    """If a challenge is visible, try FREE solvers, else pause for a human solve.

    FIX 12 (Bug 2): this used to run on every page load (Bot.goto calls it)
    because detect_challenge() matches the reCAPTCHA anchor iframe. On the
    demo page it tried the audio solver before the checkbox was even
    clicked, then sat in the 300s manual-takeover wait — 300s wasted. Now
    a reCAPTCHA anchor with no open bframe is skipped immediately: there
    is no challenge to solve yet.
    """
    kind = detect_challenge(page)
    if not kind:
        return True
    if kind == "recaptcha" and not _bframe_open(page):
        print("[captcha] recaptcha anchor only, no challenge frame open — "
              "nothing to solve, skipping (no 300s wait).")
        return True
    print(f"[captcha] {kind} challenge detected.")
    if kind in ("recaptcha", "hcaptcha"):
        # Free audio solver is only for reCAPTCHA audio challenges; it
        # no-ops (False) when no audio frame is present.
        if kind == "recaptcha":
            try:
                from core.free_solver import solve_recaptcha_audio
                if solve_recaptcha_audio(page, max_rounds=2):
                    return True
            except Exception as exc:
                print(f"[captcha] audio solver error: {exc}")
    return manual_takeover(page, kind, timeout)


def manual_takeover(page: Page, kind: str, timeout: int = SOLVE_WAIT) -> bool:
    """Pause automation until a human solves the challenge.

    Every 6s a fresh screenshot is saved to `data/challenge/` so the operator
    (or a remote viewer via core/live.py) can see what the bot sees. The task
    auto-resumes as soon as the challenge clears.
    """
    print(f"[captcha] PAUSED: {kind} challenge — solve it yourself in the visible "
          f"browser window (or the live viewer). Screenshots: data/challenge/. "
          f"Waiting up to {timeout}s...")
    out = Path("data/challenge")
    out.mkdir(parents=True, exist_ok=True)
    round_no = 0
    deadline = time.time() + timeout
    last_shot = 0.0
    while time.time() < deadline:
        if not detect_challenge(page):
            print("[captcha] challenge clear. Automation resuming.")
            time.sleep(2)
            return True
        if time.time() - last_shot > 6:
            round_no += 1
            try:
                page.screenshot(path=str(out / f"wait_{round_no:03d}.png"))
            except Exception:
                pass
            last_shot = time.time()
        time.sleep(2)
    print("[captcha] timeout — challenge is still visible.")
    return False
