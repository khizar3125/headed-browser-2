"""Device profiles: desktop (Linux / Windows) and mobile emulation on a real headed Chrome.

Every profile reuses the browser's REAL version number so the composed User-Agent
always matches the actual engine (no stale hard-coded versions that anti-bot
systems flag as fake).

Available profiles:
    desktop-linux     default — real Linux Chrome fingerprint (untouched)
    desktop-windows   Windows NT 10.0 UA + client hints (x64), same window
    pixel-7           Android 14 phone: portrait window, mobile UA, DPR 2.625, touch
    galaxy-s23        Android 14 phone: portrait window, mobile UA, DPR 3.0, touch
    iphone-14         iOS Safari UA (note: engine stays Chromium — see README caveat)

Usage:
    DEVICE=pixel-7 ./sandbox_run.sh run.py --task tasks/example_task.py --sandbox
    python run.py --task tasks/example_task.py --launch --device desktop-windows

Mobile profiles also shrink the virtual display / window to phone size, so the
screen recording comes out as a natural portrait phone video.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field


@dataclass(frozen=True)
class DeviceProfile:
    name: str
    platform: str                 # navigator.platform
    ua_platform: str              # client-hint platform ("Windows" / "Android" / "iOS")
    ua_platform_part: str         # UA string platform segment
    mobile: bool
    width: int
    height: int
    dpr: float
    touch: bool
    model: str = ""
    platform_version: str = ""
    architecture: str = "x86"
    bitness: str = "64"
    extra_note: str = ""


DESKTOP_LINUX = DeviceProfile(
    name="desktop-linux",
    platform="Linux x86_64",
    ua_platform="Linux",
    ua_platform_part="X11; Linux x86_64",
    mobile=False,
    width=1920,
    height=1080,
    dpr=1.0,
    touch=False,
)

DESKTOP_WINDOWS = DeviceProfile(
    name="desktop-windows",
    platform="Win32",
    ua_platform="Windows",
    ua_platform_part="Windows NT 10.0; Win64; x64",
    mobile=False,
    width=1920,
    height=1080,
    dpr=1.0,
    touch=False,
    platform_version="15.0.0",
)

PIXEL_7 = DeviceProfile(
    name="pixel-7",
    platform="Linux armv8l",
    ua_platform="Android",
    ua_platform_part="Linux; Android 14; Pixel 7",
    mobile=True,
    width=412,
    height=915,
    dpr=2.625,
    touch=True,
    model="Pixel 7",
    platform_version="14.0.0",
    architecture="arm",
    bitness="32",
)

GALAXY_S23 = DeviceProfile(
    name="galaxy-s23",
    platform="Linux armv8l",
    ua_platform="Android",
    ua_platform_part="Linux; Android 14; SM-S911B",
    mobile=True,
    width=360,
    height=780,
    dpr=3.0,
    touch=True,
    model="SM-S911B",
    platform_version="14.0.0",
    architecture="arm",
    bitness="32",
)

IPHONE_14 = DeviceProfile(
    name="iphone-14",
    platform="iPhone",
    ua_platform="iOS",
    ua_platform_part="iPhone; CPU iPhone OS 17_5 like Mac OS X",
    mobile=True,
    width=390,
    height=844,
    dpr=3.0,
    touch=True,
    model="iPhone",
    platform_version="17.5.0",
    architecture="arm",
    bitness="32",
    extra_note="iOS Safari UA on a Chromium engine — fine for demos, detectable by deep checks.",
)

PROFILES: dict[str, DeviceProfile] = {
    p.name: p
    for p in (DESKTOP_LINUX, DESKTOP_WINDOWS, PIXEL_7, GALAXY_S23, IPHONE_14)
}

DEFAULT_DEVICE = "desktop-linux"


def get_device(name: str | None = None) -> DeviceProfile:
    name = (name or os.getenv("DEVICE", DEFAULT_DEVICE)).strip().lower()
    if name in PROFILES:
        return PROFILES[name]
    raise ValueError(
        f"unknown device '{name}'. Available: {', '.join(PROFILES)}"
    )


def is_mobile(name_or_profile: str | DeviceProfile | None = None) -> bool:
    p = get_device(name_or_profile) if isinstance(name_or_profile, str) or name_or_profile is None else name_or_profile
    return p.mobile


def profile_dir_suffix(profile: DeviceProfile) -> str:
    """Separate persistent Chrome profile per device class (cookies/logins stay consistent)."""
    return "mobile" if profile.mobile else "desktop"


def build_user_agent(profile: DeviceProfile, real_ua: str) -> str:
    """Compose the target UA from the browser's REAL engine version.

    real_ua e.g.: Mozilla/5.0 (X11; Linux x86_64) ... Chrome/156.0.8078.4 Safari/537.36
    """
    m = re.search(r"Chrome/[\d.]+", real_ua)
    chrome_part = m.group(0) if m else "Chrome/131.0.0.0"
    webkit = "AppleWebKit/537.36 (KHTML, like Gecko)"
    if profile.name == "iphone-14":
        return (
            "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) "
            "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1"
        )
    if profile.mobile:
        return f"Mozilla/5.0 ({profile.ua_platform_part}) {webkit} {chrome_part} Mobile Safari/537.36"
    return f"Mozilla/5.0 ({profile.ua_platform_part}) {webkit} {chrome_part} Safari/537.36"


def apply_device(context, page, profile: DeviceProfile) -> dict:
    """Apply a device profile to the live headed Chrome via CDP.

    Returns a report dict with before/after fingerprint values (handy for tests).
    """
    report: dict = {"device": profile.name}
    cdp = context.new_cdp_session(page)
    real_ua = page.evaluate("navigator.userAgent")
    report["engine_ua"] = real_ua
    ua = build_user_agent(profile, real_ua)

    chrome_ver = (re.findall(r"Chrome/(\d+)", real_ua) or ["156"])[0]
    full_ver = (re.findall(r"Chrome/([\d.]+)", real_ua) or [f"{chrome_ver}.0.0.0"])[0]

    metadata: dict = {
        "brands": [
            {"brand": "Not A;Brand", "version": "99"},
            {"brand": "Chromium", "version": chrome_ver},
            {"brand": "Google Chrome", "version": chrome_ver},
        ],
        "platform": profile.ua_platform,
        "mobile": profile.mobile,
        "architecture": profile.architecture,
        "bitness": profile.bitness,
        "platformVersion": profile.platform_version,
        "model": profile.model,
        "uaFullVersion": full_ver,
    }

    override: dict = {"userAgent": ua, "platform": profile.ua_platform, "userAgentMetadata": metadata}
    cdp.send("Emulation.setUserAgentOverride", override)

    inner_w = page.evaluate("window.innerWidth")
    inner_h = page.evaluate("window.innerHeight")
    if profile.mobile or profile.dpr != 1.0:
        cdp.send(
            "Emulation.setDeviceMetricsOverride",
            {
                "width": profile.width,
                "height": max(profile.height, inner_h),
                "deviceScaleFactor": profile.dpr,
                "mobile": profile.mobile,
            },
        )

    if profile.touch:
        cdp.send("Emulation.setTouchEmulationEnabled", {"enabled": True, "maxTouchPoints": 5})
        cdp.send(
            "Emulation.setEmitTouchEventsForMouse",
            {"enabled": True, "configuration": "mobile"},
        )

    report["ua"] = ua
    report["inner_viewport"] = [inner_w, inner_h]
    # LOCAL FIX (Fix 17): keep a strong reference to the CDP session on the
    # context. If the session object is garbage-collected mid-run, Playwright
    # detaches it and Chrome silently drops the device-metrics override —
    # the viewport then falls back to the plain window size (500px) and the
    # "mobile" emulation is gone. Holding the session keeps it alive for
    # the whole run.
    try:
        context._device_cdp_session = cdp  # type: ignore[attr-defined]
    except Exception:
        pass
    return report


def verify_device(page, profile: DeviceProfile) -> dict:
    """Live fingerprint checks — used by tests and `verify_device()` in run.py."""
    return {
        "ua": page.evaluate("navigator.userAgent"),
        "platform": page.evaluate("navigator.platform"),
        "ua_platform": page.evaluate(
            "navigator.userAgentData ? navigator.userAgentData.platform : null"
        ),
        "mobile_ua": page.evaluate(
            "navigator.userAgentData ? navigator.userAgentData.mobile : null"
        ),
        "touch_points": page.evaluate("navigator.maxTouchPoints"),
        "viewport": page.evaluate("[window.innerWidth, window.innerHeight]"),
        "dpr": page.evaluate("window.devicePixelRatio"),
        "screen": page.evaluate("[screen.width, screen.height]"),
    }
