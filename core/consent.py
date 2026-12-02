"""Cookie/consent banner dismissal — the #1 blocker on real sites.

Google renders its consent dialog in the visitor's language (Dutch, French,
German, Spanish, ...) and Yandex uses its own gdpr-popup, so hardcoded
English selectors never match. This module detects the banner by visible
button TEXT across languages and dismisses it with one click — via CDP
mouse or a real OS click (xdotool) so screen recordings show a human cursor.

This is cookie-consent handling only, not a captcha/anti-bot bypass.
"""
from __future__ import annotations

import subprocess
import time
from pathlib import Path

from patchright.sync_api import Page

try:
    from core.sandbox import SANDBOX_ENV, XDOTOOL_BIN, XVFB_DISPLAY, _x11_socket
except ImportError:  # standalone use outside the sandbox
    SANDBOX_ENV = {}
    XDOTOOL_BIN = Path("xdotool")
    XVFB_DISPLAY = 99

    def _x11_socket(display: int = XVFB_DISPLAY) -> Path:
        return Path(f"/tmp/.X11-unix/X{display}")

# Yandex gdpr popup v3 — dedicated selectors are the most reliable signal.
YANDEX_BUTTONS = ".gdpr-popup-v3-button_id_all, .gdpr-popup-v3-button_id_mandatory"

ACCEPT_WORDS = [
    "accept all", "accept", "alles accepteren", "accepteren", "allow all",
    "allow essential", "allow", "tout accepter", "alle akzeptieren",
    "aceptar todo", "accetta tutto", "accept all cookies", "got it",
    "i agree", "agree", "i understand", "al right", "ok, got it",
]
REJECT_WORDS = [
    "reject all", "reject", "alles afwijzen", "afwijzen", "tout refuser",
    "refuser", "alle ablehnen", "ablehnen", "rechazar todo", "rechazar",
    "rifiuta tutto", "rifiuta", "deny", "essential only",
]

_JS = """(words) => {
  const hits = [];
  const nodes = document.querySelectorAll(
    'button, a[href], div[role=button], span[role=button], input[type=submit], '
    + '.gdpr-popup-v3-button_id_all, .gdpr-popup-v3-button_id_mandatory');
  for (const el of nodes) {
    const t = (el.innerText || el.textContent || el.value || '').trim().toLowerCase();
    if (!t || t.length > 60) continue;
    if (!words.some(w => t.includes(w))) continue;
    const r = el.getBoundingClientRect();
    if (r.width < 10 || r.height < 10) continue;
    hits.push({x: r.x + r.width / 2, y: r.y + r.height / 2,
               w: r.width, h: r.height, text: t.slice(0, 50)});
  }
  return hits;
}"""


def find_buttons(page: Page, prefer: str = "accept") -> list[dict]:
    """Visible banner buttons, best candidate first."""
    words = REJECT_WORDS if prefer == "reject" else ACCEPT_WORDS
    hits = page.evaluate(_JS, words)
    hits.sort(key=lambda h: h["w"] * h["h"], reverse=True)
    return hits


def present(page: Page) -> bool:
    try:
        return bool(find_buttons(page))
    except Exception:
        return False


def dismiss(page: Page, prefer: str = "accept", os_click: bool = False,
            display: int = XVFB_DISPLAY, attempts: int = 4,
            settle: float = 1.2) -> dict | None:
    """Dismiss a consent/cookie banner. Returns the clicked button info.

    Banners often render AFTER load (async), so this retries over a few
    seconds. With os_click=True the click is a real X11 click at the
    button's on-screen position (includes the browser chrome offset).
    """
    for _ in range(attempts):
        try:
            hits = find_buttons(page, prefer)
            if not hits:
                time.sleep(settle)
                continue
            b = hits[0]
            if os_click and XDOTOOL_BIN.exists() and _x11_socket(display).exists():
                top = page.evaluate("window.outerHeight - window.innerHeight")
                x, y = int(b["x"]), int(top + b["y"])
                env = {**SANDBOX_ENV, "DISPLAY": f":{display}"}
                subprocess.run([str(XDOTOOL_BIN), "mousemove", str(x), str(y)],
                               env=env, capture_output=True)
                time.sleep(0.3)
                subprocess.run([str(XDOTOOL_BIN), "click", "1"],
                               env=env, capture_output=True)
            else:
                page.mouse.click(b["x"], b["y"])
            time.sleep(1.5)
            try:
                if not find_buttons(page, prefer):
                    return b
            except Exception:
                return b
        except Exception:
            time.sleep(settle)
    return None
