"""Mobile Short — "Stop Charging Your Phone Like This" (LOCAL ONLY).
Pixel 7, dark Chrome, Fix 22 setup (real typing, ripples, menu, switcher).

Flow (public pages only, no login, SINGLE tab):
  google.com home (NTP window) -> tap search pill -> suggestions +
  Gboard keyboard, REAL per-key typing "lithiumbattery" -> Google results
  (dark) -> tap Wikipedia result -> wikipedia.org language page
  -> tap "English" (or skip if already on en.wikipedia.org) ->
  Lithium-ion battery article -> swipe/read -> nav BACK ->
  3-dot menu panel -> tab switcher (4 real cards) -> final swipe.

Search term is letters-only: the drawn Gboard has no space key
(KEYBOARD_ROWS has no " "), so "lithiumbattery" is typed as one word —
Google still returns the Lithium-ion battery Wikipedia result.

Run (see MOBILE_SETUP.md):
    DISPLAY=:99 CHROME_IGNORE_CERT_ERRORS=1 CHROME_FORCE_DARK=1 RECORD_DRAW_MOUSE=0 \\
      RECORD_SIZE=432x975 timeout 170 .venv/bin/python -u run.py \\
      --task tasks/mobile_shorts_battery_task.py --sandbox \\
      --device pixel-7 --proxy http://127.0.0.1:8888
Then convert with core/mobile_overlay.py --events/--cards, domain
en.wikipedia.org, --ripple light.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from core import touchlog

GOOGLE = "https://www.google.com/"
WIKI_HOME = "https://www.wikipedia.org/"
ARTICLE_URL = "https://en.m.wikipedia.org/wiki/Lithium-ion_battery"
QUERY = "lithiumbattery"
CARDS_DIR = Path("data/tab_cards")
NTP_SEARCH_PILL = (360.0, 393.0)
MENU_BUTTON = (672.0, 103.0)
TAB_BUTTON = (575.0, 103.0)
ARTICLE_CARD = (181.0, 511.0)  # card 0 centre in the Fix 21 grid


def _wait_url(bot, needle: str, timeout: float = 20.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if needle in (bot.page.url or ""):
            return True
        time.sleep(0.5)
    return False


def _stable_box(loc, tries: int = 5):
    prev = None
    none_runs = 0
    for _ in range(tries):
        box = loc.bounding_box()
        if box and prev and abs(box["y"] - prev["y"]) < 2 \
                and abs(box["x"] - prev["x"]) < 2:
            return box
        if box is None:
            none_runs += 1
            if none_runs >= 2:
                return None
        else:
            none_runs = 0
        prev = box
        time.sleep(0.7)
    return prev


def _visible_link(page, selectors):
    for sel in selectors:
        try:
            loc = page.locator(sel).first
            if loc.count() > 0:
                return loc
        except Exception:
            continue
    return None


def _dismiss_donation(page) -> None:
    for sel in ("text=CLOSE", "text=MAYBE LATER", "text=I already donated"):
        try:
            loc = page.locator(sel).first
            loc.wait_for(state="visible", timeout=1200)
            loc.click(timeout=1200)
            print(f"[battery] donation dismissed via {sel}")
            time.sleep(1.0)
            return
        except Exception:
            continue
    print("[battery] no donation banner to dismiss")


def _dark_mode(page) -> None:
    try:
        page.emulate_media(color_scheme="dark")
    except Exception as exc:
        print(f"[battery] emulate_media failed: {exc}")


def _brightness(path: Path) -> str:
    try:
        from PIL import Image
        im = Image.open(path).convert("L").resize((40, 80))
        mean = sum(im.getdata()) / (40 * 80)
        return f"{'DARK' if mean < 100 else 'LIGHT'} (mean {mean:.0f})"
    except Exception as exc:
        return f"unknown ({exc})"


def _shot(page, name: str) -> Path:
    p = CARDS_DIR / name
    page.screenshot(path=str(p))
    print(f"[battery] card shot {name}: {_brightness(p)}")
    return p


def run(bot) -> None:
    page = bot.page
    CARDS_DIR.mkdir(parents=True, exist_ok=True)
    cards: list[dict] = []

    # --- google.com home (before the recorder starts) ---
    print("[battery] opening", GOOGLE)
    landed = False
    for attempt in (1, 2):
        try:
            bot.goto(GOOGLE, read_seconds=2.0)
            landed = "google.com" in (page.url or "")
        except Exception as exc:
            print(f"[battery] goto attempt {attempt} failed: {exc}")
            landed = False
        if landed:
            break
        time.sleep(2.0)
    assert landed, f"did not land on google: {page.url!r}"
    _dark_mode(page)
    vp = page.evaluate("[window.innerWidth, window.innerHeight]")
    dpr = page.evaluate("window.devicePixelRatio")
    print(f"[battery] emulation: viewport {vp}, dpr {dpr}")
    assert vp[0] == 412 and dpr == 2.625, "emulation lost"
    try:
        page.add_style_tag(content=(
            "::-webkit-scrollbar{display:none!important;width:0!important;"
            "height:0!important}html{scrollbar-width:none!important}"))
    except Exception as exc:
        print(f"[battery] scrollbar-hide skipped: {exc}")
    _shot(page, "google.png")
    cards.append({"title": "Google", "domain": "google.com",
                  "image": "google.png", "favicon": ("G", (66, 133, 244))})

    from core.recorder import Recorder
    touchlog.start()
    recorder = Recorder(fps=10)
    rec_path = recorder.start()
    print(f"[battery] x11 recording started: {rec_path}")
    time.sleep(1.0)
    try:
        from core.xpointer import XPointer
        XPointer().move(0, 0)
        print("[battery] X pointer parked at (0,0)")
    except Exception as exc:
        print(f"[battery] pointer park skipped: {exc}")
    touchlog.domain("google.com")

    # --- 1. New Tab Page (drawn window, 3.5s) ---
    print("[battery] NTP window")
    touchlog.win_open("ntp")
    time.sleep(3.5)
    touchlog.win_close("ntp")

    # --- 2. Tap search pill -> suggestions + keyboard, type query ---
    print("[battery] tapping NTP search pill")
    touchlog.tap(*NTP_SEARCH_PILL, space="out")
    box = None
    for sel in ('textarea[name="q"]', 'input[name="q"]'):
        try:
            loc = page.locator(sel).first
            loc.wait_for(state="visible", timeout=5000)
            box = loc
            break
        except Exception:
            continue
    searched = False
    if box is not None:
        touchlog.win_open("suggest", query=QUERY)
        from core.mobile_overlay import key_center
        try:
            page.evaluate(
                "document.querySelector('textarea[name=q]').focus()")
        except Exception as exc:
            print(f"[battery] JS focus failed: {exc}")
            try:
                box.click(timeout=1500)
            except Exception as exc2:
                print(f"[battery] search box click failed: {exc2}")
        try:
            for ch in QUERY:
                cx, cy, w, h = key_center(ch)
                touchlog.key(ch, cx, cy, w, h)
                page.keyboard.press(ch)
                time.sleep(0.30)
            gcx, gcy, gw, gh = key_center("go")
            touchlog.key("go", gcx, gcy, gw, gh)
            page.keyboard.press("Enter")
            time.sleep(0.8)
        except Exception as exc:
            print(f"[battery] per-key typing failed: {exc}")
        try:
            val = box.input_value()
            print(f"[battery] real box value: {val!r}")
            if val != QUERY:
                print("[battery] box value wrong, retyping with type()")
                box.click(timeout=5000)
                page.keyboard.type(QUERY, delay=120)
                page.keyboard.press("Enter")
        except Exception as exc:
            print(f"[battery] box verify failed: {exc}")
        touchlog.win_close("suggest")
        searched = _wait_url(bot, f"search?q={QUERY}", timeout=4)
        if not searched:
            try:
                page.keyboard.press("Enter")
            except Exception:
                pass
            searched = _wait_url(bot, f"search?q={QUERY}", timeout=6)
        if not searched:
            print("[battery] search did not submit, opening results URL "
                  "directly")
            try:
                bot.goto(f"https://www.google.com/search?q={QUERY}",
                         read_seconds=2.0)
            except Exception as exc:
                print(f"[battery] direct results goto failed: {exc}")
            searched = _wait_url(bot, f"search?q={QUERY}", timeout=15)
        print(f"[battery] search landed: {searched} url={(page.url or '')[:70]}")
    if searched:
        _dark_mode(page)
        touchlog.domain("google.com/search?q=" + QUERY)
        touchlog.tab_count(2)
        print("[battery] results page: swipe + read")
        time.sleep(2.0)
        bot.swipe(0, -400)
        time.sleep(1.0)
        bot.swipe(0, -400)
        time.sleep(2.0)
        _shot(page, "results.png")
        cards.append({"title": "Lithium-ion battery - Google Search",
                      "domain": "google.com", "image": "results.png",
                      "favicon": ("G", (66, 133, 244))})
        # --- 3. Tap the Wikipedia result ---
        link = _visible_link(page, ('a[href*="wikipedia.org"]:visible',))
        target = link
        if target is None:
            try:
                cand = page.get_by_text("Lithium-ion battery").first
                if cand.count() > 0:
                    target = cand
            except Exception:
                target = None
        if target is not None:
            try:
                target.scroll_into_view_if_needed(timeout=5000)
                lbox = _stable_box(target)
                if lbox:
                    touchlog.tap(lbox["x"] + lbox["width"] / 2,
                                 lbox["y"] + lbox["height"] / 2)
                target.click(timeout=10000)
            except Exception as exc:
                print(f"[battery] result click failed: {exc}")
            _wait_url(bot, "wikipedia.org", timeout=10)
    if "wikipedia.org" not in (page.url or ""):
        print("[battery] FALLBACK: google search did not land, going to "
              "wikipedia.org directly")
        bot.goto(WIKI_HOME, read_seconds=2.0)
        touchlog.tab_count(2)
    touchlog.domain("wikipedia.org")
    _dark_mode(page)
    print("[battery] language page:", page.url[:70])
    _dismiss_donation(page)
    _shot(page, "wiki.png")
    time.sleep(2.0)
    bot.swipe(0, -300)
    time.sleep(1.0)
    cards.append({"title": "Wikipedia", "domain": "wikipedia.org",
                  "image": "wiki.png", "favicon": ("W", (120, 120, 120))})

    # --- 4. Tap "English" (portal only) -> en.wikipedia.org, then article ---
    if "en.wikipedia.org" not in (page.url or ""):
        try:
            page.evaluate("window.scrollTo(0, 0)")
            en = _visible_link(page, ('a[href="https://en.wikipedia.org/"]:visible',
                                      'a[href*="en.wikipedia.org"]:visible'))
            if en is None:
                raise RuntimeError("no visible English link")
            ebox = _stable_box(en)
            if ebox:
                touchlog.tap(ebox["x"] + ebox["width"] / 2,
                             ebox["y"] + ebox["height"] / 2)
            en.click(timeout=10000)
            _wait_url(bot, "en.wikipedia.org", timeout=10)
        except Exception as exc:
            print(f"[battery] English link skipped: {exc}")
    else:
        print("[battery] already on en.wikipedia.org — skipping English tap")
    try:
        page.goto(ARTICLE_URL, wait_until="commit", timeout=60000)
    except Exception as exc:
        print(f"[battery] commit goto failed, falling back: {exc}")
        bot.goto(ARTICLE_URL, read_seconds=2.0)
    touchlog.domain("en.wikipedia.org")
    touchlog.tab_count(3)
    try:
        page.wait_for_selector("#firstHeading", timeout=8000)
    except Exception:
        pass
    time.sleep(1.5)
    _dark_mode(page)
    print("[battery] article page:", page.url[:70])
    _dismiss_donation(page)
    time.sleep(2.0)
    bot.swipe(0, -400)
    time.sleep(1.0)
    bot.swipe(0, -400)
    time.sleep(2.0)
    bot.swipe(0, -400)
    time.sleep(2.0)
    _shot(page, "battery.png")
    cards.append({"title": "Lithium-ion battery - Wikipedia",
                  "domain": "en.wikipedia.org", "image": "battery.png",
                  "favicon": ("W", (120, 120, 120))})
    touchlog.save("data/touch_events_partial.json")

    # --- nav-bar BACK button -> previous page, read a beat ---
    print("[battery] nav back button")
    touchlog.tap(185.0, 1241.0, space="out")  # back arrow centre
    try:
        page.go_back(wait_until="commit", timeout=15000)
        _wait_url(bot, "wikipedia.org", timeout=10)
    except Exception as exc:
        print(f"[battery] go_back failed: {exc}")
    touchlog.domain("en.wikipedia.org")
    time.sleep(1.5)
    bot.swipe(0, -300)
    time.sleep(1.0)

    # --- 5. 3-dot menu panel (drawn window, 3s) ---
    print("[battery] opening 3-dot menu")
    touchlog.tap(*MENU_BUTTON, space="out")
    touchlog.win_open("menu")
    time.sleep(3.0)
    touchlog.tap(100.0, 600.0, space="out")  # tap dimmed area to close
    touchlog.win_close("menu")
    time.sleep(1.0)

    # --- 6. Tab switcher (drawn, 4 most-recent cards, 3s) ---
    print("[battery] opening tab switcher")
    touchlog.tabs_open(*TAB_BUTTON)
    time.sleep(3.0)
    touchlog.tabs_close(card=0, x=ARTICLE_CARD[0], y=ARTICLE_CARD[1])
    print("[battery] tab switcher closed, article selected")

    # --- final swipe + read, then stop promptly ---
    bot.swipe(0, -500)
    time.sleep(1.0)
    time.sleep(2.0)

    out = recorder.stop()
    ts = time.strftime("%Y%m%d_%H%M%S")
    events_path = Path(f"data/touch_events_{ts}.json")
    touchlog.save(events_path)
    cards_meta = list(reversed(cards))[:4]
    (CARDS_DIR / "cards.json").write_text(json.dumps(cards_meta, indent=1))
    print(f"[battery] recording saved: {out}")
    print(f"[battery] touch events saved: {events_path}")
    print(f"[battery] cards: {[c['title'] for c in cards_meta]}")
    print("[battery] PASS — battery run done")
