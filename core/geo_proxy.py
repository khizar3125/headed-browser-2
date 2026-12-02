"""Proxy + IP-geo matching: route Chrome through any HTTP/SOCKS5 proxy and make
the browser's timezone, language and geolocation match the proxy's country.

Why: anti-bot systems compare your IP country with your browser timezone/locale.
A datacenter IP with a mismatched timezone is a strong bot signal. This module
keeps them consistent automatically.

Free-proxy testing is built in: `find_working_proxy(country="JP")` pulls fresh
lists from public endpoints and probes them.
"""
from __future__ import annotations

import json
import os
import tempfile
import time
import urllib.request
from pathlib import Path

FREE_LISTS = [
    "https://api.proxyscrape.com/v2/?request=displayproxies&protocol=http&timeout=6000&country=all",
    "https://raw.githubusercontent.com/TheSpeedX/PROXY-List/master/http.txt",
    "https://www.proxy-list.download/api/v1/get?type=http",
]

GEO_APIS = ["https://ipwho.is/{ip}", "https://ipapi.co/{ip}/json/"]


def parse_proxy(url: str) -> dict:
    """Accepts http://user:pass@host:port, socks5://host:port, host:port."""
    url = url.strip()
    if "://" not in url:
        url = "http://" + url
    scheme, rest = url.split("://", 1)
    auth = ""
    if "@" in rest:
        auth, rest = rest.rsplit("@", 1)
    host, _, port = rest.partition(":")
    return {"scheme": scheme.lower(), "host": host, "port": int(port or 80),
            "user": auth.split(":")[0] if auth else "",
            "password": auth.split(":", 1)[1] if ":" in auth else ""}


def proxy_server_flag(url: str) -> str:
    """Value for Chrome's --proxy-server flag (auth is handled by the auth extension)."""
    p = parse_proxy(url)
    return f"{p['scheme']}://{p['host']}:{p['port']}"


def proxy_auth_extension(url: str, out_dir: str | Path | None = None) -> str:
    """Tiny MV3 extension that supplies proxy authentication (Chrome ignores
    user:pass in --proxy-server). Returns the extension directory."""
    p = parse_proxy(url)
    ext = Path(out_dir) if out_dir else Path(tempfile.mkdtemp(prefix="hc_proxy_ext_"))
    ext.mkdir(parents=True, exist_ok=True)
    (ext / "manifest.json").write_text(json.dumps({
        "name": "hc-proxy-auth", "version": "1.0", "manifest_version": 3,
        "permissions": ["webRequest", "webRequestAuthProvider", "proxy"],
        "host_permissions": ["<all_urls>"],
        "background": {"service_worker": "bg.js"},
    }))
    (ext / "bg.js").write_text(f"""
chrome.proxy.settings.set({{value: {{
  mode: "fixed_servers",
  rules: {{singleProxy: {{scheme: "{p['scheme']}", host: "{p['host']}", port: {p['port']}}},
          bypassList: ["localhost"]}}}}, scope: "regular"}}, () => {{}});
chrome.webRequest.onAuthRequired.addListener(
  (details, cb) => {{ cb({{authCredentials: {{username: "{p['user']}", password: "{p['password']}"}}}}); }},
  {{urls: ["<all_urls>"]}}, ["async"]);
""")
    return str(ext)


def fetch(url: str, timeout: int = 8, proxy_url: str = "", opener: dict | None = None) -> str:
    if proxy_url and parse_proxy(proxy_url)["scheme"].startswith("socks"):
        import requests
        p = parse_proxy(proxy_url)
        prox = {"http": f"socks5h://{p['host']}:{p['port']}",
                "https": f"socks5h://{p['host']}:{p['port']}"}
        try:
            r = requests.get(url, proxies=prox, timeout=timeout,
                             headers={"User-Agent": "Mozilla/5.0"})
            return r.text
        except Exception:
            return ""
    handlers = []
    if proxy_url:
        p = parse_proxy(proxy_url)
        proxy_handler = urllib.request.ProxyHandler({
            "http": f"{p['scheme']}://{p['host']}:{p['port']}",
            "https": f"{p['scheme']}://{p['host']}:{p['port']}",
        })
        handlers.append(proxy_handler)
    if handlers:
        op = urllib.request.build_opener(*handlers)
    else:
        op = urllib.request.build_opener()
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        return op.open(req, timeout=timeout).read().decode(errors="replace")
    except Exception:
        return ""


def probe_proxy(proxy_url: str, timeout: int = 8) -> dict | None:
    """Returns {'ip','country','city','timezone','lat','lon'} if the proxy works, else None."""
    raw = fetch("https://ipwho.is/", timeout=timeout, proxy_url=proxy_url)
    if not raw:
        return None
    try:
        d = json.loads(raw)
    except Exception:
        return None
    if not d.get("ip"):
        return None
    return {"ip": d.get("ip"), "country": d.get("country"), "country_code": d.get("country_code"),
            "city": d.get("city"), "timezone": (d.get("timezone") or {}).get("id", "")
            if isinstance(d.get("timezone"), dict) else d.get("timezone", ""),
            "lat": d.get("latitude"), "lon": d.get("longitude")}


def geo_of_ip(ip: str, timeout: int = 8) -> dict | None:
    for tpl in GEO_APIS:
        raw = fetch(tpl.format(ip=ip), timeout=timeout)
        if not raw:
            continue
        try:
            d = json.loads(raw)
        except Exception:
            continue
        if d.get("ip") or d.get("success") is False:
            if "latitude" in d:
                return {"ip": d.get("ip"), "country": d.get("country"),
                        "country_code": d.get("country_code"), "city": d.get("city"),
                        "timezone": (d.get("timezone") or {}).get("id", "")
                        if isinstance(d.get("timezone"), dict) else d.get("timezone", ""),
                        "lat": d.get("latitude"), "lon": d.get("longitude")}
    return None


def find_working_proxy(country: str = "", timeout: int = 8, max_tries: int = 25) -> tuple[str, dict] | tuple[None, None]:
    """Probe fresh free proxies (optionally filtered by ISO country, e.g. 'JP')
    until one works. The proxy's real exit country is verified via a geo API —
    free lists often mislabel countries. Returns (proxy_url, geo_info)."""
    candidates: list[str] = []
    sources = list(FREE_LISTS)
    if country:
        # country-filtered endpoints first (faster path)
        sources.insert(0, "https://api.proxyscrape.com/v2/?request=displayproxies"
                          f"&protocol=http&timeout=6000&country={country.upper()}")
    for src in sources:
        raw = fetch(src, timeout=10)
        for line in (raw or "").splitlines():
            line = line.strip()
            if line and line.count(".") >= 3 and line.split(":")[-1].isdigit():
                candidates.append("http://" + line)
        if len(candidates) > 400:
            break
    print(f"[proxy] {len(candidates)} candidates fetched, probing (country={country or 'any'})...")
    tries = 0
    for url in candidates:
        if tries >= max_tries:
            break
        tries += 1
        info = probe_proxy(url, timeout=timeout)
        if info and (not country or info.get("country_code", "").upper() == country.upper()):
            print(f"[proxy] working: {url.rsplit('@', 1)[-1]} -> {info.get('country_code')} {info.get('city')}")
            return url, info
        time.sleep(0.2)
    return None, None


def apply_geo(page, geo: dict) -> dict:
    """Make the page's timezone / locale / geolocation match the proxy exit.

    The CDP session is kept alive on the page (detaching clears the overrides).
    Re-run after switching pages/tabs.
    """
    applied = {}
    cdp = getattr(page, "_hc_geo_cdp", None)
    if cdp is None:
        cdp = page.context.new_cdp_session(page)
        page._hc_geo_cdp = cdp
    try:
        cdp.send("Browser.grantPermissions", {"permissions": ["geolocation"]})
        applied["permissions"] = "geolocation"
    except Exception:
        try:
            page.context.grant_permissions(["geolocation"])
            applied["permissions"] = "geolocation"
        except Exception:
            pass
    tz = geo.get("timezone") or ""
    if tz:
        cdp.send("Emulation.setTimezoneOverride", {"timezoneId": tz})
        applied["timezone"] = tz
    lang = {"JP": "ja-JP", "US": "en-US", "GB": "en-GB", "DE": "de-DE",
            "FR": "fr-FR", "IN": "en-IN", "BR": "pt-BR", "NL": "nl-NL"}.get(
        (geo.get("country_code") or "").upper(), "en-US")
    cdp.send("Emulation.setLocaleOverride", {"locale": lang})
    try:
        ua = page.evaluate("() => navigator.userAgent")
        cdp.send("Emulation.setUserAgentOverride", {
            "userAgent": ua,
            "acceptLanguage": f"{lang},{lang.split('-')[0]},en-US,en",
        })
        applied["accept_language"] = lang
    except Exception:
        pass
    try:
        page.add_init_script(
            f"Object.defineProperty(navigator,'language',{{get:()=>'{lang}'}});"
            f"Object.defineProperty(navigator,'languages',{{get:()=>['{lang}', '{lang.split('-')[0]}', 'en-US', 'en']}});"
        )
    except Exception:
        pass
    applied["locale"] = lang
    if geo.get("lat") is not None and geo.get("lon") is not None:
        cdp.send("Emulation.setGeolocationOverride", {
            "latitude": float(geo["lat"]), "longitude": float(geo["lon"]), "accuracy": 80})
        applied["geolocation"] = [round(float(geo["lat"]), 3), round(float(geo["lon"]), 3)]
    return applied
