"""Macro recorder: watch clicks/typing/scroll, save as replayable automation.

Record a session (bot actions or human takeover actions), then replay it any
number of times — "show once, the bot repeats forever".

API:
    bot.macro_start("my-flow")   # begin recording
    ... do things (or give a human control) ...
    bot.macro_stop()             # save data/macros/my-flow.json
    bot.macro_play("my-flow")    # replay
"""
from __future__ import annotations

import json
import time
from pathlib import Path

MACROS = Path("data/macros")

_HOOK = """
() => {
  if (window.__macroInstalled) return; window.__macroInstalled = true;
  window.__macroLog = [];
  const path = (el) => {
    if (!el || el === document) return "";
    if (el.id) return "#" + CSS.escape(el.id);
    const parts = [];
    while (el && el !== document && parts.length < 4) {
      let s = el.tagName.toLowerCase();
      if (el.id) { parts.unshift("#" + CSS.escape(el.id)); break; }
      const p = el.parentElement;
      if (p) {
        const sibs = [...p.children].filter(c => c.tagName === el.tagName);
        if (sibs.length > 1) s += `:nth-of-type(${sibs.indexOf(el) + 1})`;
      }
      parts.unshift(s); el = p;
    }
    return parts.join(">");
  };
  document.addEventListener("click", e => {
    const el = e.target.closest("a,button,[role=button],input,textarea,select,label") || e.target;
    window.__macroLog.push({t: Date.now(), kind: "click", sel: path(el),
        x: Math.round(e.clientX), y: Math.round(e.clientY), text: (el.innerText || "").slice(0, 40)});
  }, true);
  document.addEventListener("change", e => {
    const el = e.target;
    if (el && (el.tagName === "INPUT" || el.tagName === "TEXTAREA" || el.tagName === "SELECT")) {
      window.__macroLog.push({t: Date.now(), kind: "input", sel: path(el),
          value: (el.value || "").slice(0, 200), type: el.tagName});
    }
  }, true);
  document.addEventListener("keydown", e => {
    if (e.key === "Enter") window.__macroLog.push({t: Date.now(), kind: "key", key: "Enter"});
  }, true);
}
"""


def start(page) -> None:
    page.add_init_script(_HOOK)
    try:
        page.evaluate(_HOOK)
    except Exception:
        pass


def pull(page) -> list[dict]:
    try:
        return page.evaluate("() => window.__macroLog || []")
    except Exception:
        return []


def save(page, name: str) -> str | None:
    events = pull(page)
    if not events:
        return None
    MACROS.mkdir(parents=True, exist_ok=True)
    out = MACROS / f"{name}.json"
    out.write_text(json.dumps({"name": name, "url": page.url, "saved": time.strftime("%Y-%m-%d %H:%M"),
                               "events": events}, indent=1))
    return str(out)


def play(bot, name: str, speed: float = 1.0) -> int:
    """Replay a saved macro through the bot (human-like)."""
    path = MACROS / f"{name}.json"
    data = json.loads(path.read_text())
    events = data.get("events", [])
    prev_t = None
    n = 0
    for ev in events:
        if prev_t is not None:
            gap = min((ev["t"] - prev_t) / 1000.0 / speed, 3.0)
            if gap > 0.15:
                time.sleep(gap * 0.4)
        prev_t = ev["t"]
        try:
            if ev["kind"] == "click" and ev.get("sel") and bot.exists(ev["sel"], 3000):
                bot.click(ev["sel"])
            elif ev["kind"] == "click":
                bot.press(ev.get("x", 400), ev.get("y", 400))
            elif ev["kind"] == "input" and ev.get("sel"):
                bot.fill(ev["sel"], ev.get("value", ""))
            elif ev["kind"] == "key":
                bot.key(ev.get("key", "Enter"))
            n += 1
        except Exception as exc:
            print(f"[macro] step skipped ({ev.get('kind')}): {str(exc)[:60]}")
    return n
