"""High-level Bot API: page + human engine (mouse, touch, typing, scroll) + captcha + utils."""
from __future__ import annotations

import json
import os
import random
import re
import time
from pathlib import Path

from patchright.sync_api import Locator, Page

from core.captcha import ensure_clear
from core.live import wait_for_agent_control
from core.raw_input import raw_press
from core.human import HumanMouse, HumanScroll, HumanTouch, HumanTyping, pause


class Bot:
    def __init__(self, page: Page, block_images: bool | None = None, touch: bool = False,
                 auto_dialogs: bool = True):
        self.page = page
        self.mouse = HumanMouse(page)
        self.touch_engine = HumanTouch(page) if touch else None
        self.typing = HumanTyping(page, self.mouse)
        self.scroller = HumanScroll(page, self.mouse, touch=self.touch_engine)
        self.control_gate = wait_for_agent_control
        if auto_dialogs:
            # Unhandled JS dialogs (alert/confirm/beforeunload) freeze automation.
            self.page.on("dialog", lambda d: self._handle_dialog(d))
        self.block_images = (
            os.getenv("BLOCK_IMAGES", "0") == "1" if block_images is None else block_images
        )
        if self.block_images:
            self._install_image_block()

    def _handle_dialog(self, dialog) -> None:
        try:
            print(f"[bot] dialog '{dialog.type}': {dialog.message[:80]} -> dismiss")
            dialog.dismiss()
        except Exception:
            pass

    def _gate(self) -> None:
        """Pause while a human has live control (see live.py / --live)."""
        if self.control_gate:
            self.control_gate()

    def ask_human(self, message: str, wait_for_takeover: float = 0.0) -> None:
        """Raise a help flag in the live viewer ('🆘 Agent asks: ...').

        With wait_for_takeover > 0, also block until a human takes control
        (or the timeout passes); control returns via the viewer's button.
        """
        try:
            p = Path("data/live_help.json")
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps({"message": str(message)[:200],
                                     "ts": time.strftime("%H:%M:%S")}))
            print(f"[bot] asked human for help: {message}")
        except Exception:
            return
        try:
            from core.alerts import notify
            link = ""
            try:
                st = json.loads(Path("data/live_state.json").read_text())
                links = st.get("links", {})
                link = links.get("public") or links.get("network") or links.get("local") or ""
            except Exception:
                pass
            notify(f"Agent needs help: {message}", link)
        except Exception:
            pass
        if wait_for_takeover > 0:
            deadline = time.time() + wait_for_takeover
            while time.time() < deadline:
                try:
                    if json.loads(Path("data/live_state.json").read_text()).get("controller") == "human":
                        break
                except Exception:
                    break
                time.sleep(1)
            self._gate()

    def _install_image_block(self) -> None:
        self.page.route(
            "**/*",
            lambda route: route.abort()
            if route.request.resource_type in ("image", "media", "font")
            else route.continue_(),
        )

    # ---------- navigation ----------
    def goto(self, url: str, read_seconds: float = 2.0, retries: int = 1) -> None:
        self._gate()
        for attempt in range(retries + 1):
            try:
                self.page.goto(url, wait_until="domcontentloaded", timeout=60000)
                break
            except Exception:
                if attempt >= retries:
                    raise
                time.sleep(2)
        pause(0.5, 1.5)
        ensure_clear(self.page)
        if read_seconds:
            self.arrival(read_seconds)

    def arrival(self, seconds: float = 2.0) -> None:
        """Human entry on a new page: settle, look around, then read.

        FIX 16: the old version teleported the tracked mouse position to a
        random screen edge — with the real X pointer now synced, that jump
        would be visible in the recording. A human does not teleport: the
        cursor is where they left it, glides somewhere central, drifts a
        little, then reads.
        """
        if self.touch_engine is not None:
            if seconds:
                self.scroller.read(seconds, self.mouse)
            return
        vp = self.page.viewport_size or {"width": 1600, "height": 900}
        self.mouse.move_to(vp["width"] * random.uniform(0.3, 0.7),
                           vp["height"] * random.uniform(0.3, 0.6))
        self.mouse.drift(random.uniform(0.4, 1.0))
        self.scroller.read(seconds, self.mouse)

    # ---------- desktop interaction ----------
    def click(self, selector: str, timeout: int = 15000) -> None:
        self._gate()
        loc = self._visible(selector, timeout)
        if loc is None:
            raise TimeoutError(f"not visible: {selector}")
        if self.touch_engine is not None:
            # Touch-emulated pages ignore synthetic mouse events - tap instead.
            if not self.touch_engine.tap_locator(loc):
                raise TimeoutError(f"no bounding box: {selector}")
            return
        self.mouse.click(loc)

    def hover(self, selector: str, timeout: int = 15000) -> None:
        loc = self._visible(selector, timeout)
        if loc is None:
            raise TimeoutError(f"not visible: {selector}")
        if self.mouse.hover(loc) is None:
            raise TimeoutError(f"no bounding box: {selector}")

    def key(self, key: str, delay: float = 0.12) -> None:
        """Press a keyboard key (Enter, Escape, Tab, ArrowDown, Control+a, ...)."""
        self._gate()
        time.sleep(random.uniform(delay, delay * 2.5))
        self.page.keyboard.press(key)
        time.sleep(random.uniform(0.05, 0.2))

    def type(self, selector: str, text: str, submit: bool = False, timeout: int = 15000) -> None:
        self._gate()
        loc = self._visible(selector, timeout)
        if loc is None:
            raise TimeoutError(f"not visible: {selector}")
        self.typing.type(loc, text, submit=submit)

    def _element_shot(self, selector: str, timeout: int = 10000) -> bytes | None:
        """Screenshot one element as PNG bytes (page first, then any iframe)."""
        loc = self._visible(selector, timeout)
        if loc is not None:
            try:
                return loc.screenshot()
            except Exception:
                pass
        for f in self.page.frames:
            try:
                fl = f.locator(selector).first
                fl.wait_for(state="visible", timeout=2000)
                return fl.screenshot()
            except Exception:
                continue
        return None

    def ocr_captcha(self, img_sel: str, input_sel: str, timeout: int = 10000) -> str:
        """Read an image-text CAPTCHA with local ddddocr OCR and type the answer.

        Screenshots the <img> at img_sel, runs ddddocr on it — raw image
        first, then preprocessed variants (grayscale 2x upscale, threshold)
        until two variants agree or a plausible answer is found — cleans the
        answer to A-Z0-9, types it into input_sel with human typing, and
        returns the recognised text ('' when nothing was read).
        Needs ddddocr installed; raises TimeoutError if the image is missing.
        """
        self._gate()
        shot = self._element_shot(img_sel, timeout)
        if shot is None:
            raise TimeoutError(f"captcha image not visible: {img_sel}")
        from core.free_solver import ocr_image_bytes
        text = ocr_image_bytes(shot)
        print(f"[bot] ocr_captcha: {text!r}")
        if text:
            self.type(input_sel, text, timeout=timeout)
        return text

    # ---------- mobile (touch) interaction ----------
    def tap(self, selector: str, timeout: int = 15000) -> None:
        """Human tap on an element (mobile device profiles)."""
        self._gate()
        if self.touch_engine is None:
            self.click(selector, timeout=timeout)
            return
        loc = self._visible(selector, timeout)
        if loc is None:
            raise TimeoutError(f"not visible: {selector}")
        if not self.touch_engine.tap_locator(loc):
            raise TimeoutError(f"no bounding box: {selector}")

    def tap_at(self, x: float, y: float) -> None:
        """Human tap at absolute page coordinates."""
        self._gate()
        if self.touch_engine is None:
            self.mouse.click_at(x, y)
            return
        self.touch_engine.tap(x, y)

    def press(self, x: float, y: float) -> None:
        """Overlay-safe press at absolute page coordinates (raw CDP input events).

        Works where Playwright's hit-tested clicks fail (overlays, cross-origin
        iframes) and automatically uses touch taps on mobile profiles.
        """
        self._gate()
        raw_press(self.page, x, y, touch=self.touch_engine is not None)

    def click_text(self, text: str, timeout: int = 15000) -> None:
        """Click the first visible element whose text contains `text`."""
        sel = f"text={text}"
        self.click(sel, timeout=timeout)

    def swipe(self, dx: float, dy: float) -> None:
        """Human swipe (e.g. dy=-400 flicks the page up / scrolls down)."""
        self._gate()
        if self.touch_engine is None:
            self.scroller.scroll(int(-dy))
            return
        self.touch_engine.swipe(dx, dy)

    def _visible(self, selector: str, timeout: int) -> Locator | None:
        loc = self.page.locator(selector).first
        try:
            loc.wait_for(state="visible", timeout=timeout)
        except Exception:
            return None
        return loc

    def scroll(self, amount: int = 600) -> None:
        self._gate()
        self.scroller.scroll(amount)

    def scroll_to(self, selector: str, timeout: int = 10000) -> None:
        self.page.locator(selector).first.scroll_into_view_if_needed(timeout=timeout)
        pause(0.3, 0.8)

    def wait_for(self, selector: str, timeout: int = 15000) -> bool:
        return self._visible(selector, timeout) is not None

    # ---------- iframes (elements inside <iframe> are invisible to page.click) ----------
    def _frame(self, needle: str):
        for f in self.page.frames:
            if needle in (f.url or ""):
                return f
        raise TimeoutError(f"no iframe matching: {needle}")

    def click_in_frame(self, frame_needle: str, selector: str, timeout: int = 15000) -> None:
        """Human click on an element inside an iframe, overlay-safe (raw CDP press)."""
        f = self._frame(frame_needle)
        loc = f.locator(selector).first
        loc.wait_for(state="visible", timeout=timeout)
        box = loc.bounding_box()
        if not box:
            raise TimeoutError(f"no bounding box in frame: {selector}")
        self.press(box["x"] + box["width"] * random.uniform(0.4, 0.6),
                   box["y"] + box["height"] * random.uniform(0.4, 0.6))

    def type_in_frame(self, frame_needle: str, selector: str, text: str,
                      submit: bool = False, timeout: int = 15000) -> None:
        """Human typing into an input inside an iframe."""
        self.click_in_frame(frame_needle, selector, timeout)
        # FIX 16: was a flat keyboard.type(delay=40-110) — uniform robot
        # typing. Use the same per-character human model as normal typing
        # (bursts, warmup, pauses, typos) on the now-focused field.
        time.sleep(random.uniform(0.3, 0.7))
        self.typing.type_focused(text, submit=submit)

    def eval_in_frame(self, frame_needle: str, expression: str, arg=None):
        f = self._frame(frame_needle)
        return f.evaluate(expression, arg) if arg is not None else f.evaluate(expression)

    # ---------- tabs ----------
    def tab_urls(self) -> list[str]:
        return [(p.url or "")[:120] for p in self.page.context.pages]

    def new_tab(self, url: str = "about:blank", activate: bool = True) -> Page:
        page = self.page.context.new_page()
        if activate:
            self.page = page
            # FIX 19: build the touch engine BEFORE the scroller — the old
            # order gave the scroller the previous tab's touch engine, so
            # read-scrolls swiped in the old tab's (wrong) coordinate space.
            self.touch_engine = HumanTouch(page) if self.touch_engine else None
            self.mouse = HumanMouse(page)
            self.typing = HumanTyping(page, self.mouse)
            self.scroller = HumanScroll(page, self.mouse, touch=self.touch_engine)
        if url and url != "about:blank":
            self.goto(url) if activate else page.goto(url, wait_until="domcontentloaded")
        return page

    def switch_tab(self, index_or_url: int | str) -> None:
        pages = self.page.context.pages
        if isinstance(index_or_url, int):
            page = pages[index_or_url]
        else:
            page = next(p for p in pages if index_or_url in (p.url or ""))
        page.bring_to_front()
        self.page = page
        # FIX 19: the touch engine is bound to a page — rebuild it for the
        # tab we switched to, before the scroller takes a reference to it.
        self.touch_engine = HumanTouch(page) if self.touch_engine else None
        self.mouse = HumanMouse(page)
        self.typing = HumanTyping(page, self.mouse)
        self.scroller = HumanScroll(page, self.mouse, touch=self.touch_engine)

    # ---------- dropdowns ----------
    def select_option(self, selector: str, value: str = "", label: str = "", timeout: int = 15000) -> None:
        """Pick an option of a <select>; match by value or visible label."""
        loc = self._visible(selector, timeout)
        if loc is None:
            raise TimeoutError(f"not visible: {selector}")
        if self.touch_engine is not None:
            self.tap(selector, timeout=timeout)
        else:
            self.mouse.click(loc)
        pause(0.2, 0.5)
        if label:
            loc.select_option(label=label)
        else:
            loc.select_option(value)

    # ---------- sessions (cookies + localStorage) ----------
    def save_session(self, path: str = "data/session.json") -> str:
        """Export cookies + localStorage so logins survive even a wiped profile."""
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.page.context.storage_state(path=path)
        return path

    def load_session(self, path: str = "data/session.json") -> None:
        """Restore cookies from a saved session into the current context."""
        state = json.loads(Path(path).read_text())
        self.page.context.add_cookies(state.get("cookies", []))

    def read(self, seconds: float = 4.0) -> None:
        self.scroller.read(seconds, self.mouse)

    def wait_captcha(self) -> bool:
        return ensure_clear(self.page)

    # ---------- helpers ----------
    def notify(self, text: str) -> bool:
        """Push a notification to the operator (Telegram/webhook if configured)."""
        from core.alerts import notify
        return notify(text)

    # ---------- macro recorder ----------
    def macro_start(self) -> None:
        """Start recording clicks/typing (macro)."""
        from core import macro
        macro.start(self.page)
        self._macro_on = True

    def macro_stop(self, name: str) -> str | None:
        from core import macro
        self._macro_on = False
        out = macro.save(self.page, name)
        print(f"[bot] macro saved: {out}" if out else "[bot] nothing recorded")
        return out

    def macro_play(self, name: str, speed: float = 1.0) -> int:
        """Replay a saved macro (human-like)."""
        self._gate()
        from core import macro
        return macro.play(self, name, speed)

    def macro_list(self) -> list[str]:
        d = Path("data/macros")
        return sorted(p.stem for p in d.glob("*.json")) if d.exists() else []

    def fill(self, selector: str, text: str, timeout: int = 15000) -> None:
        """Fast fill (no human typing) for hidden inputs or speed-critical fields."""
        self._gate()
        self.page.locator(selector).first.fill(text, timeout=timeout)

    def eval_js(self, expression: str, arg=None):
        """Run JavaScript in the page and return the result."""
        return self.page.evaluate(expression, arg) if arg is not None else self.page.evaluate(expression)

    def text(self, selector: str, timeout: int = 10000) -> str:
        return self.page.locator(selector).first.inner_text(timeout=timeout)

    def exists(self, selector: str, timeout: int = 3000) -> bool:
        return self._visible(selector, timeout) is not None

    def screenshot(self, name: str | None = None) -> str:
        path = f"data/recordings/{name or 'shot'}_{int(time.time())}.png"
        self.page.screenshot(path=path, full_page=False)
        return path
