"""Touch event log for the mobile overlay converter (Fix 19, LOCAL COPY ONLY).

The recorder films the desktop Chrome window; the converter (core/mobile_overlay.py)
crops the page and draws a fake phone UI on top. A real phone screen recording
also shows a touch ripple wherever the finger lands — without it, taps and
swipes look dead. This module records every real touch with its timestamp
(relative to the recording start) so the converter can draw the ripple at
exactly the right place and time.

Coordinates are page CSS pixels (viewport origin), as used by HumanTouch.
The converter maps them into the 720x1280 output. Events that happen on the
*fake* phone UI itself (e.g. tapping the tab-count button in the drawn
address bar) are logged in output coordinates instead — space="out".

Events:
  tap        {t, x, y, space}            finger lands, ripple 0.6s
  swipe      {t, x0,y0,x1,y1, dur, pts}  finger path; ripple follows the path
  tab_count  {t, count}                  address-bar tab counter changes
  tabs_open  {t}                         tab switcher opens (ripple on tab button)
  tabs_close {t, card}                   switcher closes, tab <card> selected
"""
from __future__ import annotations

import json
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

_events: list[dict] = []
_t0: float | None = None
_wall_t0: datetime | None = None


def start() -> None:
    """Mark recording start. Call right when the recorder starts."""
    global _t0, _wall_t0
    _events.clear()
    _t0 = time.monotonic()
    _wall_t0 = datetime.now(ZoneInfo("Asia/Karachi"))


def now() -> float:
    """Seconds since recording start (0.0 if start() was never called)."""
    return time.monotonic() - _t0 if _t0 is not None else 0.0


def wall_start() -> datetime | None:
    return _wall_t0


def record(kind: str, **fields) -> dict:
    ev = {"kind": kind, "t": round(now(), 3), **fields}
    _events.append(ev)
    return ev


def tap(x: float, y: float, space: str = "page") -> dict:
    return record("tap", x=round(x, 1), y=round(y, 1), space=space)


def key(char: str, x: float, y: float, w: float = 64,
        h: float = 63) -> dict:  # AUDIT-08: was 82 (stale Fix 21 pitch-as-height)
    """A keypress on the DRAWN Gboard (Fix 22): the real desktop Chrome
    has no on-screen keyboard, so the task types with the hardware
    keyboard while logging each keystroke with the drawn key's output
    coordinates + timestamp. The converter renders the ripple + key
    highlight and grows the omnibox text letter by letter, so typing
    finally looks real instead of the whole query popping in at once."""
    return record("key", char=char, x=round(x, 1), y=round(y, 1),
                  w=round(w, 1), h=round(h, 1), space="out")


def swipe(x0: float, y0: float, x1: float, y1: float, dur: float,
          pts: list | None = None) -> dict:
    return record("swipe", x0=round(x0, 1), y0=round(y0, 1),
                  x1=round(x1, 1), y1=round(y1, 1), dur=round(dur, 3),
                  pts=[[round(px, 1), round(py, 1)] for px, py in pts] if pts else None)


def tab_count(count: int) -> dict:
    return record("tab_count", count=count)


def tabs_open(x: float, y: float) -> dict:
    """Tab switcher opens; (x, y) = tap point on the tab-count button (output coords)."""
    return record("tabs_open", x=round(x, 1), y=round(y, 1))


def tabs_close(card: int, x: float, y: float) -> dict:
    """Switcher closes, tab <card> chosen; (x, y) = tap point on the card (output coords)."""
    return record("tabs_close", card=card, x=round(x, 1), y=round(y, 1))


# ---- Fix 20: full-screen drawn windows (NTP / suggestions / menu) ----
def win_open(name: str, **fields) -> dict:
    """A drawn full-screen window opens, e.g. win_open("ntp"),
    win_open("suggest", query="wikipedia"), win_open("menu")."""
    return record(f"{name}_open", **fields)


def win_close(name: str, **fields) -> dict:
    return record(f"{name}_close", **fields)


def domain(addr: str) -> dict:
    """Address-bar text changes (navigation to a new host/path)."""
    return record("domain", addr=addr)


def pop_last() -> dict | None:
    """Remove the most recently logged event (e.g. a tap that missed and
    will be retried — its ripple must not stay in the video)."""
    return _events.pop() if _events else None


def save(path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "wall_start": _wall_t0.isoformat() if _wall_t0 else None,
        "events": _events,
    }
    path.write_text(json.dumps(payload, indent=1))
    return path


def load(path: str | Path) -> dict:
    return json.loads(Path(path).read_text())
