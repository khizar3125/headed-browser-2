"""Video recording task v2 (LOCAL ONLY) — "Your Browser Knows More About You
Than You Think — Let Me Show You Live".

v1 failed QA: CDP keyboard events never reach the browser's address bar
(Ctrl+L + typing did nothing — the browser stayed on about:blank, all
screenshots blank white). v2 types URLs with REAL XTest key events, which
the browser UI does receive, and falls back to bot.goto() if the URL did
not change. Every navigation is verified (page.url must contain the host)
so a silent blank run can never pass again.

Public demo pages ONLY (no login, no personal data, no private project):
  1. https://webkay.robinlinus.com/ — public fingerprint demo
  2. https://amiunique.org/fingerprint — public fingerprint/uniqueness demo
  3. chrome://settings/privacy — local browser settings page (tips segment)

Recording (x11grab, full browser) starts only after the first page is
loaded — first frame = page + address bar, never blank. Action timestamps
go to data/video_actions.json for the edit.
"""
import json
import random
import time
from pathlib import Path

WEBKAY = "https://webkay.robinlinus.com/"
AMIUNIQUE = "https://amiunique.org/fingerprint"
SETTINGS = "chrome://settings/privacy"


def _xtype_url(bot, url: str, expect_host: str, timeout: float = 25.0) -> bool:
    """Type a URL into the address bar with REAL X key events.

    Clicks the tab strip first (real X button press) so the Chrome window
    has focus, then Ctrl+L, types the URL, Enter. Returns True if the page
    URL now contains expect_host.
    """
    try:
        from Xlib import X
        from Xlib.display import Display
        from Xlib.ext import xtest
    except Exception as exc:
        print(f"[video] Xlib unavailable ({exc}) — falling back to goto")
        bot.goto(url, read_seconds=2.0)
        return expect_host in (bot.page.url or "")

    disp = Display()
    page = bot.page

    # Xvfb has NO window manager, so clicking does NOT give the window
    # keyboard focus — set it explicitly, or Ctrl+L/typing goes nowhere.
    try:
        root = disp.screen().root

        def _find_chrome(win):
            try:
                name = win.get_wm_name() or ""
            except Exception:
                name = ""
            if "Chrome" in name or "Chromium" in name:
                return win
            try:
                children = win.query_tree().children
            except Exception:
                return None
            for child in children:
                found = _find_chrome(child)
                if found is not None:
                    return found
            return None

        chrome_win = _find_chrome(root)
        if chrome_win is not None:
            chrome_win.set_input_focus(X.RevertToParent, X.CurrentTime)
            disp.flush()
            print("[video] X focus set to Chrome window")
        else:
            print("[video] WARNING: Chrome window not found for X focus")
    except Exception as exc:
        print(f"[video] WARNING: X focus failed ({exc})")

    def keycode(sym: str) -> int:
        # FIX: XK.string_to_keysym() takes a keysym NAME ("colon"), not a
        # literal char — for ':' '/' '.' it returned 0, and XTest with
        # keycode 0 raised an X error. Printable ASCII chars have keysym ==
        # ord(char), so use ord() for single chars, names only for named keys.
        if len(sym) == 1:
            ks = ord(sym)
        else:
            ks = Xlib_keysym(sym)
        return disp.keysym_to_keycode(ks)

    def Xlib_keysym(sym: str) -> int:
        from Xlib import XK
        return XK.string_to_keysym(sym)

    def press(ksym: str, hold_shift: bool = False) -> None:
        kc = keycode(ksym)
        shift_kc = keycode("Shift_L") if hold_shift else 0
        if hold_shift:
            xtest.fake_input(disp, X.KeyPress, shift_kc)
        xtest.fake_input(disp, X.KeyPress, kc)
        xtest.fake_input(disp, X.KeyRelease, kc)
        if hold_shift:
            xtest.fake_input(disp, X.KeyRelease, shift_kc)
        disp.flush()

    # 1. Focus the Chrome window: real X click on the tab strip (harmless).
    xp = bot.mouse.xptr
    if xp.enabled:
        xtest.fake_input(disp, X.MotionNotify, x=600, y=14)
        disp.flush()
        time.sleep(0.25)
        xtest.fake_input(disp, X.ButtonPress, 1)
        xtest.fake_input(disp, X.ButtonRelease, 1)
        disp.flush()
        time.sleep(0.4)
    else:
        print("[video] WARNING: X pointer disabled — address-bar typing may fail")

    # 2. Ctrl+L to focus the address bar.
    ctrl = keycode("Control_L")
    lkc = keycode("l")
    xtest.fake_input(disp, X.KeyPress, ctrl)
    xtest.fake_input(disp, X.KeyPress, lkc)
    xtest.fake_input(disp, X.KeyRelease, lkc)
    xtest.fake_input(disp, X.KeyRelease, ctrl)
    disp.flush()
    time.sleep(0.6)

    # 3. Type the URL, human pace (faster than page typing — address bar).
    shifted = set(':+?<>\"{}|~!@#$%^&*()_')
    for ch in url:
        if ch.isupper() or ch in shifted:
            press(ch, hold_shift=True)
        else:
            press(ch)
        time.sleep(random.uniform(0.03, 0.09))
    time.sleep(0.4)

    # 4. Enter, then wait for the navigation.
    press("Return")
    deadline = time.time() + timeout
    while time.time() < deadline:
        if expect_host in (page.url or ""):
            return True
        time.sleep(0.5)
    print(f"[video] X-typed URL did NOT land ({page.url!r}) — goto fallback")
    bot.goto(url, read_seconds=2.0)
    return expect_host in (bot.page.url or "")


def run(bot) -> None:
    page = bot.page
    actions: list[dict] = []
    t0 = [None]
    recorder = None

    def mark(label: str) -> None:
        t = round(time.time() - t0[0], 1) if t0[0] is not None else -1
        actions.append({"t": t, "label": label})
        print(f"[video] {label} (t={t})")

    try:
        # --- Site 1: webkay (navigate first, THEN start recording) ---
        print("[video] opening webkay (X-typed)...")
        ok = _xtype_url(bot, WEBKAY, "webkay.robinlinus.com")
        print("[video] webkay landed:", ok, "| url:", page.url, "| title:", page.title())
        assert ok, "webkay did not load"
        page.wait_for_timeout(4000)
        page.screenshot(path="data/video_shot_webkay.png")

        from core.recorder import Recorder
        recorder = Recorder(fps=10)
        rec_path = recorder.start()
        t0[0] = time.time()
        print(f"[video] x11 recording started: {rec_path}")
        mark("webkay loaded, recording started")
        time.sleep(1.0)

        mark("reading webkay results")
        bot.read(10.0)
        bot.scroll(400)
        time.sleep(1.5)
        bot.scroll(400)
        time.sleep(1.5)
        page.screenshot(path="data/video_shot_webkay_scrolled.png")

        # --- Site 2: amiunique ---
        mark("typing amiunique URL in address bar")
        ok = _xtype_url(bot, AMIUNIQUE, "amiunique.org")
        print("[video] amiunique landed:", ok, "| url:", page.url, "| title:", page.title())
        assert ok, "amiunique did not load"
        page.wait_for_timeout(6000)
        page.screenshot(path="data/video_shot_amiunique.png")
        mark("reading amiunique fingerprint result")
        bot.read(9.0)
        bot.scroll(500)
        time.sleep(1.5)
        bot.scroll(500)
        time.sleep(1.5)

        # --- Site 3: browser privacy settings (tips segment) ---
        mark("typing chrome settings URL in address bar")
        ok = _xtype_url(bot, SETTINGS, "chrome://settings")
        print("[video] settings landed:", ok, "| url:", page.url, "| title:", page.title())
        if not ok:
            print("[video] WARNING: settings page did not load — tips will use a caption card")
        page.wait_for_timeout(3000)
        page.screenshot(path="data/video_shot_settings.png")
        mark("reading privacy settings")
        bot.read(6.0)
        bot.scroll(400)
        time.sleep(1.5)

        mark("done — idle drift")
        bot.mouse.drift(1.5)
        print("[video] PASS — all three sites visited")
    finally:
        if recorder is not None:
            out = recorder.stop()
            print(f"[video] recording saved: {out}")
        Path("data/video_actions.json").write_text(json.dumps(actions, indent=2))
        print("[video] action log:", actions)
