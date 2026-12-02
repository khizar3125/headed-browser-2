"""Video recording task v3 (LOCAL ONLY) — webkay only, slow and complete.

Why v3: the amiunique demo errored live ("Error !!!"), so the video uses
webkay alone for both demo segments (its page visibly lists screen size,
OS, browser, CPU cores, battery — exactly what the voiceover claims).
v2's X-typing failed on later navigations: set_input_focus hit a
non-viewable window (BadMatch). v3 clicks the OMNIBOX directly with the
real X pointer (screen coords ~600,68) — a real click focuses both the
window and the omnibox — then types the URL. goto() fallback + URL
verification stay, so a silent blank run can never pass.

Public demo page ONLY: https://webkay.robinlinus.com/ (no login, no
personal data). The page shows the VM's egress IP in its Connection
section — the edit will cut before that section.
Recording (x11grab, full browser) starts only after the page is loaded.
"""
import json
import random
import time
from pathlib import Path

WEBKAY = "https://webkay.robinlinus.com/"
SETTINGS = "chrome://settings/privacy"


def _xtype_url(bot, url: str, expect_host: str, timeout: float = 25.0) -> bool:
    """Type a URL into the address bar with REAL X input events."""
    try:
        from Xlib import X, XK
        from Xlib.display import Display
        from Xlib.ext import xtest
    except Exception as exc:
        print(f"[webkay] Xlib unavailable ({exc}) — goto fallback")
        bot.goto(url, read_seconds=2.0)
        return expect_host in (bot.page.url or "")

    disp = Display()
    page = bot.page

    def kc(sym: str) -> int:
        ks = ord(sym) if len(sym) == 1 else XK.string_to_keysym(sym)
        return disp.keysym_to_keycode(ks)

    def press(sym: str, shift: bool = False) -> None:
        # FIX: KeyPress+KeyRelease back-to-back with no delay was swallowed
        # for Return (verified: Return DID navigate, just slowly — the press
        # needs a real hold time). Hold each key ~80ms, explicit timestamp.
        k = kc(sym)
        s = kc("Shift_L") if shift else 0
        if shift:
            xtest.fake_input(disp, X.KeyPress, s, X.CurrentTime)
        xtest.fake_input(disp, X.KeyPress, k, X.CurrentTime)
        disp.flush()
        time.sleep(0.08)
        xtest.fake_input(disp, X.KeyRelease, k, X.CurrentTime)
        if shift:
            xtest.fake_input(disp, X.KeyRelease, s, X.CurrentTime)
        disp.flush()

    # Focus: only TOP-LEVEL, viewable windows count for SetInputFocus.
    try:
        root = disp.screen().root
        cands = [w for w in root.query_tree().children
                 if w.get_attributes().map_state == X.IsViewable]
        for w in cands:
            try:
                name = w.get_wm_name() or ""
            except Exception:
                name = ""
            if "Chrome" in name or "Chromium" in name:
                w.set_input_focus(X.RevertToParent, X.CurrentTime)
                disp.flush()
                print("[webkay] X focus set to Chrome window")
                break
    except Exception as exc:
        print(f"[webkay] WARNING: X focus failed ({exc})")

    # Real X click on the omnibox (600,68): focuses window + omnibox,
    # selects the current URL text. Then type the new URL over it.
    xtest.fake_input(disp, X.MotionNotify, x=600, y=68)
    disp.flush()
    time.sleep(0.3)
    xtest.fake_input(disp, X.ButtonPress, 1)
    xtest.fake_input(disp, X.ButtonRelease, 1)
    disp.flush()
    time.sleep(0.6)
    # Ctrl+L as backup in case the click did not select the URL.
    ctrl, lkc = kc("Control_L"), kc("l")
    xtest.fake_input(disp, X.KeyPress, ctrl)
    xtest.fake_input(disp, X.KeyPress, lkc)
    xtest.fake_input(disp, X.KeyRelease, lkc)
    xtest.fake_input(disp, X.KeyRelease, ctrl)
    disp.flush()
    time.sleep(0.5)

    shifted = set(':+?<>\"{}|~!@#$%^&*()_')
    for ch in url:
        press(ch, shift=(ch.isupper() or ch in shifted))
        time.sleep(random.uniform(0.04, 0.10))
    time.sleep(0.4)
    press("Return")
    deadline = time.time() + timeout
    while time.time() < deadline:
        if expect_host in (page.url or ""):
            return True
        time.sleep(0.5)
    # First Return may have been swallowed while suggestions loaded —
    # press Return once more before giving up on typing.
    print("[webkay] retrying Return...")
    press("Return")
    deadline = time.time() + 15
    while time.time() < deadline:
        if expect_host in (page.url or ""):
            return True
        time.sleep(0.5)
    print(f"[webkay] X-typed URL did NOT land ({page.url!r}) — goto fallback")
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
        print(f"[webkay] {label} (t={t})")

    try:
        # Pre-load webkay (not recorded) so the recording's first frame is
        # the demo page + address bar, never a blank screen.
        print("[webkay] opening webkay (X-typed)...")
        ok = _xtype_url(bot, WEBKAY, "webkay.robinlinus.com")
        print("[webkay] landed:", ok, "| url:", page.url, "| title:", page.title())
        assert ok, "webkay did not load"
        page.wait_for_timeout(4000)
        page.screenshot(path="data/video_shot_webkay2.png")

        from core.recorder import Recorder
        recorder = Recorder(fps=10)
        rec_path = recorder.start()
        t0[0] = time.time()
        print(f"[webkay] x11 recording started: {rec_path}")
        mark("webkay loaded, recording started")
        time.sleep(1.0)

        # Slow human read: top (Location/Software), then scroll gently
        # through CPU / Display / Battery. STOP before the Connection
        # section (it shows the VM egress IP — not for the video).
        mark("reading top: Location + Software")
        bot.read(8.0)
        bot.scroll(350)
        time.sleep(1.5)
        mark("reading Software + CPU")
        bot.read(7.0)
        bot.scroll(350)
        time.sleep(1.5)
        mark("reading Display + Battery")
        bot.read(7.0)
        page.screenshot(path="data/video_shot_webkay2_scrolled.png")
        time.sleep(1.0)

        # Hover a Prevention link so the cursor rests on real content.
        try:
            bot.hover("text=NoScript")
            mark("hover NoScript prevention link")
        except Exception as exc:
            print(f"[webkay] hover skipped ({exc})")
        time.sleep(1.0)

        # ON CAMERA: type the settings URL in the address bar (human typing
        # + I-beam visible) and read the Privacy settings page.
        mark("typing chrome settings URL in address bar (on camera)")
        ok = _xtype_url(bot, SETTINGS, "chrome://settings")
        print("[webkay] settings landed:", ok, "| url:", page.url, "| title:", page.title())
        if not ok:
            print("[webkay] WARNING: settings page did not load")
        page.wait_for_timeout(3000)
        page.screenshot(path="data/video_shot_settings2.png")
        mark("reading privacy settings")
        bot.read(8.0)
        bot.scroll(300)
        time.sleep(1.0)

        mark("done — idle drift")
        bot.mouse.drift(1.5)
        print("[webkay] PASS")
    finally:
        if recorder is not None:
            out = recorder.stop()
            print(f"[webkay] recording saved: {out}")
        Path("data/video_webkay_actions.json").write_text(json.dumps(actions, indent=2))
        print("[webkay] action log:", actions)
