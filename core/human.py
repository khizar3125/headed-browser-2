"""MERGED wave2-8: code-behaviour/human.py + code-keyboard/human.py.
Behaviour side is the base (fling/finger-patch/force-ramp/Gaussian aim/
log-normal delay); keyboard side contributes only the QWERTY-adjacency
typo model in HumanTyping.type_focused. See wave2/merged/README.md.

Advanced human-behavior engine.

What behavioral anti-bot checks look for and what this engine does about it:

- mouse velocity profile (real: slow start, fast middle, slow arrival)   -> bezier + easing
- overshoot & correction (real humans miss targets)                      -> overshoot + return
- micro-jitter & idle drift (a real mouse never sits perfectly still)    -> summed-sine drift
- click pre-pause / post-pause, variable down-time                       -> randomized
- typing: digraph timing, bursts, warmup, thinking pauses, typos         -> per-char model
- scrolling: eased wheel ticks, occasional reverse, reading rhythm       -> tick stream
- page arrival: enter from screen edge, settle, then read                -> arrival behavior
- touch (mobile): tap with human finger offsets, eased swipe             -> HumanTouch
"""
from __future__ import annotations

import math
import random
import time

from patchright.sync_api import Locator, Page

from core.touchlog import tap as _log_tap, swipe as _log_swipe
from core.xpointer import XPointer


def pause(a: float = 0.4, b: float = 1.6) -> None:
    time.sleep(random.uniform(a, b))


def think(a: float = 0.3, b: float = 1.0) -> None:
    """The 'I just noticed it' pause before acting — never fixed timing."""
    time.sleep(random.uniform(a, b))


def _page_size(page: Page) -> tuple[int, int]:
    """Real window size. Over CDP, headed Chrome reports viewport_size=None."""
    try:
        w, h = page.evaluate("() => [window.innerWidth, window.innerHeight]")
        if w and h:
            return int(w), int(h)
    except Exception:
        pass
    vp = page.viewport_size or {"width": 1600, "height": 900}
    return vp["width"], vp["height"]


def _ease_in_out(t: float) -> float:
    # smootherstep — OK for a deliberate mouse glide / slow drag only.
    # NEVER for a flick: it decelerates to v=0 before lift, so Chromium
    # generates no fling and the page stops dead at finger-lift (tell #B2).
    return t * t * t * (t * (t * 6 - 15) + 10)


def _ease_out_fling(t: float) -> float:
    """Android/Chromium fling warp: v(1) != 0 at lift (easeOutQuad family,
    cubic-bezier(0.25, 0.46, 0.45, 0.94) approx.). Position warp only;
    the matching per-step intervals are generated in HumanTouch.swipe."""
    return 1.0 - (1.0 - t) ** 2.2


def human_delay(median: float = 0.35, sigma: float = 0.35,
                lo: float = 0.08, hi: float = 2.5) -> float:
    """Log-normal inter-action delay. Uniform(a, b) is a tell: it has a
    hard floor/ceiling and a flat histogram over many actions; human
    reaction times are log-normal (median ~250-400 ms, long right tail,
    ~5% > 1 s 'distracted' beats)."""
    return min(hi, max(lo, random.lognormvariate(math.log(median), sigma)))


def _finger_patch() -> dict:
    """Real finger contact patch: an ellipse, not a mathematical point.
    At 412 CSS-px wide / ~2.6 dpr a fingertip is radiusX 11-19 CSS px,
    radiusY 9-16 CSS px, rotated -30..+30 deg. CDP points sent without
    radiusX/radiusY report a 0-area contact — a hard automation tell in
    the TouchEvent itself (radiusX/radiusY == 0/1 on a real phone)."""
    return {"radiusX": random.uniform(11, 19),
            "radiusY": random.uniform(9, 16),
            "rotationAngle": random.uniform(-30, 30)}


class HumanMouse:
    def __init__(self, page: Page):
        self.page = page
        # FIX 16: the visible X pointer is the cursor a recording shows.
        # CDP mouse events never move it, so it used to sit frozen while
        # clicks landed elsewhere. Drive it with XTest (see core/xpointer).
        self.xptr = XPointer()
        self.vx, self.vy = _page_size(page)
        # Start from where the REAL pointer already is — never teleport the
        # visible cursor to a random point on the first move.
        if self.xptr.enabled:
            px, py = self.xptr.pos()
            cx, cy = self.xptr.to_css(page, px, py)
            if 0 <= cx < self.vx and 0 <= cy < self.vy:
                self.x, self.y = cx, cy
            else:
                self.x = random.uniform(self.vx * 0.2, self.vx * 0.8)
                self.y = random.uniform(self.vy * 0.2, self.vy * 0.8)
                self.xptr.move_to_css(page, self.x, self.y)
        else:
            self.x = random.uniform(self.vx * 0.2, self.vx * 0.8)
            self.y = random.uniform(self.vy * 0.2, self.vy * 0.8)
        self.last_action = time.time()

    # --------------------------------------------------------------- core move
    def move_to(self, tx: float, ty: float, overshoot: bool | None = None) -> None:
        dist = math.hypot(tx - self.x, ty - self.y)
        if dist < 2:
            return
        if overshoot is None:
            overshoot = dist > 180 and random.random() < 0.22
        if overshoot:
            ratio = random.uniform(1.05, 1.18)
            ox = self.x + (tx - self.x) * ratio + random.uniform(-8, 8)
            oy = self.y + (ty - self.y) * ratio + random.uniform(-8, 8)
            self._glide(ox, oy)
            time.sleep(random.uniform(0.05, 0.18))
            self._glide(tx + random.uniform(-2, 2), ty + random.uniform(-2, 2))
        else:
            self._glide(tx, ty)
        self.last_action = time.time()

    def _glide(self, tx: float, ty: float) -> None:
        dist = math.hypot(tx - self.x, ty - self.y)
        steps = max(6, int(dist / random.uniform(3.5, 6.5)))
        bend = random.uniform(-0.25, 0.25) * dist
        nx, ny = -(ty - self.y), (tx - self.x)
        norm = math.hypot(nx, ny) or 1
        c1x = self.x + (tx - self.x) * 0.3 + nx / norm * bend
        c1y = self.y + (ty - self.y) * 0.3 + ny / norm * bend
        c2x = self.x + (tx - self.x) * 0.7 + nx / norm * bend * 0.5
        # FIX 16: was (tx - self.x) here too — the y control point used the
        # x-distance, bending every path wrong. Now it uses (ty - self.y).
        c2y = self.y + (ty - self.y) * 0.7 + ny / norm * bend * 0.5
        last_t = time.perf_counter()
        for i in range(1, steps + 1):
            t = _ease_in_out(i / steps)
            mt = 1 - t
            px = mt**3 * self.x + 3 * mt**2 * t * c1x + 3 * mt * t**2 * c2x + t**3 * tx
            py = mt**3 * self.y + 3 * mt**2 * t * c1y + 3 * mt * t**2 * c2y + t**3 * ty
            px += random.uniform(-0.8, 0.8)
            py += random.uniform(-0.8, 0.8)
            self.page.mouse.move(px, py)
            # FIX 16: the real X pointer follows the same path, so the
            # cursor in a recording travels with the action (XTest is
            # in-process, microseconds — no per-step subprocess cost).
            self.xptr.move_to_css(self.page, px, py)
            dt = random.uniform(0.004, 0.016)
            if random.random() < 0.02:
                dt += random.uniform(0.02, 0.06)
            now = time.perf_counter()
            if now - last_t < dt:
                time.sleep(dt - (now - last_t))
            last_t = time.perf_counter()
        self.x, self.y = tx, ty

    # --------------------------------------------------------------- idle drift
    def drift(self, seconds: float = 1.5) -> None:
        """Idle mouse 'breathing' — slow smooth wander while reading/thinking."""
        end = time.time() + seconds
        cx, cy = self.x, self.y
        phase = random.uniform(0, 6.28)
        while time.time() < end:
            phase += random.uniform(0.15, 0.3)
            amp = random.uniform(8, 30)
            self.x = min(max(cx + math.sin(phase * 1.1) * amp, 2), self.vx - 2)
            self.y = min(max(cy + math.cos(phase * 0.7) * amp * 0.6, 2), self.vy - 2)
            self.page.mouse.move(self.x, self.y)
            time.sleep(random.uniform(0.03, 0.08))

    # --------------------------------------------------------------- targets
    def _point_in(self, box: dict) -> tuple[float, float]:
        # FIX 16: wider spread + per-click jitter — a human never clicks the
        # exact same pixel twice. _point_in is re-rolled on every call.
        return (
            box["x"] + box["width"] * random.uniform(0.35, 0.65),
            box["y"] + box["height"] * random.uniform(0.35, 0.65),
        )

    def locate(self, locator: Locator) -> dict | None:
        try:
            box = locator.bounding_box()
        except Exception:
            box = None
        if not box:
            try:
                locator.scroll_into_view_if_needed(timeout=3000)
                box = locator.bounding_box()
            except Exception:
                return None
        return box

    def hover(self, locator: Locator) -> dict | None:
        box = self.locate(locator)
        if not box:
            return None
        # FIX 16: the "I just noticed it" pause — sometimes the cursor
        # rests a beat before it even starts moving toward the target.
        if random.random() < 0.35:
            think(0.3, 1.0)
        tx, ty = self._point_in(box)
        self.move_to(tx, ty)
        time.sleep(random.uniform(0.06, 0.25))
        if random.random() < 0.5:
            self.move_to(tx + random.uniform(-3, 3), ty + random.uniform(-2, 2), overshoot=False)
        return box

    def click(self, locator: Locator) -> None:
        box = self.hover(locator)
        if not box:
            locator.click(timeout=5000)
            return
        # FIX 16: a click is deliberate, never instant-on-arrival. The
        # cursor visibly arrives, SETTLES (0.25–0.85s — the viewer sees the
        # decision), then presses: down, short hold, up. Hover alone never
        # clicks — only this explicit down/up pair does.
        time.sleep(random.uniform(0.25, 0.85))
        self.page.mouse.down()
        time.sleep(random.uniform(0.06, 0.16))
        self.page.mouse.up()
        self.last_action = time.time()
        time.sleep(random.uniform(0.15, 0.5))

    def click_at(self, x: float, y: float) -> None:
        # FIX 16: jitter so repeated clicks on one spot land on different
        # pixels, and the same arrive -> settle -> press sequence as click().
        x += random.uniform(-3, 3)
        y += random.uniform(-3, 3)
        self.move_to(x, y)
        time.sleep(random.uniform(0.25, 0.8))
        self.page.mouse.down()
        time.sleep(random.uniform(0.06, 0.16))
        self.page.mouse.up()
        self.last_action = time.time()
        time.sleep(random.uniform(0.15, 0.5))


class HumanTouch:
    """Human touch interaction for mobile device profiles.

    Taps and swipes are sent as real CDP touch events (Input.dispatchTouchEvent),
    so pages see genuine touchstart/touchmove/touchend sequences — with human-like
    finger offsets, pressure timing and eased swipe curves.
    """

    def __init__(self, page: Page):
        self.page = page
        self._cdp = None
        self.vx, self.vy = _page_size(page)

    def _session(self):
        if self._cdp is None:
            try:
                self._cdp = self.page.context.new_cdp_session(self.page)
            except Exception:
                self._cdp = False
        return self._cdp or None

    def _touch_sequence(self, points: list[tuple[float, float]],
                        down_ms: int, move_ms: list[int]) -> None:
        cdp = self._session()
        if not cdp:
            return
        x, y = points[0]
        patch = _finger_patch()
        # Force RAMPS 0 -> peak over the first 20-40 ms of contact and
        # releases over the last ~15 ms. Independent uniform(0.7, 1.0)
        # per event is physically impossible (force cannot teleport).
        cdp.send("Input.dispatchTouchEvent", {
            "type": "touchStart",
            "touchPoints": [{"x": x, "y": y, "id": 1,
                             "force": random.uniform(0.15, 0.35), **patch}],
        })
        time.sleep(down_ms / 1000)
        n = max(1, len(move_ms))
        for k, ((px, py), ms) in enumerate(zip(points[1:], move_ms)):
            ramp = min(1.0, 0.3 + 0.7 * (k + 1) / n)
            cdp.send("Input.dispatchTouchEvent", {
                "type": "touchMove",
                "touchPoints": [{"x": px, "y": py, "id": 1,
                                 "force": random.uniform(0.75, 1.0) * ramp,
                                 **patch}],
            })
            time.sleep(ms / 1000)
        cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})

    def tap(self, x: float, y: float) -> None:
        """Human tap: finger lands slightly off-center, with a natural pre-touch delay."""
        x += random.uniform(-3, 3)
        y += random.uniform(-3, 3)
        time.sleep(human_delay(median=0.18, lo=0.05, hi=0.9))
        # FIX 19: log the real tap point + time so the converter can draw
        # the phone touch ripple at exactly this spot.
        _log_tap(x, y)
        # Real taps: contact 55-95 ms (median ~70; >120 ms risks becoming
        # a long-press / context menu on Chrome) and, ~30% of the time, a
        # 1-3 px slip while the finger is down. A zero-move, zero-radius
        # touchStart->touchEnd pair never occurs on hardware.
        pts = [(x, y)]
        if random.random() < 0.30:
            pts.append((x + random.uniform(-3, 3), y + random.uniform(-2, 2)))
        self._touch_sequence(pts, down_ms=int(random.uniform(55, 95)),
                             move_ms=[int(random.uniform(18, 32))] * (len(pts) - 1))
        time.sleep(random.uniform(0.08, 0.25))

    def tap_locator(self, locator: Locator) -> bool:
        try:
            locator.scroll_into_view_if_needed(timeout=3000)
            box = locator.bounding_box()
        except Exception:
            return False
        if not box:
            return False
        # Gaussian aim (sigma ~8% of size), clamped inside the box —
        # uniform(0.4, 0.6) can never land in the outer 80% of a target,
        # and uniform(0.35, 0.65) in HumanMouse has the same flaw. Real
        # taps cluster centrally but DO land near edges (~8% outer quartile).
        gx = min(0.92, max(0.08, random.gauss(0.5, 0.13)))
        gy = min(0.92, max(0.08, random.gauss(0.5, 0.15)))
        self.tap(box["x"] + box["width"] * gx, box["y"] + box["height"] * gy)
        return True

    def swipe(self, dx: float, dy: float, start: tuple[float, float] | None = None) -> None:
        """Eased human swipe (scroll / pull-refresh). dx/dy = total travel in px."""
        # FIX 19: refresh the viewport NOW — the size captured at __init__
        # can be stale (e.g. measured before the device-metrics override
        # was applied, 981x2177 instead of 412x915). A swipe starting
        # outside the real viewport is invisible to the page and would
        # also log wrong coordinates for the touch-ripple overlay.
        self.vx, self.vy = _page_size(self.page)
        sx = start[0] if start else self.vx * random.uniform(0.3, 0.7)
        sy = start[1] if start else self.vy * random.uniform(0.4, 0.7)
        dist = math.hypot(dx, dy)
        # Flick, not a drag: 8-13 ms steps (~90-120 Hz digitiser rate),
        # position warped by _ease_out_fling so the finger is still moving
        # at lift and Chromium's own fling spline carries the page a
        # further ~0.5-2.5x the finger distance over 600-1500 ms.
        # OLD CODE: smootherstep to v=0 + independent uniform(10, 35) ms
        # intervals = stepwise, jittery velocity and zero momentum.
        steps = max(10, int(dist / random.uniform(7, 12)))
        pts: list[tuple[float, float]] = [(sx, sy)]
        for i in range(1, steps + 1):
            t = _ease_out_fling(i / steps)
            px = sx + dx * t + random.uniform(-1.2, 1.2)
            py = sy + dy * t + random.uniform(-1.2, 1.2)
            pts.append((px, py))
        # Intervals TREND 16 -> 8 ms (accelerating finger) with only
        # +-2 ms noise; never independent uniform draws.
        move_ms = [max(6, int(16 - 8 * (k / max(1, steps - 1))
                             + random.uniform(-2, 2)))
                   for k in range(steps)]
        down_ms = int(random.uniform(25, 50))  # finger already moving shortly after contact on a flick
        # FIX 19: log the real swipe path + timing so the converter can draw
        # the ripple following the finger.
        _log_swipe(pts[0][0], pts[0][1], pts[-1][0], pts[-1][1],
                   (down_ms + sum(move_ms)) / 1000.0, pts=pts)
        self._touch_sequence(pts, down_ms=down_ms, move_ms=move_ms)
        time.sleep(random.uniform(0.2, 0.5))


class HumanTyping:
    """Digraph timing + bursts + warmup + typos with natural correction."""

    def __init__(self, page: Page, mouse: HumanMouse):
        self.page = page
        self.mouse = mouse

    def _focused(self, locator: Locator) -> bool:
        """True when the locator's element is the focused one (caret lives here)."""
        try:
            return bool(self.page.evaluate(
                """(el) => document.activeElement === el""",
                locator.element_handle(timeout=2000)))
        except Exception:
            return False

    def type(self, locator: Locator, text: str, submit: bool = False) -> None:
        self.mouse.click(locator)
        # FIX 16: the caret/I-beam beat — after the click the cursor sits
        # over the field as an I-beam and the caret blinks in it. A human
        # watches that for a beat before typing; the recording must show it.
        time.sleep(random.uniform(0.3, 0.7))
        if not self._focused(locator):
            # Focus missed (overlay / slow render) — one calm retry, no rush.
            self.mouse.click(locator)
            time.sleep(random.uniform(0.3, 0.7))
        self.type_focused(text, submit=submit)

    def type_focused(self, text: str, submit: bool = False) -> None:
        """Type into the element that already has focus (no click).

        Same per-character human model as type(): bursts, warmup, thinking
        pauses, typos corrected with Backspace.
        """
        speed = random.uniform(0.9, 1.25)
        warmup = random.randint(2, 5)
        typed = ""
        for i, ch in enumerate(text):
            if typed and random.random() < 0.025 and ch.isalpha():
                # MERGE (wave2-8): keyboard side's only human.py fix, kept.
                # AUDIT-08: fat-finger errors hit QWERTY NEIGHBOURS, not a
                # uniform-random letter (was: any of a-z, e.g. e->z).
                # No conflict with the behaviour side here: behaviour left
                # this line at the original; its fixes are elsewhere
                # (fling, finger patch, force ramp, Gaussian aim).
                _adj = {"q":"wa","w":"qeas","e":"wrds","r":"etdf","t":"ryfg",
                        "y":"tugh","u":"yihj","i":"uojk","o":"ipkl","p":"ol",
                        "a":"qwsz","s":"awedxz","d":"serfcx","f":"drtgcv",
                        "g":"ftyhbv","h":"gyujnb","j":"huiknm","k":"jiolm",
                        "l":"kop","z":"asx","x":"zsdc","c":"xdfv","v":"cfgb",
                        "b":"vghn","n":"bhjm","m":"njk"}
                wrong = random.choice(_adj.get(ch.lower(), "e"))
                self.page.keyboard.type(wrong, delay=random.uniform(50, 110))
                time.sleep(random.uniform(0.15, 0.45))
                self.page.keyboard.press("Backspace")
                time.sleep(random.uniform(0.06, 0.18))
            base = random.uniform(55, 160) * speed
            if i < warmup:
                base *= random.uniform(1.4, 2.0)
            if typed and typed[-1] == " ":
                base *= random.uniform(1.2, 1.8)
            if ch in ".!?,":
                base += random.uniform(80, 250)
            if random.random() < 0.06:
                base += random.uniform(150, 500)
            self.page.keyboard.type(ch, delay=0)
            typed += ch
            time.sleep(base / 1000)
        if submit:
            time.sleep(random.uniform(0.4, 1.2))
            self.page.keyboard.press("Enter")


class HumanScroll:
    def __init__(self, page: Page, mouse: HumanMouse, touch: HumanTouch | None = None):
        self.page = page
        self.mouse = mouse
        self.touch = touch

    def scroll(self, amount: int = 600) -> None:
        if self.touch is not None and amount != 0:
            # On touch devices humans flick — swipe instead of wheel ticks.
            self.touch.swipe(0, -amount)
            return
        remaining = amount
        # FIX 16: sometimes a slow reading scroll — small ticks, long gaps.
        slow = random.random() < 0.15
        while remaining > 0:
            tick = random.randint(30, 60) if slow else random.randint(80, 140)
            if random.random() < 0.08 and remaining > 200:
                self.page.mouse.wheel(0, -random.randint(40, 90))
                time.sleep(random.uniform(0.2, 0.6))
                continue
            self.page.mouse.wheel(0, tick)
            remaining -= tick
            time.sleep(random.uniform(0.15, 0.35) if slow
                       else random.uniform(0.05, 0.22))
            if random.random() < 0.12:
                time.sleep(random.uniform(0.4, 1.2))

    def read(self, seconds: float, mouse: HumanMouse) -> None:
        """F-pattern reading: drift, scroll now and then, idle gaps.

        FIX 16: the cursor also 'reads' — it travels to a line, rests
        there while the eyes move, sometimes drifts back up a little.
        Pauses are lognormal-ish (mostly short, sometimes a long stare),
        never a fixed robot beat.
        """
        end = time.time() + seconds
        while time.time() < end:
            r = random.random()
            if r < 0.30:
                mouse.drift(random.uniform(0.5, 1.4))
            elif r < 0.45:
                # Glide the cursor to a new reading spot and rest there.
                mouse.move_to(
                    random.uniform(mouse.vx * 0.15, mouse.vx * 0.85),
                    random.uniform(mouse.vy * 0.2, mouse.vy * 0.8),
                    overshoot=False)
                time.sleep(random.uniform(0.5, 2.2))
            elif r < 0.65:
                self.scroll(random.randint(120, 400))
            elif r < 0.72 and random.random() < 0.5:
                # Re-read: scroll a little back up, like a human does.
                self.scroll_up(random.randint(60, 180))
            else:
                # Mostly short gaps, sometimes a long stare.
                gap = random.uniform(0.6, 1.8)
                if random.random() < 0.18:
                    gap = random.uniform(1.8, 3.5)
                time.sleep(gap)

    def scroll_up(self, amount: int = 120) -> None:
        """Small upward scroll (re-reading)."""
        if self.touch is not None and amount != 0:
            self.touch.swipe(0, amount)
            return
        remaining = amount
        while remaining > 0:
            tick = random.randint(60, 110)
            self.page.mouse.wheel(0, -tick)
            remaining -= tick
            time.sleep(random.uniform(0.05, 0.18))
