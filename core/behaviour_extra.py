"""
behaviour_extra.py -- Wave2-7: the human behaviours MISSING from headed-browser-2.

Standalone module. No repo imports, no third-party dependencies.
Source of every parameter: 09-human-behaviour.md (sections cited per item).
Items covered (all were "spec only" / "specified, not applied" in that audit):

  A7  long-press          -- 420-650 ms hold, <=2 px drift
  A7+ double-tap          -- two real taps inside Android's double-tap window
  B7  pinch out / in      -- two points, ids 1/2, 60-90 -> 180-260 px,
                             280-420 ms, 10-14 ms steps, centre drift 5-15 px
  B5  overscroll glow /   -- at a known top, 1-in-6 arrivals get one extra
      pull-to-refresh        downward swipe 180-320 px, 300-500 ms settle.
                             The glow/PTR spinner is NEVER faked here: it must
                             come from the real page/compositor (audit B5).
  F1  pressed states      -- drawn Chrome buttons highlight on touch-down,
                             for uniform(0.10, 0.20) s: circular highlight
                             ~48 output px diameter, alpha ~40 grey, or for a
                             pill control a fill darkened by 12 % lightness.
  C4  caret blink         -- ~530 ms on / ~530 ms off (period 1.06 s):
                             visible iff (ft - win_start) mod 1.06 < 0.53

Design
------
Nothing here talks to Playwright / CDP directly. Every gesture builder
returns a list[TouchEvent] on a millisecond timeline, and `play()` drives
any emitter exposing:

    emitter.touch_start(points)   # points: list[dict] CDP-style
    emitter.touch_move(points)
    emitter.touch_end()

so integration into core/human.py::HumanTouch is a thin adapter
(see README.md in this folder). Points already carry the A3/A4 finger
patch (radiusX/radiusY/rotationAngle) and a ramped force, so the missing
behaviours do not re-introduce the point-contact tell.
"""

from __future__ import annotations

import math
import random
import time
from dataclasses import dataclass, field

__all__ = [
    "TouchPoint", "TouchEvent", "play",
    "long_press", "double_tap", "pinch", "pinch_out", "pinch_in",
    "OverscrollDecision", "overscroll_decision", "overscroll_pull",
    "pull_to_refresh_pull",
    "ControlRect", "PressedHighlight", "pressed_highlight_at",
    "new_pressed_duration", "darken_hex",
    "apply_pressed_highlight_pil",
    "CARET_PERIOD_MS", "CARET_ON_MS", "caret_visible", "caret_alpha",
    "finger_patch", "human_delay",
]


# --------------------------------------------------------------------------
# Common primitives (A3 finger patch, A4 force ramp, E2 log-normal delays)
# --------------------------------------------------------------------------

def finger_patch(rng: random.Random) -> dict:
    """A3: a real contact is an ellipse, not a point.

    radiusX 11-19 CSS px, radiusY 9-16 CSS px (at 412 CSS-px width),
    rotationAngle -30..+30 degrees. One patch per contact, held constant
    for the whole sequence (a finger does not change shape mid-gesture).
    """
    return {
        "radiusX": rng.uniform(11.0, 19.0),
        "radiusY": rng.uniform(9.0, 16.0),
        "rotationAngle": rng.uniform(-30.0, 30.0),
    }


def _force_at(frac: float, peak: float) -> float:
    """A4: force ramps in over the first ~30 % and out over the last ~15 %,
    never drawn independently per event (the old teleport tell)."""
    if frac < 0.3:
        return peak * (0.25 + 0.75 * (frac / 0.3))
    if frac > 0.85:
        return peak * (1.0 - 0.6 * ((frac - 0.85) / 0.15))
    return peak


def human_delay(median_s: float = 0.25, sigma: float = 0.35,
                lo: float = 0.08, hi: float = 1.5,
                rng: random.Random | None = None) -> float:
    """E2/A8: log-normal inter-action delay (seconds), not uniform."""
    rng = rng or random
    v = rng.lognormvariate(math.log(median_s), sigma)  # type: ignore[attr-defined]
    return max(lo, min(hi, v))


@dataclass
class TouchPoint:
    x: float
    y: float
    id: int = 1
    force: float = 0.85
    radius_x: float = 15.0
    radius_y: float = 12.0
    rotation: float = 0.0

    def as_cdp(self) -> dict:
        return {"x": round(self.x, 2), "y": round(self.y, 2), "id": self.id,
                "force": round(self.force, 3),
                "radiusX": round(self.radius_x, 2),
                "radiusY": round(self.radius_y, 2),
                "rotationAngle": round(self.rotation, 1)}


@dataclass
class TouchEvent:
    t_ms: float            # offset from gesture start
    action: str            # "start" | "move" | "end"
    points: list[TouchPoint] = field(default_factory=list)

    def cdp_points(self) -> list[dict]:
        return [p.as_cdp() for p in self.points]


def _point(x, y, pid, patch, force):
    return TouchPoint(x=x, y=y, id=pid, force=force,
                      radius_x=patch["radiusX"], radius_y=patch["radiusY"],
                      rotation=patch["rotationAngle"])


def play(events: list[TouchEvent], emitter, sleep=time.sleep) -> None:
    """Drive an emitter through a timeline built by any builder below."""
    last = 0.0
    for ev in events:
        dt = max(0.0, (ev.t_ms - last) / 1000.0)
        if dt:
            sleep(dt)
        last = ev.t_ms
        pts = ev.cdp_points()
        if ev.action == "start":
            emitter.touch_start(pts)
        elif ev.action == "move":
            emitter.touch_move(pts)
        elif ev.action == "end":
            emitter.touch_end()
        else:  # pragma: no cover - defensive
            raise ValueError(f"unknown action {ev.action!r}")


def _gauss_clamped(rng, centre, sigma, lo, hi):
    return max(lo, min(hi, rng.gauss(centre, sigma)))


# --------------------------------------------------------------------------
# A7 -- Long-press
# --------------------------------------------------------------------------

def long_press(x: float, y: float, ms: float | None = None,
               rng: random.Random | None = None) -> list[TouchEvent]:
    """Audit A7 exact spec:

        duration  uniform(420, 650) ms
        drift     <= 2 px over the whole hold (a held finger still wanders
                  a little; exactly 0.0 px for 500 ms is its own tell, so
                  drift is a slow 0.5-2.0 px wander, never more)
        shape     touchStart, a few move samples, touchEnd; no lift-and-
                  retouch in between.

    Use for: link preview, text selection, Shorts pause. Android's own
    long-press timeout is 400-500 ms, hence the 420 ms floor: a shorter
    'long press' is just a slow tap and will not trigger the preview.
    """
    rng = rng or random.Random()
    hold = ms if ms is not None else rng.uniform(420.0, 650.0)
    patch = finger_patch(rng)
    peak = rng.uniform(0.75, 1.0)
    # Wander target within the <=2 px budget, reached smoothly.
    dx = rng.uniform(-2.0, 2.0)
    dy = rng.uniform(-2.0, 2.0)
    mag = math.hypot(dx, dy)
    if mag > 2.0:
        dx, dy = dx * 2.0 / mag, dy * 2.0 / mag

    events = [TouchEvent(0.0, "start", [_point(x, y, 1, patch, peak * 0.3)])]
    # Sample the hold every ~50-80 ms -- enough for the compositor, and
    # sparse like a stationary digitiser report.
    t = rng.uniform(50.0, 80.0)
    while t < hold:
        frac = t / hold
        ease = frac * frac * (3 - 2 * frac)  # smootherstep wander-in
        events.append(TouchEvent(
            t, "move",
            [_point(x + dx * ease, y + dy * ease, 1, patch,
                    _force_at(frac, peak))]))
        t += rng.uniform(50.0, 80.0)
    events.append(TouchEvent(hold, "end", []))
    return events


# --------------------------------------------------------------------------
# Double-tap (A7 companion: "no double-tap anywhere" in the audit)
# --------------------------------------------------------------------------

# Android ViewConfiguration: double-tap timeout 300 ms, min inter-tap
# separation 40 ms. Human thumb double-taps sit well inside that.
DOUBLE_TAP_GAP_MS = (90.0, 180.0)      # lift of tap 1 -> touch-down of tap 2
DOUBLE_TAP_CONTACT_MS = (55.0, 95.0)   # per-tap contact, as audit A5

def double_tap(x: float, y: float,
               rng: random.Random | None = None) -> list[TouchEvent]:
    """Two A5-shaped taps at (nearly) the same spot.

    - each contact uniform(55, 95) ms (audit A5 tap shape)
    - gap between taps uniform(90, 180) ms  (< 300 ms Android timeout,
      > 40 ms minimum, so Chrome reads ONE double-tap / zoom, not two taps)
    - second tap lands with gaussian jitter sigma 4 px in x, 3 px in y,
      clamped to +-10 px -- same thumb, never the identical pixel
    - 30 % of taps get the A5 micro-slip (1-3 px at 18-32 ms into contact)
    """
    rng = rng or random.Random()
    events: list[TouchEvent] = []
    t = 0.0
    for i in range(2):
        cx = x if i == 0 else x + _gauss_clamped(rng, 0.0, 4.0, -10.0, 10.0)
        cy = y if i == 0 else y + _gauss_clamped(rng, 0.0, 3.0, -10.0, 10.0)
        patch = finger_patch(rng)
        peak = rng.uniform(0.75, 1.0)
        contact = rng.uniform(*DOUBLE_TAP_CONTACT_MS)
        events.append(TouchEvent(t, "start",
                                 [_point(cx, cy, 1, patch, peak * 0.3)]))
        if rng.random() < 0.30:
            slip_t = t + rng.uniform(18.0, 32.0)
            if slip_t < t + contact:
                events.append(TouchEvent(slip_t, "move", [_point(
                    cx + rng.uniform(-3.0, 3.0), cy + rng.uniform(-2.0, 2.0),
                    1, patch, peak)]))
        events.append(TouchEvent(t + contact, "end", []))
        t += contact + rng.uniform(*DOUBLE_TAP_GAP_MS)
    return events


# --------------------------------------------------------------------------
# B7 -- Pinch (out = zoom in, in = zoom out)
# --------------------------------------------------------------------------

def pinch(cx: float, cy: float, start_gap: float | None = None,
          end_gap: float | None = None, duration_ms: float | None = None,
          rng: random.Random | None = None) -> list[TouchEvent]:
    """Audit B7 exact spec (pinch-out / zoom-in):

        two points, ids 1 and 2
        separation  60-90 px at start  ->  180-260 px at end
        duration    280-420 ms
        steps       every 10-14 ms
        centre      drifts 5-15 px over the gesture (hands are not a jig)
        axis        a random angle; the two fingers stay roughly opposite

    pinch_in() is the same builder with start/end swapped.
    Separation follows an ease-out curve (fast open, settle) -- fingers
    accelerate apart, they do not move at constant velocity.
    Do NOT use this to fake a zoom via JS `scale`: emit the real two-point
    sequence and let Chromium produce the pinch zoom (audit B7).
    """
    rng = rng or random.Random()
    g0 = start_gap if start_gap is not None else rng.uniform(60.0, 90.0)
    g1 = end_gap if end_gap is not None else rng.uniform(180.0, 260.0)
    dur = duration_ms if duration_ms is not None else rng.uniform(280.0, 420.0)
    angle = rng.uniform(0.0, math.tau)
    ux, uy = math.cos(angle), math.sin(angle)
    drift_mag = rng.uniform(5.0, 15.0)
    drift_ang = rng.uniform(0.0, math.tau)
    dx, dy = drift_mag * math.cos(drift_ang), drift_mag * math.sin(drift_ang)
    patches = [finger_patch(rng), finger_patch(rng)]
    peaks = [rng.uniform(0.75, 1.0), rng.uniform(0.75, 1.0)]

    def points_at(frac):
        gap = g0 + (g1 - g0) * (1 - (1 - frac) ** 2)  # ease-out
        mx, my = cx + dx * frac, cy + dy * frac
        half = gap / 2.0
        return [
            _point(mx - ux * half, my - uy * half, 1, patches[0],
                   _force_at(frac, peaks[0])),
            _point(mx + ux * half, my + uy * half, 2, patches[1],
                   _force_at(frac, peaks[1])),
        ]

    events = [TouchEvent(0.0, "start", points_at(0.0))]
    t, step = 0.0, rng.uniform(10.0, 14.0)
    while t < dur:
        t = min(dur, t + step)
        events.append(TouchEvent(t, "move", points_at(t / dur)))
        step = rng.uniform(10.0, 14.0)
    events.append(TouchEvent(dur, "end", []))
    return events


def pinch_out(cx, cy, rng=None, **kw):
    """Fingers spread: zoom in. Defaults are the B7 ranges."""
    return pinch(cx, cy, rng=rng, **kw)


def pinch_in(cx, cy, rng=None, **kw):
    """Fingers close: zoom out (B7 ranges reversed)."""
    kw.setdefault("start_gap", None)
    rng = rng or random.Random()
    start = kw.pop("start_gap") or rng.uniform(180.0, 260.0)
    end = kw.pop("end_gap", None) or rng.uniform(60.0, 90.0)
    return pinch(cx, cy, start_gap=start, end_gap=end, rng=rng, **kw)


# --------------------------------------------------------------------------
# B5 -- Overscroll glow / pull-to-refresh
# --------------------------------------------------------------------------

@dataclass
class OverscrollDecision:
    do_pull: bool
    pull_px: float = 0.0        # extra downward swipe distance at the top
    settle_ms: float = 0.0      # 300-500 ms glow/stretch settle beat


def overscroll_decision(rng: random.Random | None = None) -> OverscrollDecision:
    """Audit B5 exact spec: at a KNOWN top, 1-in-6 arrivals get one extra
    downward swipe of 180-320 px and a 300-500 ms settle. Every arrival
    overscrolling is as staged as none ever doing it."""
    rng = rng or random.Random()
    if rng.random() >= 1.0 / 6.0:
        return OverscrollDecision(do_pull=False)
    return OverscrollDecision(
        do_pull=True,
        pull_px=rng.uniform(180.0, 320.0),
        settle_ms=rng.uniform(300.0, 500.0),
    )


def overscroll_pull(x: float, y_top: float, decision: OverscrollDecision,
                    rng: random.Random | None = None) -> list[TouchEvent]:
    """The extra downward drag at the top of the page.

    This is a *drag*, not a flick (audit B6: <350 px / boundary gestures
    keep the finger down, smootherstep, 250-450 ms): if the finger left
    with velocity, Chromium would fling, not stretch. Emitting the real
    drag is what makes the real compositor draw the overscroll glow /
    stretch -- this module deliberately contains NO glow rendering
    (audit B5: 'Do not fake the glow in the overlay').
    """
    rng = rng or random.Random()
    if not decision.do_pull:
        return []
    dist = decision.pull_px
    dur = rng.uniform(250.0, 450.0)
    patch = finger_patch(rng)
    peak = rng.uniform(0.75, 1.0)
    events = [TouchEvent(0.0, "start", [_point(x, y_top, 1, patch, peak * 0.3)])]
    t, step = 0.0, rng.uniform(10.0, 16.0)
    while t < dur:
        t = min(dur, t + step)
        frac = t / dur
        ease = frac * frac * (3 - 2 * frac)  # smootherstep: v=0 at lift
        events.append(TouchEvent(t, "move", [_point(
            x, y_top + dist * ease, 1, patch, _force_at(frac, peak))]))
        step = rng.uniform(10.0, 16.0)
    events.append(TouchEvent(dur, "end", []))
    return events


def pull_to_refresh_pull(x: float, y_top: float,
                         rng: random.Random | None = None) -> list[TouchEvent]:
    """A deliberate pull-to-refresh: same drag shape as overscroll_pull,
    but long enough to cross Chrome's PTR trigger and held briefly.

    Parameters (Android Chrome PTR, for integration reference):
      - pull distance 220-320 px at 720-wide output (~110-160 dp):
        comfortably past the trigger threshold, not a maximal yank;
      - drag duration 300-500 ms, smootherstep (finger stays in control);
      - hold at full pull 80-180 ms before release -- real users pause
        when the spinner/arrow appears, they do not release mid-motion;
      - after release, the caller should WAIT for the reload (log-normal,
        median ~900 ms) instead of acting on a fixed sleep.
    The spinner, glow and reload are the browser's own -- never drawn.
    """
    rng = rng or random.Random()
    decision = OverscrollDecision(True, rng.uniform(220.0, 320.0),
                                  rng.uniform(300.0, 500.0))
    events = overscroll_pull(x, y_top, decision, rng=rng)
    if events:
        hold = rng.uniform(80.0, 180.0)
        last_move = events[-2]
        events[-1] = TouchEvent(last_move.t_ms + hold, "end", [])
    return events


# --------------------------------------------------------------------------
# F1 -- Pressed states for drawn Chrome buttons (mobile_overlay.py)
# --------------------------------------------------------------------------

@dataclass
class ControlRect:
    """A drawn control in OUTPUT (composited frame) pixels."""
    name: str
    x: float
    y: float
    w: float
    h: float
    kind: str = "icon"          # "icon" (circular highlight) | "pill"

    def contains(self, px: float, py: float) -> bool:
        return self.x <= px <= self.x + self.w and self.y <= py <= self.y + self.h

    @property
    def centre(self) -> tuple[float, float]:
        return (self.x + self.w / 2.0, self.y + self.h / 2.0)


@dataclass
class PressedHighlight:
    control: str
    cx: float
    cy: float
    diameter: float             # ~48 output px for icon controls
    alpha: int                  # ~40 (grey, on white) at full press
    pill_darken: float          # 0.12 => fill lightness -12 % for pills
    kind: str


# Suggested rects are deliberately NOT hard-coded: the audit (F1) says the
# rects must come from the visual team's measured control positions
# (e.g. menu button, tab-count button, nav back at (185, 1241) in the
# audited build, NTP pill). Pass measured ControlRects in from the caller.

def pressed_highlight_at(controls: list[ControlRect], tap_x: float,
                         tap_y: float, tap_t: float, frame_t: float,
                         duration: float | None = None,
                         rng: random.Random | None = None
                         ) -> PressedHighlight | None:
    """Audit F1 exact spec:

        highlight starts ON TOUCH-DOWN (t = tap_t), before any menu opens
        lifetime   uniform(0.10, 0.20) s -- pass `duration` per tap and
                   reuse it for every frame of that tap (re-rolling per
                   frame would flicker); if None a 0.15 s nominal is used
        icon btn   circular highlight, diameter ~48 output px, grey at
                   alpha ~40, centred on the control (not on the finger:
                   the highlight belongs to the button)
        pill       fill darkened by 12 % lightness instead of a circle

    Returns None when the tap misses every control, or the frame is
    outside [tap_t, tap_t + duration). Fade: full alpha for the first
    60 % of the lifetime, then linear fade to 0 -- Android's highlight
    releases with the finger, it does not pop off in one frame.
    """
    dur = duration if duration is not None else 0.15
    age = frame_t - tap_t
    if age < 0.0 or age >= dur:
        return None
    for c in controls:
        if not c.contains(tap_x, tap_y):
            continue
        cx, cy = c.centre
        fade = 1.0 if age < 0.6 * dur else 1.0 - (age - 0.6 * dur) / (0.4 * dur)
        if c.kind == "pill":
            return PressedHighlight(c.name, cx, cy, 0.0, 0,
                                    0.12 * fade, "pill")
        return PressedHighlight(c.name, cx, cy, 48.0,
                                int(round(40 * fade)), 0.0, "icon")
    return None


def new_pressed_duration(rng: random.Random | None = None) -> float:
    """Roll the F1 lifetime ONCE per tap: uniform(0.10, 0.20) s."""
    return (rng or random.Random()).uniform(0.10, 0.20)


def apply_pressed_highlight_pil(image, hl: PressedHighlight):
    """Optional PIL renderer (kept dependency-free: PIL imported lazily).

    `image` is a PIL.Image in RGB/RGBA. Icon: draws the grey circle at
    alpha hl.alpha centred on the control. Pill: caller should instead
    darken the pill's own fill by hl.pill_darken when redrawing it --
    a translucent black ellipse over a pill looks wrong, so for pills
    this function draws nothing and returns the image unchanged.
    """
    if hl is None or hl.kind == "pill":
        return image
    from PIL import Image, ImageDraw  # lazy, optional
    overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    r = hl.diameter / 2.0
    d.ellipse([hl.cx - r, hl.cy - r, hl.cx + r, hl.cy + r],
              fill=(128, 128, 128, hl.alpha))
    base = image.convert("RGBA")
    return Image.alpha_composite(base, overlay)


def darken_hex(hex_colour: str, lightness_drop: float = 0.12) -> str:
    """Pill pressed fill: reduce lightness by 12 % (F1) in HSL space."""
    h = hex_colour.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
    mx, mn = max(r, g, b), min(r, g, b)
    light = (mx + mn) / 2.0
    if mx == mn:
        hue = sat = 0.0
    else:
        d = mx - mn
        sat = d / (2.0 - mx - mn) if light > 0.5 else d / (mx + mn)
        if mx == r:
            hue = ((g - b) / d) % 6
        elif mx == g:
            hue = (b - r) / d + 2
        else:
            hue = (r - g) / d + 4
        hue *= 60.0
    light = max(0.0, light - lightness_drop)
    c = (1 - abs(2 * light - 1)) * sat
    x_ = c * (1 - abs((hue / 60.0) % 2 - 1))
    m = light - c / 2.0
    seg = int(hue // 60) % 6
    rgb = [(c, x_, 0), (x_, c, 0), (0, c, x_), (0, x_, c),
           (x_, 0, c), (c, 0, x_)][seg]
    return "#" + "".join(f"{int(round((v + m) * 255)):02X}" for v in rgb)


# --------------------------------------------------------------------------
# C4 -- Caret blink
# --------------------------------------------------------------------------

CARET_PERIOD_MS = 1060.0   # ~530 on / ~530 off
CARET_ON_MS = 530.0

def caret_phase(elapsed_ms: float) -> float:
    return elapsed_ms % CARET_PERIOD_MS


def caret_visible(elapsed_ms: float) -> bool:
    """Audit C4 exact one-liner, in ms form:

        draw caret only when (ft - win_start) mod 1.06 < 0.53

    `elapsed_ms` is (frame_time - window_start) in milliseconds, using
    the SAME clock the overlay uses for the suggestions window, so the
    blink is phase-locked to the window opening -- not to wall time
    (a free-running blink would be at a random phase in every shot).
    Negative elapsed (frame before the window) is never visible.
    """
    if elapsed_ms < 0:
        return False
    return caret_phase(elapsed_ms) < CARET_ON_MS


def caret_alpha(elapsed_ms: float) -> int:
    """Hard on/off (255/0). Android's text caret does not fade; a faded
    caret is a new tell, not a softer one."""
    return 255 if caret_visible(elapsed_ms) else 0
