"""Connect to a real, headed Chrome via CDP using Patchright (stealth Playwright fork).

Pattern: Chrome is launched first (Docker entrypoint or launch_local_chrome),
then we connect over CDP. This keeps Chrome's full real UI visible
(tabs, address bar, downloads, everything) with a minimal automation fingerprint.
"""
from __future__ import annotations

import os
import subprocess
import time
import shutil
import socket
from contextlib import contextmanager

from patchright.sync_api import sync_playwright, Browser, BrowserContext, Page, Playwright

CDP_URL = os.getenv("CDP_URL", "http://localhost:9222")


def wait_for_cdp(url: str = CDP_URL, timeout: int = 60) -> bool:
    host = url.split("//")[-1].split(":")[0]
    port = int(url.rstrip("/").split(":")[-1])
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection((host, port), timeout=2):
                return True
        except OSError:
            time.sleep(1)
    return False


def find_chrome_binary() -> str:
    for name in ("chrome", "google-chrome", "chromium", "chromium-browser",
                 "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"):
        path = shutil.which(name) or (name if os.path.exists(name) else None)
        if path:
            return path
    if os.name == "nt":
        for p in (
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        ):
            if os.path.exists(p):
                return p
    raise FileNotFoundError("Chrome/Chromium binary not found. Install Chrome or add it to PATH.")


def launch_local_chrome(profile_dir: str = ".chrome-profile", width: int = 1600, height: int = 1000) -> subprocess.Popen:
    """Launch real Chrome headed with a debug port on the local machine."""
    binary = find_chrome_binary()
    args = [
        binary,
        f"--remote-debugging-port={CDP_URL.rsplit(':', 1)[-1]}",
        f"--user-data-dir={os.path.abspath(profile_dir)}",
        f"--window-size={width},{height}",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-blink-features=AutomationControlled",
        "about:blank",
    ]
    proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if not wait_for_cdp():
        raise RuntimeError("Chrome CDP port did not become ready in time.")
    return proc


def apply_fingerprint_fixes(context: BrowserContext, page: Page) -> None:
    """Fallback fix (headless mode only): 'HeadlessChrome' -> 'Chrome' in the UA.
    In headed Xvfb mode the UA is already clean, so this stays a no-op.
    (Screen overrides are not possible here: patchright blocks init-script injection;
    screen size comes naturally from headed Xvfb.)"""
    try:
        ua = page.evaluate("navigator.userAgent")
    except Exception:
        return
    if "Headless" in ua:
        real_ua = ua.replace("HeadlessChrome", "Chrome")
        try:
            cdp = context.new_cdp_session(page)
            cdp.send("Emulation.setUserAgentOverride", {"userAgent": real_ua})
        except Exception:
            pass


@contextmanager
def open_session(headless_machine: bool = False):
    """Yield (playwright, chrome, context, page). Uses the real visible Chrome window."""
    pw = sync_playwright().start()
    try:
        if headless_machine and not wait_for_cdp(timeout=5):
            launch_local_chrome()
        else:
            if not wait_for_cdp():
                raise RuntimeError(
                    f"CDP not reachable ({CDP_URL}). "
                    "In Docker the entrypoint starts Chrome; locally use `python run.py --launch`."
                )
        chrome: Browser = pw.chromium.connect_over_cdp(CDP_URL)
        context: BrowserContext = chrome.contexts[0] if chrome.contexts else chrome.new_context()
        page: Page = context.pages[0] if context.pages else context.new_page()
        apply_fingerprint_fixes(context, page)
        try:
            yield pw, chrome, context, page
        finally:
            chrome.close()
    finally:
        pw.stop()
