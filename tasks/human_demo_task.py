"""Human-feel test (LOCAL ONLY task file, Fix 16).

Target: local testserver page http://127.0.0.1:8788/human_demo.html
(start it first: python -m http.server 8788 -d testserver).

Flow: open page -> hover + click Like -> click search field + type
-> read/scroll -> click Subscribe -> click comment box + type -> idle drift.
The full-browser x11grab recording starts ONLY once the page is loaded,
so the first frame is the page + address bar, never a blank screen.

Every action logs its timestamp (seconds since recording start) to
data/human_demo_actions.json so frames can be pulled from the MP4 at the
exact moments: hover-before-click, I-beam over the field, mid-typing,
cursor resting while reading.
"""
import json
import time
from pathlib import Path

URL = "http://127.0.0.1:8788/human_demo.html"


def run(bot) -> None:
    page = bot.page
    actions: list[dict] = []
    t0 = [None]

    def mark(label: str) -> None:
        if t0[0] is not None:
            actions.append({"t": round(time.time() - t0[0], 1), "label": label})
        print(f"[human-demo] {label} (t={actions[-1]['t'] if actions else '?'})")

    recorder = None
    try:
        bot.goto(URL, read_seconds=1.0)
        print("[human-demo] title:", page.title())
        print("[human-demo] xptr enabled:", bot.mouse.xptr.enabled,
              "start pos:", bot.mouse.xptr.pos())

        # FIX 14 pattern: recording starts only after the page is loaded.
        from core.recorder import Recorder
        recorder = Recorder(fps=10)
        rec_path = recorder.start()
        t0[0] = time.time()
        print(f"[human-demo] x11 recording started: {rec_path}")
        time.sleep(0.5)

        # 1. Hover the Like button — the viewer must see the cursor arrive
        #    and rest on it BEFORE any click happens.
        bot.hover("#like-btn")
        mark("hover like-btn (cursor rests on button)")
        time.sleep(0.8)

        # 2. Deliberate click — arrive -> settle -> press.
        bot.click("#like-btn")
        mark("click like-btn")
        status = page.locator("#status").inner_text()
        print("[human-demo] status after like:", status)
        assert "Liked!" in status, "like click did not register"
        time.sleep(0.5)

        # 3. Click the search field, then type — the I-beam must be visible
        #    over the field before typing starts, caret blinking in it.
        bot.click("#search")
        mark("click search field (I-beam + caret should show)")
        time.sleep(0.6)
        focused = page.evaluate("() => document.activeElement && document.activeElement.id")
        print("[human-demo] focused element:", focused)
        assert focused == "search", "search field not focused"
        bot.typing.type_focused("how to make chai")
        mark("typed 'how to make chai' in search")
        val = page.locator("#search").input_value()
        print("[human-demo] search value:", repr(val))
        assert val == "how to make chai", f"typed text wrong: {val!r}"
        time.sleep(0.5)

        # 4. Read + scroll like a human (F-pattern, pauses, drift).
        mark("reading + scrolling")
        bot.read(5.0)

        # 5. Subscribe button.
        bot.hover("#sub-btn")
        mark("hover sub-btn")
        time.sleep(0.6)
        bot.click("#sub-btn")
        mark("click sub-btn")
        status = page.locator("#status").inner_text()
        print("[human-demo] status after subscribe:", status)
        assert "Subscribed!" in status, "subscribe click did not register"

        # 6. Comment box — second typing sample (typo + correction may occur).
        bot.click("#comment")
        mark("click comment box (I-beam + caret)")
        time.sleep(0.6)
        bot.typing.type_focused("great video, very helpful")
        mark("typed comment")
        cval = page.locator("#comment").input_value()
        print("[human-demo] comment value:", repr(cval))

        # 7. Idle drift — the cursor wanders a little while 'thinking'.
        mark("idle drift")
        bot.mouse.drift(2.0)
        mark("done")
        print("[human-demo] PASS — all clicks/typing registered")
    finally:
        if recorder is not None:
            out = recorder.stop()
            print(f"[human-demo] recording saved: {out}")
        Path("data/human_demo_actions.json").write_text(
            json.dumps(actions, indent=2))
        print("[human-demo] action log:", actions)
