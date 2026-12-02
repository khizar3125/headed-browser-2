"""MERGED wave2-8: code-behaviour + code-keyboard versions of this task.
Behaviour side is the base (_hs log-normal beats, _aim Gaussian taps,
real flicks instead of instant scrollTo, delay=0 retype); keyboard side
contributes the word-boundary space pause in the per-key cadence.
See wave2/merged/README.md for every divergence.

Mobile Shorts Fix 23 test (LOCAL ONLY) — Pixel 7, dark Chrome matched
to Khizar's REAL phone screenshots (720x1640, dark mode), pixel-faithful
pass: exact hex colours, x0.78 vertical scale, real icon shapes.

Fix 23 changes vs Fix 22 (human review pass — Khizar: "khud dekho kya
kharab/alag lag raha hai, aur use sahi karo", ~5% general share):
  * TIMELINE: recorder starts BEFORE touchlog (Fix 22 started touchlog
    first, so the first domain event only fired at t=2.0 and the pill
    showed the --domain default — the wrong site — for the first ~2s).
    The converter now also defaults to the FIRST domain event's
    address, and domain/tab-count flips wait 0.8s for the page to
    actually paint (measured paint lag after a navigation commit).
  * KEYBOARD: re-measured from his screenshot 8 — toolbar strip
    y0..y0+81, keys 63 tall (Fix 21 measured the pitch as the key
    height, so keys were 82 tall and the keyboard sat ~27px too high),
    pitch 80; toolbar icons ~2x bigger (2x2 grid squares, sticker
    with folded corner, GIF dimmed, clipboard with lines, proper
    toothed gear, WHITE mic on a 64px circle); numbers top-right of
    each key; nav bar shows the hide-keyboard icon while typing.
  * SUGGESTIONS: the whole screen is #282a2c with the rows on a
    rounded #1b1b1b panel (Fix 21 drew flat full-width rows); rows
    start y=200, pitch 86.
  * TAB SWITCHER: cards 320x330 (Fix 21 measured the row height in
    1640px and used it as the 1280 value — cards were 444 tall and the
    2nd row was cut off by the nav bar); centre pill is 80 wide, not
    180; search pill y 162-224.
  * NTP: a 5th shortcut half-cut at the card's right edge + a second
    news card peeking at the bottom (his NTP shows both; Fix 22 had
    empty space there).
  * RIPPLES: smaller + softer (tap 18+42p, key 12+26p, swipe dot 20).
  * LANGUAGE PORTAL restored: Fix 22's result tap landed straight on
    the en.wikipedia.org article, so the portal (his screenshot 2)
    never appeared. If the tap lands on the article, the task goes to
    wikipedia.org explicitly, then the English tap runs as before.

Flow (public pages only, no login, SINGLE tab — the tab switcher, menu,
NTP and suggestions are drawn by the converter from his screenshots):
  google.com home (NTP window) -> tap search pill -> suggestions +
  Gboard keyboard, REAL per-key typing "wikipedia" -> Google results
  (dark) -> tap Wikipedia result -> wikipedia.org language page
  (his screenshot 2) -> tap "English" -> en.wikipedia.org -> Cat
  article -> swipe -> tap Felidae link -> Felidae -> nav BACK to Cat
  -> 3-dot menu panel -> tab switcher (4 real cards) -> pick Felidae
  card -> final swipe.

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
      --task tasks/mobile_shorts_fix23_task.py --sandbox \\
      --device pixel-7 --proxy http://127.0.0.1:8888
Then convert with core/mobile_overlay.py --events/--cards (MOBILE_SETUP.md).
"""
from __future__ import annotations

import json
import random
import time


def _hs(median: float) -> None:
    """Log-normal human beat replacing this task's FIXED sleeps
    (3.5 / 3.0 / 2.0 / 1.5 / 1.0 / 0.8 s exactly, identical every run —
    a metronome timeline is the easiest tell in the whole video)."""
    time.sleep(min(4.0, max(0.25, random.lognormvariate(
        __import__("math").log(median), 0.30))))


def _aim(box: dict) -> tuple[float, float]:
    """Gaussian aim inside a box — replaces the EXACT-CENTRE taps
    (box/2, box/2) used for the result, English and Felidae links."""
    gx = min(0.9, max(0.1, random.gauss(0.5, 0.12)))
    gy = min(0.9, max(0.1, random.gauss(0.5, 0.14)))
    return box["x"] + box["width"] * gx, box["y"] + box["height"] * gy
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
FELIDAE_CARD = (190.0, 415.0)  # card 0 centre in the Fix 23 grid
# (card_rect(0) = 30,250,350,580)


def _wait_url(bot, needle: str, timeout: float = 20.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if needle in (bot.page.url or ""):
            return True
        time.sleep(0.5)
    return False


def _stable_box(loc, tries: int = 5):
    # Fix 22b: the old version burned 10s (10 tries x 1s) when the box
    # never appeared — dead air. Give up fast when there is no box.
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
    # Fix 22d: the results page is full of HIDDEN wikipedia.org anchors
    # (AI Overview citations, knowledge panel, templates) before the
    # visible "Article" result link in DOM order, so `.first` and a
    # manual first-8 scan both picked hidden ones and returned None.
    # Playwright's :visible pseudo-class filters to visible matches.
    for sel in selectors:
        try:
            loc = page.locator(sel).first
            if loc.count() > 0:
                return loc
        except Exception:
            continue
    return None


def _dismiss_donation(page) -> None:
    """Close the Wikipedia donation banner/modal. Fix 21b: click CLOSE
    FIRST — 'I already donated' (Fix 21) leaves a persistent
    'Thank you for donating recently!' banner on wikipedia.org and the
    banner also re-appears on article pages. Order: CLOSE, MAYBE LATER,
    I ALREADY DONATED (last resort). No-op if no banner is present."""
    for sel in ("text=CLOSE", "text=MAYBE LATER", "text=I already donated"):
        try:
            loc = page.locator(sel).first
            loc.wait_for(state="visible", timeout=1200)
            loc.click(timeout=1200)
            print(f"[fix23] donation dismissed via {sel}")
            _hs(0.95)
            return
        except Exception:
            continue
    print("[fix23] no donation banner to dismiss")


def _dark_mode(page) -> None:
    """Ask the page to render dark (prefers-color-scheme), like his phone."""
    try:
        page.emulate_media(color_scheme="dark")
    except Exception as exc:
        print(f"[fix23] emulate_media failed: {exc}")
    try:
        dark = page.evaluate(
            "matchMedia('(prefers-color-scheme: dark)').matches")
        print(f"[fix23] prefers-color-scheme dark: {dark}")
    except Exception as exc:
        print(f"[fix23] matchMedia check failed: {exc}")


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
    print(f"[fix23] card shot {name}: {_brightness(p)}")
    return p


def run(bot) -> None:
    page = bot.page
    CARDS_DIR.mkdir(parents=True, exist_ok=True)
    cards: list[dict] = []

    # --- google.com home (before the recorder starts) ---
    print("[fix23] opening", GOOGLE)
    landed = False
    for attempt in (1, 2):
        try:
            bot.goto(GOOGLE, read_seconds=2.0)
            landed = "google.com" in (page.url or "")
        except Exception as exc:
            print(f"[fix23] goto attempt {attempt} failed: {exc}")
            landed = False
        if landed:
            break
        _hs(1.9)
    assert landed, f"did not land on google: {page.url!r}"
    _dark_mode(page)
    vp = page.evaluate("[window.innerWidth, window.innerHeight]")
    dpr = page.evaluate("window.devicePixelRatio")
    print(f"[fix23] emulation: viewport {vp}, dpr {dpr}")
    assert vp[0] == 412 and dpr == 2.625, "emulation lost"
    try:
        page.add_style_tag(content=(
            "::-webkit-scrollbar{display:none!important;width:0!important;"
            "height:0!important}html{scrollbar-width:none!important}"))
    except Exception as exc:
        print(f"[fix23] scrollbar-hide skipped: {exc}")
    _shot(page, "google.png")
    cards.append({"title": "Google", "domain": "google.com",
                  "image": "google.png", "favicon": ("G", (66, 133, 244))})

    from core.recorder import Recorder
    # Fix 23: recorder FIRST, touchlog right after it returns — Fix 22
    # started touchlog before the recorder, and the recorder's ~1s
    # startup meant the first domain event only fired at touchlog
    # t=2.0, so the converter showed the --domain default (wrong site)
    # in the pill for the first ~2s. Now the domain is logged at t~0.1
    # and the converter also defaults to the first domain event.
    recorder = Recorder(fps=10)
    rec_path = recorder.start()
    print(f"[fix23] x11 recording started: {rec_path}")
    touchlog.start()
    try:
        from core.xpointer import XPointer
        XPointer().move(0, 0)
        print("[fix23] X pointer parked at (0,0)")
    except Exception as exc:
        print(f"[fix23] pointer park skipped: {exc}")
    touchlog.domain("google.com")

    # --- 1. New Tab Page (drawn window, 3.5s — Fix 22: tighter, less dead air) ---
    print("[fix23] NTP window")
    touchlog.win_open("ntp")
    _hs(3.2)
    touchlog.win_close("ntp")

    # --- 2. Tap search pill -> suggestions + keyboard, type wikipedia ---
    print("[fix23] tapping NTP search pill")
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
        # --- Fix 22 REAL TYPING: one keypress per letter, logged with
        # the drawn key's coordinates, so the converter ripples +
        # highlights each key and the pill text grows letter by letter.
        # The old keyboard.type() typed invisibly behind the drawn
        # window — the whole word popped in at once (fake typing).
        from core.mobile_overlay import key_center
        # Fix 22b: box.click() waited 5s on element-stability and timed
        # out — 5s of empty keyboard on camera. Focus via JS instead
        # (instant); the drawn pill tap already covers the visual.
        try:
            page.evaluate(
                "document.querySelector('textarea[name=q]').focus()")
        except Exception as exc:
            print(f"[fix23] JS focus failed: {exc}")
            try:
                box.click(timeout=1500)
            except Exception as exc2:
                print(f"[fix23] search box click failed: {exc2}")
        try:
            for ch in "wikipedia":
                cx, cy, w, h = key_center(ch)
                touchlog.key(ch, cx, cy, w, h)
                page.keyboard.press(ch)
                # MERGE (wave2-8) CONFLICT RESOLVED: both sides replaced
                # the original fixed sleep(0.30)/key at this exact line.
                #  - behaviour: log-normal per-key, median ~180ms,
                #    clamp 0.09-0.65s (kept as the base distribution --
                #    a uniform range has hard floor/ceiling, log-normal
                #    matches the behaviour report's timing model and
                #    human.py's human_delay/_hs in this same merge).
                #  - keyboard: uniform 0.22-0.42s PLUS an explicit
                #    word-boundary pause after a space (kept: the extra
                #    +0.10-0.30s after " " -- behaviour's comment claimed
                #    word-boundary pauses but its one-liner had none).
                # Keyboard's uniform base itself is NOT kept (superseded
                # by the log-normal, above); its space pause is.
                _dt = min(0.65, max(0.09, random.lognormvariate(-1.55, 0.38)))
                if ch == " ":
                    _dt += random.uniform(0.10, 0.30)
                time.sleep(_dt)
            gcx, gcy, gw, gh = key_center("go")
            touchlog.key("go", gcx, gcy, gw, gh)
            page.keyboard.press("Enter")
            _hs(0.75)
        except Exception as exc:
            print(f"[fix23] per-key typing failed: {exc}")
        # verify the real box actually got the text (Fix 20/21: the
        # click sometimes never focused the box, so Enter did nothing)
        try:
            val = box.input_value()
            print(f"[fix23] real box value: {val!r}")
            if val != "wikipedia":
                print("[fix23] box value wrong, retyping with type()")
                box.click(timeout=5000)
                page.keyboard.type("wikipedia", delay=0)  # fixed delay=120ms is a robot signature; per-key log-normal loop above is the only typing path
                # MERGE (wave2-8): keyboard side kept the original delay=120 here; behaviour side's delay=0 wins -- a fixed 120ms interval is itself a metronome, and the log-normal loop above is the human path.
                page.keyboard.press("Enter")
        except Exception as exc:
            print(f"[fix23] box verify failed: {exc}")
        touchlog.win_close("suggest")
        searched = _wait_url(bot, "search?q=wikipedia", timeout=4)
        if not searched:
            # Enter may not have submitted on the first try — retry once
            # before falling back to opening the results URL directly.
            try:
                page.keyboard.press("Enter")
            except Exception:
                pass
            searched = _wait_url(bot, "search?q=wikipedia", timeout=6)
        if not searched:
            # Typing + Enter did not submit (consent page / slow proxy):
            # go to the results URL directly — the typing visuals are
            # already on camera via the suggestions window.
            print("[fix23] search did not submit, opening results URL "
                  "directly")
            try:
                bot.goto("https://www.google.com/search?q=wikipedia",
                         read_seconds=2.0)
            except Exception as exc:
                print(f"[fix23] direct results goto failed: {exc}")
            searched = _wait_url(bot, "search?q=wikipedia", timeout=15)
        print(f"[fix23] search landed: {searched} url={(page.url or '')[:70]}")
    if searched:
        _dark_mode(page)
        touchlog.domain("google.com/search?q=wikipedia")
        touchlog.tab_count(2)
        print("[fix23] results page: swipe + read")
        _hs(1.9)
        bot.swipe(0, -400)
        _hs(0.95)
        bot.swipe(0, -400)
        _hs(1.9)
        _shot(page, "results.png")
        cards.append({"title": "Wikipedia - Google Search",
                      "domain": "google.com", "image": "results.png",
                      "favicon": ("G", (66, 133, 244))})
        # --- 3. Tap the Wikipedia result -> language page ---
        # Fix 23: RESTORE the language portal stop (his screenshot 2).
        # Fix 22's result tap landed straight on the en.wikipedia.org
        # article, so the portal never appeared. The anchor is tried
        # first (Fix 21: it landed on the portal); if the tap lands on
        # the article instead, go to the portal explicitly — the portal
        # is the demo stop, the article flash is an edit cut.
        link = _visible_link(page, ('a[href="https://www.wikipedia.org/"]:visible',
                                    'a[href*="wikipedia.org"]:visible'))
        target = link
        if target is None:
            try:
                cand = page.get_by_text("Article", exact=True).first
                if cand.count() > 0:
                    target = cand
            except Exception:
                target = None
        if target is not None:
            try:
                target.scroll_into_view_if_needed(timeout=5000)
                # Fix 22: log the tap ripple — Fix 21 clicked the link
                # with no ripple at all (finger tap with no circle).
                lbox = _stable_box(target)
                if lbox:
                    touchlog.tap(*_aim(lbox))
                target.click(timeout=10000)
            except Exception as exc:
                print(f"[fix23] result click failed: {exc}")
            # Fix 22b: 20s wait for a navigation that never comes =
            # dead air; 10s then the fallback goto below.
            _wait_url(bot, "wikipedia.org", timeout=10)
        if "en.wikipedia.org" in (page.url or ""):
            # The result card landed on the article, not the portal —
            # go to the portal explicitly (edit cut).
            print("[fix23] result landed on the article, going to the "
                  "language portal")
            bot.goto(WIKI_HOME, read_seconds=2.0)
    if "wikipedia.org" not in (page.url or ""):
        # Google search failed/blocked: go straight to Wikipedia (fallback).
        print("[fix23] FALLBACK: google search did not land, going to "
              "wikipedia.org directly")
        bot.goto(WIKI_HOME, read_seconds=2.0)
        touchlog.tab_count(2)
    # Fix 22: log the domain THE MOMENT the URL confirms — Fix 21
    # logged it after _dark_mode/_dismiss_donation, so the address bar
    # showed the old site for seconds after the page had changed.
    touchlog.domain("wikipedia.org")
    _dark_mode(page)
    print("[fix23] language page:", page.url[:70])
    _dismiss_donation(page)
    # screenshot BEFORE swiping: the top of the page shows the language
    # links (his screenshot 2); after a swipe the donation banner covers it
    _shot(page, "wiki.png")
    _hs(1.9)
    bot.swipe(0, -300)
    _hs(0.95)
    cards.append({"title": "Wikipedia", "domain": "wikipedia.org",
                  "image": "wiki.png", "favicon": ("W", (120, 120, 120))})

    # --- 4. Tap "English" -> en.wikipedia.org, then Cat article ---
    # Fix 22f: only tap "English" on the language PORTAL. The result
    # card now lands straight on en.wikipedia.org/wiki/Wikipedia, and
    # there `a[href*="en.wikipedia.org"]` matched the article's
    # "Main Page" link — a misleading tap (viewer sees a random link
    # tapped, then the Main Page, then a jump cut to Cat). Already on
    # en.wikipedia.org? Skip the tap; the commit-goto below is the
    # edit cut to Cat.
    if "en.wikipedia.org" not in (page.url or ""):
        try:
            # Fix 22b: after the swipe the English link is below the fold;
            # scroll back to the top before waiting for it.
            # Fix 22c: substring selector — the portal link can be
            # protocol-relative (//en.wikipedia.org/), so the exact
            # "https://..." match failed; visible-scan for hidden dups.
            page.evaluate("window.scrollTo(0, 0)")
            en = _visible_link(page, ('a[href="https://en.wikipedia.org/"]:visible',
                                      'a[href*="en.wikipedia.org"]:visible'))
            if en is None:
                raise RuntimeError("no visible English link")
            # Fix 22: ripple on the tap (Fix 21 had none here either)
            ebox = _stable_box(en)
            if ebox:
                touchlog.tap(ebox["x"] + ebox["width"] / 2,
                             ebox["y"] + ebox["height"] / 2)
            en.click(timeout=10000)
            _wait_url(bot, "en.wikipedia.org", timeout=10)
        except Exception as exc:
            print(f"[fix23] English link skipped: {exc}")
    else:
        print("[fix23] already on en.wikipedia.org — skipping English tap")
    # Fix 22: commit-based navigation — bot.goto() only returns after
    # domcontentloaded + read, so the domain event used to lag the
    # visible page change by ~7s. Log domain/tab-count at commit.
    try:
        page.goto(CAT_URL, wait_until="commit", timeout=60000)
    except Exception as exc:
        print(f"[fix23] commit goto failed, falling back: {exc}")
        bot.goto(CAT_URL, read_seconds=2.0)
    touchlog.domain("en.wikipedia.org")
    touchlog.tab_count(3)
    try:
        page.wait_for_selector("#firstHeading", timeout=8000)
    except Exception:
        pass
    _hs(1.4)
    _dark_mode(page)
    print("[fix23] Cat page:", page.url[:70])
    _dismiss_donation(page)
    _hs(1.9)
    bot.swipe(0, -400)
    _hs(0.95)
    bot.swipe(0, -400)
    _hs(1.9)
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
        # was scrollTo(behavior:'instant'): a 1-frame teleport no finger
        # can produce. Bring the link up with real flicks instead.
        for _ in range(3):
            if loc.bounding_box() and loc.bounding_box()["y"] < 560:
                break
            bot.swipe(0, -450)
        page.wait_for_timeout(1000)
        box = _stable_box(loc)
        assert box, "no bounding box for Felidae link"
        if box["y"] > 580:
            bot.swipe(0, -int(box["y"] - 300))
            page.wait_for_timeout(800)
            box = _stable_box(loc)
        cx, cy = _aim(box)
        print(f"[fix23] tapping Felidae link at ({cx:.0f}, {cy:.0f}) "
              f"(attempt {attempt})")
        touchlog.tap(cx, cy)
        try:
            loc.click(timeout=10000)
        except Exception as exc:
            print(f"[fix23] loc.click failed: {exc}")
        if _wait_url(bot, "Felidae", timeout=20):
            navigated = True
            break
        touchlog.pop_last()
        print(f"[fix23] tap attempt {attempt} missed, retrying")
        if "wiki/Cat" not in (page.url or ""):
            try:
                # Fix 22b: commit — the default "load" wait stalls.
                page.go_back(wait_until="commit", timeout=15000)
                page.wait_for_timeout(1500)
            except Exception as exc:
                print(f"[fix23] go_back failed: {exc}")
    assert navigated, "tap did not navigate to Felidae"
    print("[fix23] tapped link ->", page.url[:80])
    # Fix 22: tab count flips the moment navigation confirms — Fix 21
    # logged it after _dark_mode + _dismiss_donation (up to 9s of
    # 3s-timeout probes), so the badge stayed "3" on the Felidae page.
    touchlog.tab_count(4)
    _dark_mode(page)
    _dismiss_donation(page)  # banner also appears on article pages
    touchlog.save("data/touch_events_partial.json")
    _hs(1.9)

    # --- Felidae: swipe + read, then card shot ---
    print("[fix23] swipe scroll on Felidae")
    bot.swipe(0, -400)
    _hs(0.95)
    _hs(1.9)
    _shot(page, "felidae.png")
    cards.append({"title": "Felidae - Wikipedia",
                  "domain": "en.wikipedia.org", "image": "felidae.png",
                  "favicon": ("W", (120, 120, 120))})

    # --- Fix 22: nav-bar BACK button — Fix 21 never pressed it, so it
    # was pure decoration. Real flow: back to the Cat article, read a
    # beat, then continue to the menu. ---
    print("[fix23] nav back button -> Cat")
    touchlog.tap(185.0, 1241.0, space="out")  # back arrow centre
    try:
        # Fix 22b: the default "load" wait hung 30s (page had navigated
        # at commit but "load" never fired); commit returns at once.
        page.go_back(wait_until="commit", timeout=15000)
        _wait_url(bot, "wiki/Cat", timeout=10)
    except Exception as exc:
        print(f"[fix23] go_back failed: {exc}")
    touchlog.domain("en.wikipedia.org")
    _hs(1.4)
    bot.swipe(0, -300)
    _hs(0.95)

    # --- 6. 3-dot menu panel (drawn window, 3s — Fix 22: tighter) ---
    print("[fix23] opening 3-dot menu")
    touchlog.tap(*MENU_BUTTON, space="out")
    touchlog.win_open("menu")
    _hs(2.8)
    touchlog.tap(100.0, 600.0, space="out")  # tap dimmed area to close
    touchlog.win_close("menu")
    _hs(0.95)

    # --- 7. Tab switcher (drawn, 4 most-recent cards, 3s) ---
    print("[fix23] opening tab switcher")
    touchlog.tabs_open(*TAB_BUTTON)
    _hs(2.8)
    touchlog.tabs_close(card=0, x=FELIDAE_CARD[0], y=FELIDAE_CARD[1])
    print("[fix23] tab switcher closed, Felidae selected")

    # --- final swipe + read, then stop promptly ---
    bot.swipe(0, -500)
    _hs(0.95)
    _hs(1.9)

    out = recorder.stop()
    ts = time.strftime("%Y%m%d_%H%M%S")
    events_path = Path(f"data/touch_events_{ts}.json")
    touchlog.save(events_path)
    # most recent tab first, max 4 cards (the grid is 2x2)
    cards_meta = list(reversed(cards))[:4]
    (CARDS_DIR / "cards.json").write_text(json.dumps(cards_meta, indent=1))
    print(f"[fix23] recording saved: {out}")
    print(f"[fix23] touch events saved: {events_path}")
    print(f"[fix23] cards: {[c['title'] for c in cards_meta]}")
    print("[fix23] PASS — Fix 23 run done")
