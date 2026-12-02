"""Tab prewarm — open slow pages in background tabs BEFORE you need them.

Endpoints with server-side processing (Yandex reverse image search, Google
Lens uploads, heavy dashboards) take 8-15s per navigation. Opening every tab
up front overlaps those waits, so switching to a tab later shows finished
results instantly — ideal for demos and screen recordings.
"""
from __future__ import annotations

from patchright.sync_api import BrowserContext, Page


def prewarm(context: BrowserContext, urls: list[str],
            load_timeout: int = 15000) -> list[Page]:
    """Open each URL in its own tab and wait for load. Returns tab pages."""
    pages: list[Page] = []
    for url in urls:
        page = context.new_page()
        try:
            page.goto(url, timeout=30000)
            page.wait_for_load_state("load", timeout=load_timeout)
        except Exception:
            pass
        pages.append(page)
    if pages:
        pages[0].bring_to_front()
    return pages


def show(page: Page) -> None:
    """Bring a prewarmed tab to the front (instant, no reload)."""
    page.bring_to_front()


def refresh(pages: list[Page], load_timeout: int = 15000) -> None:
    """Reload prewarmed tabs after a consent cookie was set, so stale
    banners disappear and pages re-render with the clean state."""
    for page in pages:
        try:
            page.reload()
            page.wait_for_load_state("load", timeout=load_timeout)
        except Exception:
            pass
