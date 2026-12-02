"""Sandbox mode: real headed Chrome (Xvfb) in a no-root environment + CDP screencast recording.

Chrome: from the ms-playwright cache, with user-extracted system libs (LD_LIBRARY_PATH).
Display: headed Chrome on Xvfb (proot-wrapped) => screen/UA/window are all real,
no headless fingerprint. Falls back to headless when Xvfb is unavailable.
Recording: CDP Page.startScreencast -> JPEG frames -> rootfs ffmpeg -> MP4.

Mobile device profiles get a portrait-sized Xvfb screen and window, so the
recording comes out as a natural phone-shaped video.
"""
from __future__ import annotations

import base64
import os
import shutil
import socket
import subprocess
import tempfile
import time
from pathlib import Path

from patchright.sync_api import BrowserContext, Page

HOME = Path.home()
CHROME_BIN = sorted(HOME.glob(".cache/ms-playwright/chromium-*/chrome-linux*/chrome"))
CHROME_BIN = str(CHROME_BIN[-1]) if CHROME_BIN else os.getenv("CHROME_BIN", "chromium")
FFMPEG_BIN = sorted(HOME.glob(".cache/ms-playwright/ffmpeg-*/ffmpeg-linux"))
# LOCAL FIX: the ms-playwright ffmpeg is a minimal build — it has NO image2
# demuxer (only image2pipe) and NO libx264 encoder, so ScreencastRecorder
# could never produce an MP4 with it ("Error opening input file" + no
# libx264). Prefer a full system ffmpeg when one exists.
_sys_ffmpeg = shutil.which("ffmpeg")
FFMPEG_BIN = _sys_ffmpeg or (str(FFMPEG_BIN[-1]) if FFMPEG_BIN else "ffmpeg")
ROOTFS_FFMPEG = HOME / "rootfs/usr/bin/ffmpeg"
if ROOTFS_FFMPEG.exists():
    FFMPEG_BIN = str(ROOTFS_FFMPEG)

LIB_PATH = (
    f"{HOME}/rootfs/usr/lib/x86_64-linux-gnu/pulseaudio:"
    f"{HOME}/rootfs/usr/lib/x86_64-linux-gnu:{HOME}/rootfs/usr/lib"
)
SANDBOX_ENV = {
    **os.environ,
    "LD_LIBRARY_PATH": LIB_PATH,
    "FONTCONFIG_FILE": f"{HOME}/rootfs/etc/fonts/fonts.conf",
}


def is_sandbox() -> bool:
    return (HOME / "rootfs/etc/fonts/fonts.conf").exists() and CHROME_BIN.startswith(str(HOME))


XVFB_DISPLAY = int(os.getenv("XVFB_DISPLAY", "99"))
PROOT_BIN = HOME / "rootfs/usr/bin/proot"
XVFB_BIN = HOME / "rootfs/usr/bin/Xvfb"
XDOTOOL_BIN = HOME / "rootfs/usr/bin/xdotool"


def _x11_socket(display: int = XVFB_DISPLAY) -> Path:
    return Path(f"/tmp/.X11-unix/X{display}")


def _xvfb_running(display: int = XVFB_DISPLAY) -> bool:
    try:
        r = subprocess.run(["pgrep", "-f", f"Xvfb :{display}"],
                           capture_output=True, text=True)
        return r.returncode == 0 and bool(r.stdout.strip())
    except Exception:
        return False


def _clear_stale_lock(display: int = XVFB_DISPLAY) -> None:
    """A crashed Xvfb leaves /tmp/.X{n}-lock and /tmp/.X11-unix/X{n} behind;
    the next start then fails forever with 'server is already active'."""
    if _xvfb_running(display):
        return
    for path in (Path(f"/tmp/.X{display}-lock"), _x11_socket(display)):
        try:
            path.unlink()
        except OSError:
            pass


def start_xvfb(width: int = 1920, height: int = 1080, display: int = XVFB_DISPLAY) -> bool:
    """Start Xvfb (proot-wrapped); returns True if it is already running.

    LOCAL FIX: on a normal Linux box there is no ~/rootfs proot setup, so fall
    back to the system Xvfb from PATH instead of returning False (which used
    to force every --sandbox run into headless mode).
    """
    if not (PROOT_BIN.exists() and XVFB_BIN.exists()):
        import shutil
        sys_xvfb = shutil.which("Xvfb")
        if not sys_xvfb:
            return False
        _clear_stale_lock(display)
        if _x11_socket(display).exists():
            return True
        subprocess.Popen(
            [sys_xvfb, f":{display}", "-screen", "0", f"{width}x{height}x24", "-nolisten", "tcp"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        deadline = time.time() + 20
        while time.time() < deadline:
            if _x11_socket(display).exists():
                return True
            time.sleep(0.5)
        return False
    _clear_stale_lock(display)
    if _x11_socket(display).exists():
        return True
    cmd = [
        str(PROOT_BIN),
        "-b", f"{HOME}/rootfs/usr/bin/xkbcomp:/usr/bin/xkbcomp",
        "-b", f"{HOME}/rootfs/usr/share/X11/xkb:/usr/share/X11/xkb",
        "-b", f"{HOME}/rootfs/usr/share/fonts:/usr/share/fonts",
        "-b", f"{HOME}/rootfs/usr/lib/xorg:/usr/lib/xorg",
        str(XVFB_BIN), f":{display}", "-screen", "0", f"{width}x{height}x24",
        "-nolisten", "tcp",
    ]
    subprocess.Popen(cmd, env=SANDBOX_ENV, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    deadline = time.time() + 20
    while time.time() < deadline:
        if _x11_socket(display).exists():
            return True
        time.sleep(0.5)
    return False


def _dismiss_chrome_modals(display: int = XVFB_DISPLAY, attempts: int = 4) -> None:
    """On a fresh profile the 'Additional Terms of Service' modal blocks CDP;
    accept it with xdotool Tab+Return (the choice persists in the profile)."""
    if not XDOTOOL_BIN.exists() or not _x11_socket(display).exists():
        return
    env = {**SANDBOX_ENV, "DISPLAY": f":{display}"}
    for _ in range(attempts):
        r = subprocess.run(
            [str(XDOTOOL_BIN), "search", "--name", "Terms of Service"],
            capture_output=True, text=True, env=env,
        )
        if r.returncode != 0 or not r.stdout.strip():
            return
        for win in r.stdout.split():
            subprocess.run([str(XDOTOOL_BIN), "key", "--window", win, "Tab"], env=env, capture_output=True)
            time.sleep(0.3)
            subprocess.run([str(XDOTOOL_BIN), "key", "--window", win, "Return"], env=env, capture_output=True)
        time.sleep(2)


def _cdp_alive(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1):
            return True
    except OSError:
        return False


def start_chrome(port: int = 9222, width: int = 1920, height: int = 1080,
                 headless: bool | None = None, mobile: bool = False) -> subprocess.Popen | None:
    """Launch headed Chrome on Xvfb with CDP. Mobile profiles get a portrait screen.

    If Chrome is already running with CDP on `port`, it is reused as-is (logins,
    cookies and tabs survive across runs). Set FORCE_CHROME_RESTART=1 to relaunch.
    The default profile lives under data/ (persistent), not /tmp.
    """
    profile = Path(os.getenv("CHROME_PROFILE", "data/chrome-profile")).resolve()
    if _cdp_alive(port) and os.getenv("FORCE_CHROME_RESTART", "") != "1":
        print(f"[chrome] reusing running Chrome on :{port} (profile: {profile.name})")
        return None
    subprocess.run(["pkill", "-f", f"user-data-dir={profile}"], capture_output=True)
    time.sleep(1)
    for lock in profile.glob("Singleton*"):
        try:
            lock.unlink()
        except OSError:
            pass
    xvfb_h = height + 60 if mobile else height
    # LOCAL FIX (Fix 17): Chrome places its window at (10,10) on Xvfb with
    # no window manager, so a mobile window exactly as wide as the display
    # loses its right 10px in the recording. Give the display 20px of
    # slack so the whole window fits.
    xvfb_w = width + 20 if mobile else width
    if headless is None:
        headless = os.getenv("CHROME_HEADLESS", "") == "1" or not start_xvfb(xvfb_w, xvfb_h)
    args = [
        CHROME_BIN,
        "--no-sandbox", "--disable-dev-shm-usage",
        "--disable-blink-features=AutomationControlled",
        "--no-first-run", "--no-default-browser-check",
        "--disable-session-crashed-bubble", "--hide-crash-restore-bubble",
        "--test-type", "--disable-infobars",
        f"--remote-debugging-port={port}",
        f"--user-data-dir={profile}",
        f"--window-size={width},{height}",
    ]
    # LOCAL FIX (test-only): the VM's own egress proxy MITMs TLS with the
    # "Hatch Sandbox Egress CA" (curl trusts it via /etc/ssl/certs, Chromium
    # here does not pick it up from its NSS store), so external HTTPS pages
    # fail with ERR_CERT_AUTHORITY_INVALID. Setting
    # CHROME_IGNORE_CERT_ERRORS=1 adds --ignore-certificate-errors for a
    # local test run only. Never use on real sites / logins.
    if os.getenv("CHROME_IGNORE_CERT_ERRORS", "") == "1":
        args.append("--ignore-certificate-errors")
    env = {**SANDBOX_ENV}
    if headless:
        args.insert(1, "--headless=new")
        args.insert(2, "--disable-gpu")
    else:
        env["DISPLAY"] = f":{XVFB_DISPLAY}"
    proxy = os.getenv("PROXY_URL", "").strip()
    if proxy:
        args.append(f"--proxy-server={proxy}")
        print(f"[chrome] proxy ON: {proxy.rsplit('@', 1)[-1]}")
    # LOCAL FIX (Fix 18): CHROME_APP_MODE=1 opens the window as an "app"
    # window — no tab strip, no address bar, just the page (plus a thin
    # window title bar, which the Shorts converter crops off). This is what
    # makes the recording look like a phone screen instead of desktop Chrome.
    if os.getenv("CHROME_APP_MODE", "") == "1":
        args.append("--app=about:blank")
    else:
        args.append("about:blank")
    # LOCAL FIX (Fix 20): CHROME_FORCE_DARK=1 enables Chrome's built-in
    # "darken websites" feature (WebContentsForceDark) — the same
    # algorithm Android Chrome uses for its dark theme. prefers-color-scheme
    # emulation alone did NOT darken Google/Wikipedia (probe run: google /
    # cat / felidae stayed white, mean brightness ~220; only the donation
    # banner on wikipedia.org was dark). With this flag the real pages
    # render dark, like Khizar's phone screenshots.
    if os.getenv("CHROME_FORCE_DARK", "") == "1":
        args.append("--enable-features=WebContentsForceDark")
    mode = "headless" if headless else f"headed (Xvfb :{XVFB_DISPLAY} {xvfb_w}x{xvfb_h})"
    print(f"[chrome] launch {mode} window {width}x{height}")
    proc = subprocess.Popen(
        args, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    if not headless:
        deadline = time.time() + 30
        while time.time() < deadline:
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=2):
                    return proc
            except OSError:
                _dismiss_chrome_modals()
                time.sleep(1.5)
    return proc


class ScreencastRecorder:
    """MP4 recording of the session (CDP screencast) — works headed on Xvfb or headless.

    FPS comes from RECORD_FPS (default 30).
    """

    def __init__(self, context: BrowserContext, page: Page, out_dir: str | Path = "data/recordings"):
        self.out_dir = Path(out_dir)
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self.cdp = context.new_cdp_session(page)
        self.frame_dir = Path(tempfile.mkdtemp(prefix="screencast_"))
        self.count = 0
        self.max_frames = 6000
        self.fps = int(os.getenv("RECORD_FPS", "30"))
        self.cdp.on("Page.screencastFrame", self._on_frame)

    def _on_frame(self, params: dict) -> None:
        if self.count >= self.max_frames:
            return
        data = params.get("data", "")
        if not data:
            return
        (self.frame_dir / f"{self.count:06d}.jpg").write_bytes(base64.b64decode(data))
        self.count += 1
        try:
            self.cdp.send("Page.screencastFrameAck", {"sessionId": params["sessionId"]})
        except Exception:
            pass

    def start(self) -> None:
        self.cdp.send("Page.startScreencast", {"format": "jpeg", "everyNthFrame": 1})

    def stop(self) -> Path | None:
        try:
            self.cdp.send("Page.stopScreencast")
        except Exception:
            pass
        if self.count < 2:
            return None
        out = self.out_dir / f"sandbox_session_{time.strftime('%Y%m%d_%H%M%S')}.mp4"
        # LOCAL FIX: frames are written 0-based (000000.jpg) but ffmpeg's image2
        # demuxer defaults to -start_number 1, so with few frames it found no
        # input at all ("Error opening input file") and stop() returned None
        # with no message. Also surface ffmpeg's stderr on failure instead of
        # silently swallowing it.
        r = subprocess.run(
            [FFMPEG_BIN, "-y", "-framerate", str(self.fps),
             "-start_number", "0",
             "-i", str(self.frame_dir / "%06d.jpg"),
             "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2",
             "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "28", str(out)],
            check=False, capture_output=True, text=True, env=SANDBOX_ENV,
        )
        if r.returncode != 0:
            print(f"[recorder] ffmpeg failed (rc={r.returncode}): {r.stderr.strip().splitlines()[-1] if r.stderr.strip() else ''}")
        subprocess.run(["rm", "-rf", str(self.frame_dir)], check=False)
        return out if out.exists() else None
