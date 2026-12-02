"""Mobile Shorts Fix 21 test (LOCAL ONLY) — Pixel 7, dark Chrome matched
to Khizar's REAL phone screenshots (720x1640, dark mode), pixel-faithful
pass: exact hex colours, x0.78 vertical scale, real icon shapes.

Fix 21 changes vs Fix 20: tap points moved to the new geometry
(NTP pill centre y=393, menu dots x=672, tab square x=575, switcher
card 0 centre y=511); the Wikipedia donation banner/modal is dismissed
(it covered the language page in Fix 20's t52 frame).

Flow (public pages only, no login, SINGLE tab — the tab switcher, menu,
NTP and suggestions are drawn by the converter from his screenshots):
  google.com home (NTP window) -> tap search pill -> suggestions +
  Gboard keyboard, type "wikipedia" -> Google results (dark) -> tap
  Wikipedia result -> wikipedia.org language page (his screenshot 2)
  -> tap "English" -> en.wikipedia.org -> Cat article -> swipe ->
  tap Felidae link -> Felidae -> 3-dot menu panel -> tab switcher
  (4 real cards) -> pick Felidae card -> final swipe.

Dark pages: the task emulates prefers-color-scheme: dark
(page.emulate_media) so the REAL Google/Wikipedia pages render dark
like his phone. The converter prints whether each page actually came
out dark (mean brightness of the screenshot) — if a page stays light,
the ripple colour for the convert must be "dark" instead of "light".

Privacy: ONLY generic demo content. His screenshots contain personal
stuff (his search history, his tabs, his "K" avatar, his shortcuts) —
NONE of it is copied: suggestions are generic ("wikipedia", "github",
...), tab cards are the pages visited in THIS run, the avatar is a
generic silhouette, shortcuts are Wikipedia/Google/YouTube/News.

Why link taps use locator.click (mouse): CDP touch taps on Wikipedia
links are flaky (probes 2/3/8/9); swipes stay on real CDP touch.

Run (one command, see MOBILE_SETUP.md):
    DISPLAY=:99 CHROME_IGNORE_CERT_ERRORS=1 RECORD_DRAW_MOUSE=0 \\
      RECORD_SIZE=432x975 timeout 150 .venv/bin/python -u run.py \\
      --task tasks/mobile_shorts_fix21_task.py --sandbox \\
      --device pixel-7 --proxy http://127.0.0.1:8888
Then convert with core/mobile_overlay.py --events/--cards (MOBILE_SETUP.md).
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from core import touchlog

GOOGLE = "https://www.google.com/"
WIKI_HOME = "https://www.wikipedia.org/"
CAT_URL = "https://en.m.wikipedia.org/wiki/Cat"
FELIDAE_URL = "https://en.wikipedia.org/wiki/Felidae"
CARDS_DIR = Path("data/tab_cards")
# Drawn-UI tap points in the 720x1280 output (space="out").
NTP_SEARCH_PILL = (360.0, 393.0)
MENU_BUTTON = (672.0, 103.0)
TAB_BUTTON = (575.0, 103.0)
FELIDAE_CARD = (181.0, 511.0)  # card 0 centre in the Fix 21 grid


def _wait_url(bot, needle: str, timeout: float = 20.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if needle in (bot.page.url or ""):
            return True
        time.sleep(0.5)
    return False


def _stable_box(loc, tries: int = 10):
    prev = None
    for _ in range(tries):
        box = loc.bounding_box()
        if box and prev and abs(box["y"] - prev["y"]) < 2 \
                and abs(box["x"] - prev["x"]) < 2:
            return box
        prev = box
        time.sleep(1.0)
    return prev



def _dismiss_donation(page) -> None:
    """Close the Wikipedia donation banner/modal. Fix 21b: click CLOSE
    FIRST — 'I already donated' (Fix 21) leaves a persistent
    'Thank you for donating recently!' banner on wikipedia.org and the
    banner also re-appears on article pages. Order: CLOSE, MAYBE LATER,
    I ALREADY DONATED (last resort). No-op if no banner is present."""
    for sel in ("text=CLOSE", "text=MAYBE LATER", "text=I already donated"):
        try:
            loc = page.locator(sel).first
            loc.wait_for(state="visible", timeout=3000)
            loc.click(timeout=3000)
            print(f"[fix21] donation dismissed via {sel}")
            time.sleep(1.0)
            return
        except Exception:
            continue
    print("[fix21] no donation banner to dismiss")


def _dark_mode(page) -> None:
    """Ask the page to render dark (prefers-color-scheme), like his phone."""
    try:
        page.emulate_media(color_scheme="dark")
    except Exception as exc:
        print(f"[fix21] emulate_media failed: {exc}")
    try:
        dark = page.evaluate(
            "matchMedia('(prefers-color-scheme: dark)').matches")
        print(f"[fix21] prefers-color-scheme dark: {dark}")
    except Exception as exc:
        print(f"[fix21] matchMedia check failed: {exc}")


def _brightness(path: Path) -> str:
    """Mean brightness of a screenshot — DARK means the dark theme worked."""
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
    print(f"[fix21] card shot {name}: {_brightness(p)}")
    return p


def run(bot) -> None:
    page = bot.page
    CARDS_DIR.mkdir(parents=True, exist_ok=True)
    cards: list[dict] = []

    # --- google.com home (before the recorder starts) ---
    print("[fix21] opening", GOOGLE)
    landed = False
    for attempt in (1, 2):
        try:
            bot.goto(GOOGLE, read_seconds=2.0)
            landed = "google.com" in (page.url or "")
        except Exception as exc:
            print(f"[fix21] goto attempt {attempt} failed: {exc}")
            landed = False
        if landed:
            break
        time.sleep(2.0)
    assert landed, f"did not land on google: {page.url!r}"
    _dark_mode(page)
    vp = page.evaluate("[window.innerWidth, window.innerHeight]")
    dpr = page.evaluate("window.devicePixelRatio")
    print(f"[fix21] emulation: viewport {vp}, dpr {dpr}")
    assert vp[0] == 412 and dpr == 2.625, "emulation lost"
    try:
        page.add_style_tag(content=(
            "::-webkit-scrollbar{display:none!important;width:0!important;"
            "height:0!important}html{scrollbar-width:none!important}"))
    except Exception as exc:
        print(f"[fix21] scrollbar-hide skipped: {exc}")
    _shot(page, "google.png")
    cards.append({"title": "Google", "domain": "google.com",
                  "image": "google.png", "favicon": ("G", (66, 133, 244))})

    from core.recorder import Recorder
    touchlog.start()
    recorder = Recorder(fps=10)
    rec_path = recorder.start()
    print(f"[fix21] x11 recording started: {rec_path}")
    time.sleep(1.0)
    try:
        from core.xpointer import XPointer
        XPointer().move(0, 0)
        print("[fix21] X pointer parked at (0,0)")
    except Exception as exc:
        print(f"[fix21] pointer park skipped: {exc}")
    touchlog.domain("google.com")

    # --- 1. New Tab Page (drawn window, 5s) ---
    print("[fix21] NTP window")
    touchlog.win_open("ntp")
    time.sleep(5.0)
    touchlog.win_close("ntp")

    # --- 2. Tap search pill -> suggestions + keyboard, type wikipedia ---
    print("[fix21] tapping NTP search pill")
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
        touchlog.win_open("suggest", query="wikipedia")
        try:
            box.click(timeout=5000)
            page.keyboard.type("wikipedia", delay=140)
            time.sleep(1.0)
            page.keyboard.press("Enter")
        except Exception as exc:
            print(f"[fix21] typing failed: {exc}")
        touchlog.win_close("suggest")
        searched = _wait_url(bot, "search?q=wikipedia", timeout=8)
        if not searched:
            # Typing + Enter did not submit (consent page / slow proxy):
            # go to the results URL directly — the typing visuals are
            # already on camera via the suggestions window.
            print("[fix21] search did not submit, opening results URL "
                  "directly")
            try:
                bot.goto("https://www.google.com/search?q=wikipedia",
                         read_seconds=2.0)
            except Exception as exc:
                print(f"[fix21] direct results goto failed: {exc}")
            searched = _wait_url(bot, "search?q=wikipedia", timeout=15)
        print(f"[fix21] search landed: {searched} url={(page.url or '')[:70]}")
    if searched:
        _dark_mode(page)
        touchlog.domain("google.com/search?q=wikipedia")
        touchlog.tab_count(2)
        print("[fix21] results page: swipe + read")
        time.sleep(2.0)
        bot.swipe(0, -400)
        time.sleep(1.0)
        bot.swipe(0, -400)
        time.sleep(2.0)
        _shot(page, "results.png")
        cards.append({"title": "Wikipedia - Google Search",
                      "domain": "google.com", "image": "results.png",
                      "favicon": ("G", (66, 133, 244))})
        # --- 3. Tap the Wikipedia result -> language page ---
        link = None
        for sel in ('a[href="https://www.wikipedia.org/"]',
                    'a[href*="wikipedia.org"]'):
            try:
                loc = page.locator(sel).first
                loc.wait_for(state="visible", timeout=5000)
                link = loc
                break
            except Exception:
                continue
        if link is not None:
            try:
                link.click(timeout=10000)
            except Exception as exc:
                print(f"[fix21] result click failed: {exc}")
            _wait_url(bot, "wikipedia.org", timeout=20)
    if "wikipedia.org" not in (page.url or ""):
        # Google search failed/blocked: go straight to Wikipedia (fallback).
        print("[fix21] FALLBACK: google search did not land, going to "
              "wikipedia.org directly")
        bot.goto(WIKI_HOME, read_seconds=2.0)
        touchlog.tab_count(2)
    _dark_mode(page)
    touchlog.domain("wikipedia.org")
    print("[fix21] language page:", page.url[:70])
    _dismiss_donation(page)
    # screenshot BEFORE swiping: the top of the page shows the language
    # links (his screenshot 2); after a swipe the donation banner covers it
    _shot(page, "wiki.png")
    time.sleep(2.0)
    bot.swipe(0, -300)
    time.sleep(1.0)
    cards.append({"title": "Wikipedia", "domain": "wikipedia.org",
                  "image": "wiki.png", "favicon": ("W", (120, 120, 120))})

    # --- 4. Tap "English" -> en.wikipedia.org, then Cat article ---
    try:
        en = page.locator('a[href="https://en.wikipedia.org/"]').first
        en.wait_for(state="visible", timeout=8000)
        en.click(timeout=10000)
        _wait_url(bot, "en.wikipedia.org", timeout=20)
    except Exception as exc:
        print(f"[fix21] English link skipped: {exc}")
    _dark_mode(page)
    bot.goto(CAT_URL, read_seconds=2.0)
    _dark_mode(page)
    touchlog.domain("en.wikipedia.org")
    touchlog.tab_count(3)
    print("[fix21] Cat page:", page.url[:70])
    _dismiss_donation(page)
    time.sleep(2.0)
    bot.swipe(0, -400)
    time.sleep(1.0)
    bot.swipe(0, -400)
    time.sleep(2.0)
    _shot(page, "cat.png")
    cards.append({"title": "Cat - Wikipedia", "domain": "en.wikipedia.org",
                  "image": "cat.png", "favicon": ("W", (120, 120, 120))})

    # --- 5. Tap the Felidae link (mouse click: reliable) ---
    sel = f"#mw-content-text a[href='{FELIDAE_URL}']"
    loc = page.locator(sel).first
    loc.wait_for(state="visible", timeout=10000)
    navigated = False
    for attempt in (1, 2):
        top = loc.evaluate("el => el.getBoundingClientRect().top + window.scrollY")
        page.evaluate(f"window.scrollTo({{top: {top} - 300, behavior: 'instant'}})")
        page.wait_for_timeout(1000)
        box = _stable_box(loc)
        assert box, "no bounding box for Felidae link"
        if box["y"] > 580:
            page.evaluate(f"window.scrollBy({{top: {box['y'] - 300}, behavior: 'instant'}})")
            page.wait_for_timeout(800)
            box = _stable_box(loc)
        cx = box["x"] + box["width"] / 2
        cy = box["y"] + box["height"] / 2
        print(f"[fix21] tapping Felidae link at ({cx:.0f}, {cy:.0f}) "
              f"(attempt {attempt})")
        touchlog.tap(cx, cy)
        try:
            loc.click(timeout=10000)
        except Exception as exc:
            print(f"[fix21] loc.click failed: {exc}")
        if _wait_url(bot, "Felidae", timeout=20):
            navigated = True
            break
        touchlog.pop_last()
        print(f"[fix21] tap attempt {attempt} missed, retrying")
        if "wiki/Cat" not in (page.url or ""):
            try:
                page.go_back()
                page.wait_for_timeout(1500)
            except Exception as exc:
                print(f"[fix21] go_back failed: {exc}")
    assert navigated, "tap did not navigate to Felidae"
    print("[fix21] tapped link ->", page.url[:80])
    _dark_mode(page)
    _dismiss_donation(page)  # banner also appears on article pages
    touchlog.tab_count(4)
    touchlog.save("data/touch_events_partial.json")
    time.sleep(2.0)

    # --- Felidae: swipe + read, then card shot ---
    print("[fix21] swipe scroll on Felidae")
    bot.swipe(0, -400)
    time.sleep(1.0)
    time.sleep(2.0)
    _shot(page, "felidae.png")
    cards.append({"title": "Felidae - Wikipedia",
                  "domain": "en.wikipedia.org", "image": "felidae.png",
                  "favicon": ("W", (120, 120, 120))})

    # --- 6. 3-dot menu panel (drawn window, 4s) ---
    print("[fix21] opening 3-dot menu")
    touchlog.tap(*MENU_BUTTON, space="out")
    touchlog.win_open("menu")
    time.sleep(4.0)
    touchlog.tap(100.0, 600.0, space="out")  # tap dimmed area to close
    touchlog.win_close("menu")
    time.sleep(1.0)

    # --- 7. Tab switcher (drawn, 4 most-recent cards) ---
    print("[fix21] opening tab switcher")
    touchlog.tabs_open(*TAB_BUTTON)
    time.sleep(4.0)
    touchlog.tabs_close(card=0, x=FELIDAE_CARD[0], y=FELIDAE_CARD[1])
    print("[fix21] tab switcher closed, Felidae selected")

    # --- final swipe + read, then stop promptly ---
    bot.swipe(0, -500)
    time.sleep(1.0)
    time.sleep(2.0)

    out = recorder.stop()
    ts = time.strftime("%Y%m%d_%H%M%S")
    events_path = Path(f"data/touch_events_{ts}.json")
    touchlog.save(events_path)
    # most recent tab first, max 4 cards (the grid is 2x2)
    cards_meta = list(reversed(cards))[:4]
    (CARDS_DIR / "cards.json").write_text(json.dumps(cards_meta, indent=1))
    print(f"[fix21] recording saved: {out}")
    print(f"[fix21] touch events saved: {events_path}")
    print(f"[fix21] cards: {[c['title'] for c in cards_meta]}")
    print("[fix21] PASS — Fix 21 run done")
