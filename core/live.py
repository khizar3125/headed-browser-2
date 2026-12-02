#!/usr/bin/env python3
"""Live shared browser — watch the agent's browser in your own browser and take over when it gets stuck.

Run on the machine where Chrome runs:

    python3 live.py                     # loopback only (safe default)
    python3 live.py --host 0.0.0.0      # reachable from your network / public box (opt-in)
    python3 run.py --task tasks/x.py --live   # same, started together with the task

You get a unique one-time link like http://127.0.0.1:8765/live/kQ3sT9vAbCd

What you can do on that page:
- WATCH the browser live (MJPEG stream — works in every browser, no plugins, no keys).
- TAKE CONTROL — your clicks / typing / scrolling drive the real Chrome, and the
  agent's actions PAUSE (it waits instead of fighting you).
- GIVE CONTROL BACK — the agent resumes exactly where it stopped.
- The agent can also raise a "needs help" flag (bot.ask_human("reason")), which shows
  in your viewer banner.

Why: some challenges (rare image grids, phone/SMS checks, camera gestures) cannot be
solved by an agent. With this, a real human finishes them and the automation continues.

Technical notes:
- Frames come from CDP Page.startScreencast (same pipeline as the recorder).
- Human input is injected as raw CDP input events (mouse, touch on mobile profiles,
  keyboard, wheel) — it works even where Playwright's hit-tested clicks fail.
- Only the Python standard library is used. No API keys, nothing paid.
- Control state is mirrored to data/live_state.json; agent help requests to
  data/live_help.json.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import secrets
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

CDP_URL = os.getenv("CDP_URL", "http://localhost:9222")
DEFAULT_PORT = int(os.getenv("LIVE_PORT", "8765"))
STATE_FILE = Path("data/live_state.json")
HELP_FILE = Path("data/live_help.json")


class LiveState:
    """Shared state between the screencast, input and HTTP threads."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.cond = threading.Condition(self.lock)
        self.frame = b""
        self.controller = "agent"          # "agent" | "human"
        self.help_request = ""
        self.viewport = (1280, 800)
        self.touch = False
        self.token = secrets.token_urlsafe(8)
        self.port = DEFAULT_PORT
        self.host = "127.0.0.1"
        self.links: dict = {}

    # ---- frame store -------------------------------------------------
    def set_frame(self, data: bytes) -> None:
        with self.cond:
            self.frame = data
            self.cond.notify_all()

    def get_frame(self, last: bytes) -> bytes | None:
        with self.cond:
            if self.frame and self.frame is not last:
                return self.frame
            return None

    # ---- control -----------------------------------------------------
    def set_controller(self, who: str) -> None:
        with self.lock:
            self.controller = who
        self.persist()

    def persist(self) -> None:
        with self.lock:
            data = {
                "controller": self.controller,
                "link_path": f"/live/{self.token}",
                "links": self.links,
                "port": self.port,
                "viewport": list(self.viewport),
                "touch": self.touch,
                "updated": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
        try:
            STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
            STATE_FILE.write_text(json.dumps(data, indent=2))
        except Exception:
            pass


STATE = LiveState()


def machine_lan_ip() -> str:
    """This machine's primary LAN IP (no traffic is actually sent).

    This is the address OTHER devices on the same network can reach — a
    localhost link would only open on the machine running the server.
    """
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))          # never sent — just picks a route
        return s.getsockname()[0]
    except OSError:
        try:
            return socket.gethostbyname(socket.gethostname())
        except OSError:
            return "127.0.0.1"
    finally:
        s.close()


def get_public_ip(timeout: float = 3.0) -> str | None:
    """This machine's PUBLIC internet IP (as seen by the outside world).

    On a cloud VPS this is the address a phone on mobile data must use.
    Returns None when there is no internet or the service is unreachable.
    """
    try:
        import requests
        return requests.get("https://api.ipify.org", timeout=timeout).text.strip() or None
    except Exception:
        return None


def viewer_links(host: str, port: int, include_public: bool = True) -> dict:
    """All the ways to open the viewer, for the given bind host."""
    links = {"local": f"http://127.0.0.1:{port}/live/{STATE.token}"}
    if host in ("0.0.0.0", "::"):
        lan = machine_lan_ip()
        links["network"] = f"http://{lan}:{port}/live/{STATE.token}"
        pub = get_public_ip() if include_public else None
        if pub and pub != lan:
            links["public"] = f"http://{pub}:{port}/live/{STATE.token}"
            links["note"] = ("public link needs the port reachable: open it in the "
                             "firewall / security group (e.g. cloud console -> TCP 8765)")
        if Path("/.dockerenv").exists():
            links["note"] = ("Docker: publish the port (-p 8765:8765) and use the "
                             "HOST machine's IP, not this container IP.")
    elif host not in ("127.0.0.1", "localhost"):
        links["network"] = f"http://{host}:{port}/live/{STATE.token}"
    return links


# ============================================================ screencast thread
def target_page(browser):
    """The page human actions apply to: the newest tab that is NOT the viewer
    itself (the live link tab) — same rule the screencast follows."""
    pages = browser.contexts[0].pages if browser.contexts else []
    return next((p for p in reversed(pages)
                 if f":{STATE.port}/live/" not in (p.url or "")),
                pages[-1] if pages else None)


def _attach_screencast(page) -> None:
    cdp = page.context.new_cdp_session(page)

    def on_frame(params: dict) -> None:
        data = params.get("data", "")
        if data:
            STATE.set_frame(base64.b64decode(data))
        try:
            cdp.send("Page.screencastFrameAck", {"sessionId": params["sessionId"]})
        except Exception:
            pass

    cdp.on("Page.screencastFrame", on_frame)
    cdp.send("Page.startScreencast", {"format": "jpeg", "everyNthFrame": 1})
    STATE._cdp = cdp


def screencast_worker() -> None:
    """Own CDP connection; follows the newest tab; pushes frames into STATE.

    IMPORTANT: sync-Playwright dispatches event callbacks only while the owning
    thread is inside a Playwright call — so the wait here MUST be
    `page.wait_for_timeout`, not `time.sleep` (screencast frames would stall).
    """
    from patchright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.connect_over_cdp(CDP_URL, timeout=15000)
        current = None
        while True:
            try:
                # Skip the viewer's own tab (the live link) — otherwise the
                # stream shows the viewer showing the stream (hall of mirrors).
                target = target_page(browser)
                if target is not None and target is not current:
                    try:
                        STATE._cdp.send("Page.stopScreencast")
                    except Exception:
                        pass
                    current = target
                    _attach_screencast(current)
                    try:
                        w, h = current.evaluate("() => [innerWidth, innerHeight]")
                        with STATE.lock:
                            STATE.viewport = (int(w), int(h))
                            STATE.touch = current.evaluate("navigator.maxTouchPoints") > 0
                        STATE.persist()
                    except Exception:
                        pass
                    try:
                        shot = current.screenshot(timeout=10000)
                        STATE.set_frame(shot)
                    except Exception:
                        pass
                    print(f"[live] streaming page: {(current.url or '')[:80]}")
                if current is not None:
                    current.wait_for_timeout(1000)
                else:
                    time.sleep(1)
            except Exception:
                current = None
                time.sleep(1)


# ============================================================ input worker
class InputWorker(threading.Thread):
    """Single CDP connection that executes queued human input actions."""

    def __init__(self) -> None:
        super().__init__(daemon=True)
        self.q: list = []          # [(action, event)]
        self.qlock = threading.Lock()

    def submit(self, action: dict) -> dict:
        done = threading.Event()
        with self.qlock:
            self.q.append((action, done))
        done.wait(timeout=20)
        return getattr(done, "result", {"ok": False, "error": "timeout"})

    def run(self) -> None:
        from patchright.sync_api import sync_playwright

        with sync_playwright() as pw:
            browser = pw.chromium.connect_over_cdp(CDP_URL, timeout=15000)
            cdp = None
            page = None
            while True:
                with self.qlock:
                    item = self.q.pop(0) if self.q else None
                if item is None:
                    time.sleep(0.03)
                    continue
                action, done = item
                try:
                    page = target_page(browser)
                    if page is not getattr(self, "_page", None) or cdp is None:
                        cdp = page.context.new_cdp_session(page)
                        self._page = page
                    result = self._exec(cdp, page, action)
                except Exception as exc:
                    result = {"ok": False, "error": str(exc)[:120]}
                done.result = result
                done.set()

    def _exec(self, cdp, page, action: dict) -> dict:
        kind = action.get("action", "")
        if kind == "click":
            x, y = float(action["x"]), float(action["y"])
            if STATE.touch:
                cdp.send("Input.dispatchTouchEvent", {"type": "touchStart",
                        "touchPoints": [{"x": x, "y": y, "id": 1}]})
                time.sleep(0.08)
                cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
            else:
                cdp.send("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x, "y": y})
                time.sleep(0.06)
                cdp.send("Input.dispatchMouseEvent", {"type": "mousePressed", "x": x, "y": y,
                                                      "button": "left", "clickCount": 1})
                time.sleep(0.06)
                cdp.send("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": x, "y": y,
                                                      "button": "left", "clickCount": 1})
        elif kind == "drag":
            x1, y1 = float(action["x"]), float(action["y"])
            x2, y2 = float(action["x2"]), float(action["y2"])
            steps = 24
            if STATE.touch:
                cdp.send("Input.dispatchTouchEvent", {"type": "touchStart",
                        "touchPoints": [{"x": x1, "y": y1, "id": 1}]})
                time.sleep(0.12)
                for i in range(1, steps + 1):
                    t = i / steps
                    e = t * t * (3 - 2 * t)
                    cdp.send("Input.dispatchTouchEvent", {"type": "touchMove",
                            "touchPoints": [{"x": x1 + (x2 - x1) * e,
                                             "y": y1 + (y2 - y1) * e, "id": 1}]})
                    time.sleep(0.03)
                time.sleep(0.15)
                cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
            else:
                cdp.send("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x1, "y": y1})
                time.sleep(0.08)
                cdp.send("Input.dispatchMouseEvent", {"type": "mousePressed", "x": x1, "y": y1,
                                                      "button": "left", "clickCount": 1})
                time.sleep(0.16)
                for i in range(1, steps + 1):
                    t = i / steps
                    e = t * t * (3 - 2 * t)
                    cdp.send("Input.dispatchMouseEvent", {"type": "mouseMoved",
                            "x": x1 + (x2 - x1) * e, "y": y1 + (y2 - y1) * e})
                    time.sleep(0.03)
                time.sleep(0.2)
                cdp.send("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": x2, "y": y2,
                                                      "button": "left", "clickCount": 1})
        elif kind == "type":
            page.keyboard.insert_text(str(action.get("text", "")))
        elif kind == "key":
            page.keyboard.press(str(action.get("key", "Enter")))
        elif kind == "scroll":
            cdp.send("Input.dispatchMouseEvent", {
                "type": "mouseWheel", "x": float(action.get("x", 400)),
                "y": float(action.get("y", 400)),
                "deltaX": float(action.get("dx", 0)), "deltaY": float(action.get("dy", 0)),
            })
        else:
            return {"ok": False, "error": f"unknown action {kind}"}
        try:
            w, h = page.evaluate("() => [innerWidth, innerHeight]")
            with STATE.lock:
                STATE.viewport = (int(w), int(h))
        except Exception:
            pass
        return {"ok": True}


# ============================================================ HTTP server
VIEWER_HTML = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Live shared browser</title>
<style>
 body{margin:0;background:#0b1020;color:#e5e7eb;font-family:system-ui,Segoe UI,sans-serif}
 header{display:flex;align-items:center;gap:14px;padding:10px 16px;background:#111a33;flex-wrap:wrap}
 .pill{padding:6px 14px;border-radius:999px;font-weight:700;font-size:14px}
 .agent{background:#064e3b;color:#34d399}
 .human{background:#3b2f06;color:#fbbf24}
 .help{background:#450a0a;color:#f87171;display:none}
 button{background:#2563eb;color:#fff;border:none;padding:9px 18px;border-radius:9px;
        font-weight:600;cursor:pointer;font-size:14px}
 button:disabled{opacity:.4;cursor:not-allowed}
 button.warn{background:#b45309}
 .tools{display:flex;gap:8px;align-items:center;flex-wrap:wrap}
 input[type=text]{padding:8px 12px;border-radius:8px;border:1px solid #334155;
                  background:#0f172a;color:#e5e7eb;min-width:200px}
 #wrap{padding:10px 16px;text-align:center}
 img{max-width:100%;border-radius:10px;box-shadow:0 12px 50px #000;cursor:crosshair}
 .hint{font-size:13px;color:#94a3b8;margin-top:8px}
</style></head><body>
<header>
 <b>Live shared browser</b>
 <span id="banner" class="pill agent">AGENT controlling</span>
 <span id="helpbanner" class="pill help"></span>
 <button id="take">🙋 Take control</button>
 <button id="release" class="warn" disabled>🤖 Give control back</button>
 <div class="tools">
  <input type="text" id="txt" placeholder="Type for the page (after clicking a field)">
  <button id="send">Send</button>
  <button id="enter">⏎ Enter</button>
  <button id="down">Scroll ↓</button>
  <button id="up">Scroll ↑</button>
 </div>
</header>
<div id="wrap">
 <img id="screen" alt="live stream" style="min-height:60vh;background:#050810">
 <div class="hint" id="hint">You are watching. Press “Take control” to click/type yourself — the agent pauses while you are in control.</div>
</div>
<script>
const base = location.pathname.replace(/\\/$/, "");
const $ = id => document.getElementById(id);
let human = false, vw = 1280, vh = 800;
function post(path, body){
  return fetch(base + path, {method:"POST", headers:{"Content-Type":"application/json"},
                             body: JSON.stringify(body||{})}).then(r => r.json());
}
let lastLen = -1, lastURL = null;
async function pull(){
  try{
    const r = await fetch(base + "/frame.jpg", {cache: "no-store"});
    if(r.ok){
      const buf = await r.arrayBuffer();
      if(buf.byteLength !== lastLen){
        lastLen = buf.byteLength;
        if(lastURL) URL.revokeObjectURL(lastURL);
        lastURL = URL.createObjectURL(new Blob([buf], {type: "image/jpeg"}));
        $("screen").src = lastURL;
      }
    }
  }catch(e){}
}
setInterval(pull, 130); pull();
async function refresh(){
  try{
    const info = await (await fetch(base + "/info")).json();
    human = info.controller === "human";
    vw = info.vw; vh = info.vh;
    $("banner").textContent = human ? "YOU are controlling" : "AGENT controlling";
    $("banner").className = "pill " + (human ? "human" : "agent");
    $("take").disabled = human; $("release").disabled = !human;
    const hb = $("helpbanner");
    if(info.help){ hb.style.display="inline"; hb.textContent = "🆘 Agent asks: " + info.help; }
    else hb.style.display = "none";
    $("hint").textContent = human
      ? "Control is yours — click on the screen, use the tools above. Agent is paused."
      : "You are watching. Press “Take control” to click/type yourself — the agent pauses while you are in control.";
  }catch(e){}
}
$("take").onclick  = () => post("/control", {action:"take"}).then(refresh);
$("release").onclick = () => post("/control", {action:"release"}).then(refresh);
function pt(e){ const r = $("screen").getBoundingClientRect();
  return {x: (e.clientX - r.left) * vw / r.width, y: (e.clientY - r.top) * vh / r.height}; }
let drag=null;
$("screen").addEventListener("pointerdown", e => {
  if(!human){ refresh(); return; }
  const p = pt(e); drag = {x1:p.x, y1:p.y, moved:false};
});
$("screen").addEventListener("pointermove", e => {
  if(!drag) return;
  const p = pt(e);
  if(Math.hypot(p.x-drag.x1, p.y-drag.y1) > vw*0.02) drag.moved = true;
});
$("screen").addEventListener("pointerup", e => {
  if(!drag) return;
  const p = pt(e);
  if(drag.moved) post("/input", {action:"drag", x:Math.round(drag.x1), y:Math.round(drag.y1),
                                 x2:Math.round(p.x), y2:Math.round(p.y)});
  else post("/input", {action:"click", x:Math.round(p.x), y:Math.round(p.y)});
  drag = null;
});
$("send").onclick = () => { if(human && $("txt").value){ post("/input", {action:"type", text:$("txt").value}); $("txt").value=""; } };
$("txt").addEventListener("keydown", e => { if(e.key === "Enter") $("send").click(); });
$("enter").onclick = () => { if(human) post("/input", {action:"key", key:"Enter"}); };
$("down").onclick = () => { if(human) post("/input", {action:"scroll", dy:600}); };
$("up").onclick   = () => { if(human) post("/input", {action:"scroll", dy:-600}); };
refresh(); setInterval(refresh, 1500);
</script></body></html>
"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):  # quiet
        pass

    # ---- helpers -----------------------------------------------------
    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj: dict, code: int = 200) -> None:
        self._send(code, json.dumps(obj).encode(), "application/json")

    def _token_ok(self) -> bool:
        return self.path.startswith(f"/live/{STATE.token}")

    def _sub(self) -> str:
        return self.path.rstrip("/").split("/")[-1]

    # ---- GET ---------------------------------------------------------
    def do_GET(self):
        if not self._token_ok():
            self._send(404, b"not found", "text/plain")
            return
        sub = self._sub()
        if sub == STATE.token:
            self._send(200, VIEWER_HTML.encode(), "text/html; charset=utf-8")
        elif sub == "info":
            help_req = ""
            try:
                help_req = json.loads(HELP_FILE.read_text()).get("message", "")
            except Exception:
                pass
            self._json({"controller": STATE.controller, "help": help_req,
                        "vw": STATE.viewport[0], "vh": STATE.viewport[1],
                        "touch": STATE.touch})
        elif sub == "frame.jpg":
            if STATE.frame:
                self._send(200, STATE.frame, "image/jpeg")
            else:
                self._send(503, b"no frame yet", "text/plain")
        elif sub == "stream.mjpg":
            self.stream()
        else:
            self._send(404, b"not found", "text/plain")

    def stream(self):
        self.send_response(200)
        self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        last = b""
        try:
            while True:
                frame = STATE.get_frame(last)
                if frame is None:
                    time.sleep(0.05)
                    continue
                last = frame
                header = (b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                          + str(len(frame)).encode() + b"\r\n\r\n")
                self.wfile.write(header + frame + b"\r\n")
        except Exception:
            pass

    # ---- POST --------------------------------------------------------
    def do_POST(self):
        if not self._token_ok():
            self._json({"ok": False, "error": "not found"}, 404)
            return
        sub = self._sub()
        length = int(self.headers.get("Content-Length", "0") or 0)
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
        except Exception:
            body = {}
        if sub == "control":
            if body.get("action") == "take":
                STATE.set_controller("human")
                print("[live] CONTROL -> human (agent actions paused)")
            elif body.get("action") == "release":
                STATE.set_controller("agent")
                print("[live] CONTROL -> agent (resumed)")
            self._json({"ok": True, "controller": STATE.controller})
        elif sub == "input":
            if STATE.controller != "human":
                self._json({"ok": False, "error": "agent has control"}, 409)
                return
            self._json(INPUT_WORKER.submit(body))
        else:
            self._json({"ok": False, "error": "not found"}, 404)


INPUT_WORKER = InputWorker()
SERVER: ThreadingHTTPServer | None = None


def start_live_server(host: str = "127.0.0.1", port: int = DEFAULT_PORT) -> str:
    """Start screencast + input + HTTP threads. Returns the main viewer link.

    The link is host-aware: on the same machine use the loopback link; other
    devices (the human's phone/PC, or another agent's operator) use the network
    link — which requires binding 0.0.0.0 and the port to be reachable
    (LAN, or a published Docker port, or a public box).
    """
    STATE.host, STATE.port = host, port
    STATE.links = viewer_links(host, port)
    INPUT_WORKER.start()
    threading.Thread(target=screencast_worker, daemon=True).start()
    global SERVER
    SERVER = ThreadingHTTPServer((host, port), Handler)
    threading.Thread(target=SERVER.serve_forever, daemon=True).start()
    STATE.persist()
    if "public" in STATE.links:
        print(f"[live] PUBLIC LINK (any internet): {STATE.links['public']}")
    if "network" in STATE.links:
        print(f"[live] NETWORK LINK (same LAN):    {STATE.links['network']}")
    if "note" in STATE.links:
        print(f"[live] {STATE.links['note']}")
    print(f"[live] LOCAL LINK (this machine):   {STATE.links['local']}")
    print("[live] open a link to watch + control")
    return STATE.links.get("public") or STATE.links.get("network") or STATE.links["local"]


def wait_for_agent_control(poll: float = 1.0, timeout: float | None = None) -> bool:
    """Block while a human has control. Returns True once the agent is back in charge.

    Used by tasks (via bot.control_gate) so the agent pauses instead of
    fighting the human for the mouse.
    """
    deadline = None if timeout is None else time.time() + timeout
    while True:
        try:
            if json.loads(STATE_FILE.read_text()).get("controller") != "human":
                return True
        except Exception:
            return True
        if deadline is not None and time.time() > deadline:
            return False
        time.sleep(poll)


def main() -> int:
    ap = argparse.ArgumentParser(description="Live shared browser: watch + take control")
    ap.add_argument("--host", default=os.getenv("LIVE_HOST", "127.0.0.1"),
                    help="bind host (default 127.0.0.1; use 0.0.0.0 on your own box to share)")
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    args = ap.parse_args()
    s = socket.socket()
    try:
        s.settimeout(2)
        s.connect(("127.0.0.1", 9222))
    except OSError:
        print("[live] ERROR: Chrome CDP not reachable on :9222 — start the browser first.")
        return 1
    finally:
        s.close()
    start_live_server(args.host, args.port)
    print("[live] Ctrl+C to stop.")
    while True:
        time.sleep(3600)


if __name__ == "__main__":
    raise SystemExit(main())
