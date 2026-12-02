"""Probe: what do article links look like in the live DOM? (LOCAL ONLY)"""
from __future__ import annotations

import time


def run(bot) -> None:
    page = bot.page
    bot.goto("https://en.m.wikipedia.org/wiki/Cat", read_seconds=2.0)
    print("[probe] landed:", page.url)
    info = page.evaluate("""() => {
      const out = {};
      out.url = location.href;
      out.has_mw_content = !!document.querySelector('#mw-content-text');
      out.all_links = document.querySelectorAll('#mw-content-text a[href]').length;
      out.sample = [...document.querySelectorAll('#mw-content-text a[href]')]
        .slice(0, 8).map(a => a.getAttribute('href'));
      out.wiki_links = [...document.querySelectorAll('#mw-content-text a[href*="/wiki/"]')]
        .slice(0, 5).map(a => a.getAttribute('href'));
      out.para_links = [...document.querySelectorAll('#mw-content-text p a[href]')]
        .slice(0, 5).map(a => a.getAttribute('href'));
      out.body_class = document.body.className.slice(0, 200);
      return out;
    }""")
    print("[probe]", info)
    time.sleep(0.5)
    print("[probe] done")
