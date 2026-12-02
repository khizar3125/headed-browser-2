"""Probe 5: what does the page actually see from a HumanTouch tap? (LOCAL ONLY)

Loads a local data: page that logs every pointer event with coordinates,
then taps its button once via bot.tap. The log tells us exactly how the
tap is perceived (coordinates scaled? click fired?)."""
from __future__ import annotations

import time

PAGE = (
    "data:text/html,<html><body>"
    "<button id=b style='width:200px;height:100px;font-size:30px'>TAP</button>"
    "<div id=log style='font-size:20px'></div>"
    "<script>"
    "const log=[];"
    "['touchstart','touchend','click','mousedown','mouseup','pointerdown','pointerup']"
    ".forEach(t=>document.addEventListener(t,e=>{"
    "log.push(t+':'+Math.round(e.clientX)+','+Math.round(e.clientY));"
    "document.getElementById('log').textContent=log.join(' | ');},{passive:true}));"
    "document.getElementById('b').addEventListener('click',()=>{document.title='CLICKED';});"
    "</script></body></html>"
)


def run(bot) -> None:
    page = bot.page
    page.goto(PAGE)
    page.wait_for_timeout(1000)
    box = page.locator("#b").bounding_box()
    print("[probe5] button box:", box)
    cx = box["x"] + box["width"] / 2
    cy = box["y"] + box["height"] / 2
    print(f"[probe5] tapping at CSS ({cx:.1f}, {cy:.1f})")
    bot.tap("#b")
    time.sleep(1.0)
    print("[probe5] title:", page.title())
    print("[probe5] event log:", page.locator("#log").text_content())
    print("[probe5] done")
