"""Free VPN extension automation (Browsec) — real-VPN exits inside headed Chrome.

Why: free proxies and Tor exit nodes are heavily flagged by anti-bot systems.
A reputable free VPN extension gives cleaner datacenter IPs without any keys,
accounts or payments. This module downloads the extension's CRX directly from
the Chrome Web Store, loads it unpacked into headed Chrome, then drives its
popup UI over CDP (accept ToS -> Start VPN -> pick country) and verifies the
exit IP from inside the browser.

CLI (no keys, no login):
    python -m core.vpn_ext --country "United States"      # connect + verify IP
    python -m core.vpn_ext --status                       # current exit IP
"""
from __future__ import annotations

import argparse
import io
import json
import shutil
import struct
import subprocess
import time
import urllib.request
import zipfile
from pathlib import Path

from patchright.sync_api import sync_playwright

from .stealth_chrome import CDP_URL, wait_for_cdp, find_chrome_binary

BROWSEC_ID = "omghfjlpggmjjaagoclmmobgdodcjboh"
CRX_URL = (
    "https://clients2.google.com/service/update2/crx?response=redirect"
    "&prodversion=131.0.6778.108&acceptformat=crx2,crx3"
    "&x=id%3D" + BROWSEC_ID + "%26uc"
)
UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")

DEFAULT_DIR = Path.home() / ".cache" / "hc-vpn-ext"


def download_browsec(out_dir: str | Path = DEFAULT_DIR) -> str:
    """Download the Browsec CRX from the Chrome Web Store and extract it
    (strips the CRX3 header). Returns the unpacked extension directory."""
    out = Path(out_dir)
    if (out / "manifest.json").exists():
        return str(out)
    out.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(CRX_URL, headers={"User-Agent": UA})
    data = urllib.request.urlopen(req, timeout=60).read()
    if data[:4] != b"Cr24":
        raise RuntimeError("Downloaded file is not a CRX (bad magic).")
    version = struct.unpack("<I", data[4:8])[0]
    header_len = struct.unpack("<I", data[8:12])[0]
    offset = 12 + header_len if version >= 3 else 16
    zipfile.ZipFile(io.BytesIO(data[offset:])).extractall(out)
    if not (out / "manifest.json").exists():
        raise RuntimeError("CRX extracted but manifest.json is missing.")
    return str(out)


def launch_with_extension(ext_dir: str, profile_dir: str, width: int = 1920,
                          height: int = 1080, display: str | None = None) -> subprocess.Popen:
    """Relaunch headed Chrome with the VPN extension loaded and NO command-line
    proxy (so the extension controls routing). Existing profile data is kept."""
    binary = find_chrome_binary()
    args = [
        binary,
        f"--remote-debugging-port={CDP_URL.rsplit(':', 1)[-1]}",
        f"--user-data-dir={profile_dir}",
        f"--window-size={width},{height}",
        f"--load-extension={ext_dir}",
        "--no-first-run", "--no-default-browser-check",
        "--disable-blink-features=AutomationControlled",
        "--disable-session-crashed-bubble", "--hide-crash-restore-bubble",
        "--no-sandbox", "--disable-dev-shm-usage",
        "about:blank",
    ]
    env = dict(**__import__("os").environ)
    if display:
        env["DISPLAY"] = display
    proc = subprocess.Popen(args, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if not wait_for_cdp():
        raise RuntimeError("Chrome CDP port did not become ready in time.")
    return proc


def _extension_id(cdp_url: str = CDP_URL) -> str | None:
    """Discover the VPN extension's runtime id from its service worker target
    (unpacked extensions get a different id than the Web Store id)."""
    import json as _json
    import urllib.request as _u
    try:
        targets = _json.load(_u.urlopen(cdp_url.rstrip("/") + "/json/list", timeout=5))
    except Exception:
        return None
    for t in targets:
        url = t.get("url", "")
        if url.startswith("chrome-extension://") and t.get("type") == "service_worker":
            return url.split("/")[2]
    for t in targets:
        url = t.get("url", "")
        if url.startswith("chrome-extension://"):
            return url.split("/")[2]
    return None


def _deep_find_country(page, country: str) -> str | None:
    """Click a country row anywhere in the popup's nested shadow roots."""
    return page.evaluate("""(country) => {
      function deep(root) {
        for (const el of root.querySelectorAll('*')) {
          if (el.shadowRoot) { const r = deep(el.shadowRoot); if (r) return r; }
        }
        for (const c of root.querySelectorAll('div.Country, [class*=Country], [class*=location]')) {
          if ((c.textContent || '').trim().toLowerCase().startsWith(country.toLowerCase())) {
            const t = c.closest('button, [class*=Item], [class*=item]') || c;
            t.click();
            return (c.textContent || '').trim();
          }
        }
        return null;
      }
      return deep(document);
    }""", country)


def connect(country: str = "United States", cdp_url: str = CDP_URL,
            verify: bool = True, timeout: int = 30) -> dict:
    """Drive the Browsec popup over CDP: accept ToS, Start VPN, pick country.
    Returns {'clicked': ..., 'ip': {...}} — ip is the verified exit-IP info."""
    result: dict = {"clicked": None, "ip": None}
    with sync_playwright() as p:
        browser = p.chromium.connect_over_cdp(cdp_url)
        ctx = browser.contexts[0]
        ext_id = _extension_id(cdp_url)
        if not ext_id:
            raise RuntimeError(
                "VPN extension not loaded. Launch Chrome with "
                "--load-extension=<dir from download_browsec()>.")
        pg = None
        for t in ctx.pages:
            if t.url.startswith(f"chrome-extension://{ext_id}"):
                pg = t
                break
        pg = pg or ctx.new_page()
        pg.bring_to_front()
        pg.goto(f"chrome-extension://{ext_id}/popup/popup.html", timeout=30000)
        time.sleep(4)

        # First-run ToS overlay (shadow DOM input[type=button] value='Accept')
        pg.evaluate("""() => {
          for (const tag of ['first-start-agree-terms-conditions']) {
            const el = document.querySelector(tag);
            if (el && el.shadowRoot) {
              const i = el.shadowRoot.querySelector('input[type=button], button');
              if (i) i.click();
            }
          }
        }""")
        time.sleep(2)

        # Landing ToS 'Accept' (light DOM)
        try:
            pg.locator("text=Accept").first.click(timeout=4000)
            time.sleep(3)
        except Exception:
            pass

        # Start VPN
        try:
            pg.locator("text=Start VPN").first.click(timeout=10000)
            time.sleep(12)
        except Exception:
            pass  # already on

        # Open location list and pick the country
        try:
            pg.locator("text=Change").first.click(timeout=8000)
            time.sleep(3)
        except Exception:
            pass
        clicked = _deep_find_country(pg, country)
        result["clicked"] = clicked
        time.sleep(15)  # handshake

        if verify:
            result["ip"] = _check_ip_in_context(ctx)
    return result


def _check_ip_in_context(ctx) -> dict:
    """Exit-IP check reusing the already-connected browser context."""
    pg = None
    for t in ctx.pages:
        if t.url.startswith("http") and "browsec" not in t.url and "ipwho" not in t.url:
            pg = t
            break
    pg = pg or ctx.new_page()
    pg.goto("https://ipwho.is/", timeout=45000)
    time.sleep(3)
    try:
        return json.loads(pg.evaluate("() => document.body.innerText"))
    except Exception:
        return {"raw": pg.evaluate("() => document.body.innerText")[:200]}


def check_ip(cdp_url: str = CDP_URL) -> dict:
    """Return the browser's current public-IP geo info (via ipwho.is)."""
    with sync_playwright() as p:
        browser = p.chromium.connect_over_cdp(cdp_url)
        ctx = browser.contexts[0]
        pg = None
        for t in ctx.pages:
            if t.url.startswith("http") and "browsec" not in t.url and "ipwho" not in t.url:
                pg = t
                break
        pg = pg or ctx.new_page()
        pg.goto("https://ipwho.is/", timeout=45000)
        time.sleep(3)
        try:
            return json.loads(pg.evaluate("() => document.body.innerText"))
        except Exception:
            return {"raw": pg.evaluate("() => document.body.innerText")[:200]}


def main() -> None:
    ap = argparse.ArgumentParser(description="Free VPN extension (Browsec) for headed Chrome")
    ap.add_argument("--country", default="United States", help="Exit country, e.g. 'United States', 'Singapore'")
    ap.add_argument("--cdp", default=CDP_URL, help="CDP url (default http://localhost:9222)")
    ap.add_argument("--status", action="store_true", help="Just print the current exit IP")
    ap.add_argument("--no-verify", action="store_true", help="Skip exit-IP verification")
    args = ap.parse_args()

    if not wait_for_cdp(args.cdp, timeout=5):
        ext = download_browsec()
        print(f"Chrome not running — launch it with the extension, e.g.:\n"
              f"  python -m core.vpn_ext ... or add --load-extension={ext}")
        raise SystemExit(1)

    if args.status:
        print(json.dumps(check_ip(args.cdp), indent=2)[:500])
        return

    ext = download_browsec()
    print("VPN extension dir:", ext)
    res = connect(args.country, cdp_url=args.cdp, verify=not args.no_verify)
    print("Selected:", res["clicked"])
    ip = res["ip"] or {}
    print("Exit IP:", ip.get("ip"), ip.get("country"), ip.get("city", ""))


if __name__ == "__main__":
    main()
