"""Free CAPTCHA solver helpers (LOCAL FIX — this file was missing from the repo).

agent_solve.py imports raw_press, save_agent_pack, solve_recaptcha_audio and
drag_slider from here, and the README documents this module, but the file was
not in the repository (lost in a restore commit). Without it every
agent_solve.py solver command crashed with ModuleNotFoundError.

Implemented with patchright + stdlib only:
- raw_press: raw CDP mouse press/release (works inside challenge iframes that
  intercept Playwright's hit-tested clicks).
- save_agent_pack: page screenshot + pack.json tile-map + prompt text for the
  operator's vision loop.
- drag_slider: human-like mouse drag for rotate/slider puzzles.
- solve_recaptcha_audio: implemented with faster-whisper (tiny model, int8)
  when the package is installed; falls back to False with a clear message
  when it is not. Downloads the audio challenge MP3, transcribes the spoken
  digits (number words are mapped to digits), types them in and verifies.
- ocr_image_bytes: local OCR via ddddocr (lazy-loaded DdddOcr, no network).
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

OUT_DIR = Path("data/challenge")

_ocr_engine = None
_whisper_model = None

# Spoken number words (reCAPTCHA audio reads the digits out loud as words).
# Whisper hears them many ways: single digits ("three seven"), teens
# ("eleven twelve"), tens ("twenty one" = 2,1) or doubled digits
# ("double three" = 3,3). The parser below turns all of those into digits.
_ONES = {
    "zero": "0", "oh": "0", "o": "0", "one": "1", "two": "2", "three": "3",
    "four": "4", "five": "5", "six": "6", "seven": "7", "eight": "8",
    "nine": "9",
}
_TEENS = {
    "ten": "10", "eleven": "11", "twelve": "12", "thirteen": "13",
    "fourteen": "14", "fifteen": "15", "sixteen": "16", "seventeen": "17",
    "eighteen": "18", "nineteen": "19",
}
_TENS = {
    "twenty": "2", "thirty": "3", "forty": "4", "fifty": "5",
    "sixty": "6", "seventy": "7", "eighty": "8", "ninety": "9",
}


def words_to_digits(text: str) -> str:
    """Spoken numbers -> digits.

    'one two three four' -> '1234'; 'twenty one' -> '21' (tens word
    followed by a ones word); 'eleven' -> '11'; 'double three' -> '33';
    'one hundred' -> '100'. Digits that are already digits pass through.
    """
    toks = re.findall(r"[a-z]+|\d", text.lower())
    out: list[str] = []
    i = 0
    while i < len(toks):
        tok = toks[i]
        if tok.isdigit():
            out.append(tok)
            i += 1
        elif tok in ("double", "triple"):
            # "double three" -> "33", "triple seven" -> "777"
            nxt = toks[i + 1] if i + 1 < len(toks) else ""
            d = _ONES.get(nxt)
            if d:
                out.append(d * (2 if tok == "double" else 3))
                i += 2
            else:
                i += 1
        elif tok in _TENS:
            # "twenty one" -> "21"; lone "twenty" -> "2" (spoken digit).
            nxt = toks[i + 1] if i + 1 < len(toks) else ""
            if nxt in _ONES:
                out.append(_TENS[tok])
                out.append(_ONES[nxt])
                i += 2
            else:
                out.append(_TENS[tok])
                i += 1
        elif tok in _TEENS:
            out.append(_TEENS[tok])
            i += 1
        elif tok in _ONES:
            # "one hundred" -> "100": the ones digit becomes digit + "00".
            if i + 1 < len(toks) and toks[i + 1] == "hundred":
                out.append(_ONES[tok] + "00")
                i += 2
            else:
                out.append(_ONES[tok])
                i += 1
        else:
            # Filler words ("and", "the", "please", ...) are ignored.
            i += 1
    return "".join(out)


def _clean_ocr_text(text: str) -> str:
    """Keep only A-Z0-9, uppercase — that is all a text CAPTCHA answer is."""
    return re.sub(r"[^A-Za-z0-9]", "", text or "").upper()


def preprocess_captcha_variants(data: bytes) -> list[tuple[str, bytes]]:
    """Build OCR input variants from raw image bytes (Pillow, local only).

    Returns [(name, png_bytes), ...] in try-order:
      raw      — the image as screenshotted (ddddocr's own preprocessing).
      gray2x   — grayscale, 2x upscale, autocontrast (helps thin/small text).
      thresh   — gray2x + hard threshold to black/white (helps noisy
                 backgrounds and coloured text on coloured background).
    If Pillow is missing or the image cannot be decoded, returns raw only.
    """
    variants: list[tuple[str, bytes]] = [("raw", data)]
    try:
        import io
        from PIL import Image, ImageEnhance, ImageOps

        img = Image.open(io.BytesIO(data))
        img = img.convert("L")
        w, h = img.size
        big = img.resize((w * 2, h * 2), Image.LANCZOS)
        big = ImageOps.autocontrast(big)
        buf = io.BytesIO()
        big.save(buf, format="PNG")
        variants.append(("gray2x", buf.getvalue()))
        bw = big.point(lambda p: 255 if p > 140 else 0)
        bw = ImageEnhance.Contrast(bw).enhance(1.5)
        buf2 = io.BytesIO()
        bw.save(buf2, format="PNG")
        variants.append(("thresh", buf2.getvalue()))
    except Exception as exc:
        print(f"[free_solver] OCR preprocess skipped: {exc}")
    return variants


def ocr_image_bytes(data: bytes) -> str:
    """Run local ddddocr OCR on raw image bytes; returns the recognised text.

    Tries the raw image first, then preprocessed variants (gray2x, thresh).
    A variant wins when it reads a plausible answer (2+ alphanumerics). If
    two variants agree on the same text, that text wins immediately — two
    independent reads agreeing is much stronger than one lucky read.
    Returns '' when nothing plausible was read.
    """
    global _ocr_engine
    if _ocr_engine is None:
        from ddddocr import DdddOcr
        _ocr_engine = DdddOcr(show_ad=False)
    seen: dict[str, int] = {}
    for name, variant in preprocess_captcha_variants(data):
        try:
            text = _clean_ocr_text(_ocr_engine.classification(variant))
        except Exception as exc:
            print(f"[free_solver] OCR variant {name} failed: {exc}")
            continue
        if len(text) < 2:
            print(f"[free_solver] OCR variant {name}: too short ({text!r}), trying next.")
            continue
        seen[text] = seen.get(text, 0) + 1
        print(f"[free_solver] OCR variant {name}: {text!r}")
        if seen[text] >= 2:
            return text  # two variants agree — take it
        if name == "thresh":
            return text  # last variant; best we have
    # Only one plausible read, or none at all.
    if seen:
        return next(iter(seen))
    return ""


def raw_press(page, x: float, y: float) -> None:
    """Raw CDP press at absolute (x, y): mousePressed + mouseReleased."""
    try:
        cdp = page.context.new_cdp_session(page)
        cdp.send("Input.dispatchMouseEvent", {
            "type": "mousePressed", "x": x, "y": y, "button": "left", "clickCount": 1,
        })
        time.sleep(0.08)
        cdp.send("Input.dispatchMouseEvent", {
            "type": "mouseReleased", "x": x, "y": y, "button": "left", "clickCount": 1,
        })
    except Exception:
        page.mouse.click(x, y)


def save_agent_pack(page, label: str = "status") -> dict:
    """Save page screenshot + pack.json for the AI-in-loop vision solver."""
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    try:
        from core.captcha import detect_challenge
        kind = detect_challenge(page)
    except Exception:
        kind = None
    page.screenshot(path=str(OUT_DIR / f"{label}_page.png"))
    tiles: list[dict] = []
    # Tile boxes for the known grid widgets, if their frame is present.
    for needle, sel in [
        ("recaptcha/api2/bframe", ".rc-imageselect-tile"),
        ("hcaptcha.com/captcha/v1", ".task-image, .challenge-answer .image"),
    ]:
        for f in page.frames:
            if needle in (f.url or ""):
                try:
                    fe = f.frame_element()
                    fbox = fe.bounding_box() or {"x": 0, "y": 0}
                    local = f.evaluate(
                        """sel => [...document.querySelectorAll(sel)].map(t => {
                            const r = t.getBoundingClientRect();
                            return {x: r.x, y: r.y, w: r.width, h: r.height};})""",
                        sel,
                    )
                    for t in local:
                        tiles.append({
                            "x": fbox["x"] + t["x"], "y": fbox["y"] + t["y"],
                            "w": t["w"], "h": t["h"],
                        })
                except Exception:
                    pass
                break
    # Fallback: custom grids live on the main page, not in a challenge
    # frame (e.g. the local mock's .tile grid). Scan the page itself.
    if not tiles:
        for sel in [".rc-imageselect-tile", ".tile", ".task-image",
                    ".challenge-answer .image", "[data-tile]"]:
            try:
                local = page.evaluate(
                    """sel => [...document.querySelectorAll(sel)].map(t => {
                        const r = t.getBoundingClientRect();
                        return {x: r.x + window.scrollX, y: r.y + window.scrollY,
                                w: r.width, h: r.height};})""",
                    sel,
                )
                if local:
                    tiles.extend(local)
                    break
            except Exception:
                continue
    # Number tiles 1-based, row-major (top-left = 1), and work out the grid
    # shape from the tile positions so the operator sees rows x cols.
    tiles.sort(key=lambda t: (round(t["y"] / 20), t["x"]))
    for i, t in enumerate(tiles):
        t["n"] = i + 1
    rows = len({round(t["y"] / 20) for t in tiles}) if tiles else 0
    cols = len(tiles) // rows if rows else 0
    info = {
        "kind": kind,
        "url": (page.url or "")[:200],
        "tiles": tiles,
        "grid": {"rows": rows, "cols": cols, "count": len(tiles)} if tiles else None,
        "prompt": (
            "Look at the page screenshot. If a challenge grid is visible, "
            "it is a "
            + (f"{rows}x{cols} grid of {len(tiles)} tiles" if tiles else "grid")
            + "; tiles are numbered 1-based, row-major, top-left = 1. "
            "List the tile numbers that match the asked category, then solve "
            "with agent_solve.py (e.g. recaptcha --tiles 4,5 --submit)."
        ),
    }
    (OUT_DIR / "pack.json").write_text(json.dumps(info, indent=2))
    return info


def drag_slider(page, handle: str, dx: float) -> bool:
    """Human-like drag of a slider/rotate handle by dx pixels. Returns success.

    Eased drag with a small overshoot-and-correct at the end (humans miss
    the target and come back), plus tiny vertical jitter — the same motion
    a real hand makes, which also lands more reliably on snap-to-grid
    sliders than a single straight drag.
    """
    try:
        loc = page.locator(handle).first
        box = loc.bounding_box(timeout=5000)
        if not box:
            print(f"[free_solver] slider handle not found: {handle}")
            return False
        sx, sy = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
        steps = max(8, int(abs(dx) / 6))
        page.mouse.move(sx, sy)
        time.sleep(0.15)
        page.mouse.down()
        # Main drag: smoothstep ease towards a slight overshoot.
        over = dx * 1.06
        for i in range(1, steps + 1):
            t = i / steps
            eased = t * t * (3 - 2 * t)  # smoothstep
            page.mouse.move(sx + over * eased, sy + (1 if i % 3 == 0 else 0))
            time.sleep(0.02)
        # Correct back to the exact target in a few small steps.
        time.sleep(0.12)
        for i in range(1, 5):
            t = i / 4
            page.mouse.move(sx + over + (dx - over) * t, sy)
            time.sleep(0.03)
        page.mouse.up()
        time.sleep(0.2)
        return True
    except Exception as exc:
        print(f"[free_solver] drag failed: {exc}")
        return False


def _load_whisper():
    """Lazy-load the Whisper model (CPU, int8 — lightest usable setup).

    Model name comes from WHISPER_MODEL (default "tiny", ~75MB). First call
    downloads the model. Kept lazy so importing this module never pays the
    cost, and so a missing package degrades gracefully.
    """
    global _whisper_model
    if _whisper_model is None:
        import os
        from faster_whisper import WhisperModel
        name = os.getenv("WHISPER_MODEL", "tiny") or "tiny"
        _whisper_model = WhisperModel(name, device="cpu", compute_type="int8")
    return _whisper_model


def _clean_audio(mp3_path: str) -> str | None:
    """Preprocess a challenge MP3 for ASR (ffmpeg, system binary only).

    Live reCAPTCHA audio is quiet and distorted: loudnorm to -16 LUFS,
    300 Hz high-pass, FFT denoise, 16 kHz mono WAV. Returns the WAV path,
    or None when ffmpeg is missing/fails (caller then tries the raw file).
    """
    import shutil
    import subprocess

    if not shutil.which("ffmpeg"):
        return None
    wav = str(Path(mp3_path).with_suffix(".clean16k.wav"))
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", mp3_path,
           "-af", "loudnorm=I=-16:TP=-1.5:LRA=11,highpass=f=300,"
                  "afftdn=nf=-25,volume=2.0",
           "-ar", "16000", "-ac", "1", wav]
    try:
        subprocess.run(cmd, timeout=60, check=True)
    except Exception as exc:
        print(f"[free_solver] audio cleanup failed: {exc}")
        return None
    if Path(wav).exists() and Path(wav).stat().st_size > 1000:
        return wav
    return None


def _transcribe_digits(audio_path: str) -> str:
    """Transcribe spoken digits from an audio file -> e.g. '4821'.

    Tries the ffmpeg-cleaned track first, then the raw file; returns the
    first run of valid digits (3-10), else ''.
    """
    model = _load_whisper()
    for label, path in (("cleaned", _clean_audio(audio_path)),
                        ("raw", audio_path)):
        if not path:
            continue
        try:
            segments, _info = model.transcribe(path, language="en", beam_size=1)
        except Exception as exc:
            print(f"[free_solver] transcribe ({label}) failed: {exc}")
            continue
        text = " ".join(s.text for s in segments)
        print(f"[free_solver] audio heard ({label}): {text!r}")
        digits = words_to_digits(text)
        if _valid_digits(digits):
            return digits
    return ""


def _find_bframe(page):
    """Current reCAPTCHA challenge frame, or None when it is not open."""
    for f in page.frames:
        if "recaptcha/api2/bframe" in (f.url or ""):
            return f
    return None


def _wait_audio_src(frame, prev_src: str, timeout: float = 10.0) -> str:
    """Wait for #audio-source to have a src different from prev_src.

    FIX 14: after a reload Google serves a NEW audio URL — the old one is
    spent and returns empty (Fix 13 round 2 downloaded 0 bytes on all
    attempts). Returns the fresh src, or whatever src is present when the
    wait times out ('' when none).
    """
    deadline = time.time() + timeout
    src = ""
    while time.time() < deadline:
        try:
            el = frame.locator("#audio-source").first
            el.wait_for(state="attached", timeout=2000)
            src = el.get_attribute("src") or ""
        except Exception:
            src = ""
        if src and src != prev_src:
            return src
        time.sleep(0.5)
    return src


def _looks_like_mp3(data: bytes) -> bool:
    """Cheap MP3 sanity check: ID3 tag or an MPEG frame-sync header."""
    if len(data) < 512:
        return False
    if data[:3] == b"ID3":
        return True
    return data[0] == 0xFF and (data[1] & 0xE0) == 0xE0


_FETCH_JS = """async (url) => {
  // Fetch inside the challenge frame itself: the browser's own network
  // stack (proxy + cookies) is used, unlike Playwright's APIRequestContext.
  try {
    const r = await fetch(url, {credentials: 'include'});
    if (!r.ok) return {ok: false, status: r.status};
    const buf = await r.arrayBuffer();
    const bytes = new Uint8Array(buf);
    let bin = '';
    const CH = 0x8000;
    for (let i = 0; i < bytes.length; i += CH) {
      bin += String.fromCharCode.apply(null, bytes.subarray(i, i + CH));
    }
    return {ok: true, status: r.status, b64: btoa(bin)};
  } catch (e) {
    return {ok: false, status: 0, error: String(e)};
  }
}"""


def _fetch_in_page(frame, src: str) -> bytes | None:
    """Download via fetch() inside the challenge frame (browser proxy).

    Returns the bytes, or None when fetch failed / non-2xx. The browser's
    own network stack is used, so the VM egress proxy (and its auth) apply
    — the APIRequestContext path below does not use it at all.
    """
    try:
        res = frame.evaluate(_FETCH_JS, src)
    except Exception as exc:
        print(f"[free_solver] in-page fetch error: {exc}")
        return None
    if not res or not res.get("ok"):
        print(f"[free_solver] in-page fetch HTTP "
              f"{res.get('status') if res else '?'} for {src[:80]}")
        return None
    try:
        import base64
        return base64.b64decode(res["b64"])
    except Exception as exc:
        print(f"[free_solver] in-page fetch base64 decode failed: {exc}")
        return None


def _fetch_via_requests(src: str) -> bytes | None:
    """Download via `requests` (honours HTTPS_PROXY env + system CA store).

    Fallback when the in-page fetch cannot run (e.g. frame navigated away).
    Returns the bytes, or None on any error / non-2xx.
    """
    try:
        import requests
        resp = requests.get(src, timeout=30)
    except Exception as exc:
        print(f"[free_solver] requests download error: {exc}")
        return None
    if resp.status_code != 200:
        print(f"[free_solver] requests download HTTP {resp.status_code}.")
        return None
    return resp.content


def _download_audio(page, frame, src: str, round_no: int, tries: int = 3) -> bytes | None:
    """Download the challenge MP3 with retries; None when it never arrives.

    FIX 12 (Bug 1): the old code used page.context.request (Playwright's
    APIRequestContext), which does NOT use the browser's proxy — it did a
    direct TLS handshake and the egress proxy answered "SSL wrong version
    number", so on the live demo every download failed and Whisper never
    got any audio. Now: try the in-page fetch first (browser proxy +
    cookies), fall back to `requests` (env proxy + system CA), and only
    then give up. Retries with a short backoff, and the bytes must look
    like an MP3 before they are returned — a truncated file or an HTML
    error page is not audio.
    """
    for attempt in range(1, tries + 1):
        body = _fetch_in_page(frame, src)
        if body is None:
            body = _fetch_via_requests(src)
        if body is None:
            print(f"[free_solver] audio round {round_no}: download failed "
                  f"(attempt {attempt}/{tries}).")
            time.sleep(1.5 * attempt)
            continue
        if not _looks_like_mp3(body):
            print(f"[free_solver] audio round {round_no}: downloaded "
                  f"{len(body)} bytes but not an MP3 (attempt {attempt}/{tries}).")
            time.sleep(1.5 * attempt)
            continue
        print(f"[free_solver] audio round {round_no}: MP3 downloaded, "
              f"{len(body)} bytes (attempt {attempt}).")
        return body
    return None


def _valid_digits(digits: str) -> bool:
    """A reCAPTCHA audio answer is a short run of digits (3-10)."""
    return 3 <= len(digits) <= 10 and digits.isdigit()


def solve_recaptcha_audio(page, max_rounds: int = 4) -> bool:
    """reCAPTCHA audio solver (local, free, no keys).

    Per round: switch the challenge to audio -> download the MP3 -> transcribe
    the spoken digits with faster-whisper (tiny, int8) -> type them in ->
    verify. Returns True when the g-recaptcha-response token appears.
    Needs faster-whisper installed; returns False (never raises) when it is
    missing, the model cannot load, or no audio challenge is present.
    Note: Google disables the audio path on suspicious IPs — then this
    returns False and the caller falls back to manual takeover.
    """
    try:
        import faster_whisper  # noqa: F401
    except ImportError:
        print("[free_solver] audio solver unavailable: faster-whisper is not "
              "installed (pip install faster-whisper, ~75MB model download).")
        return False
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    prev_src = ""
    for round_no in range(1, max_rounds + 1):
        # FIX 14: re-find the challenge frame EVERY round — after a reload
        # the frame may be replaced, and a stale frame object serves stale
        # selectors/URLs (Fix 13 round 2: 0 bytes on all attempts).
        frame = _find_bframe(page)
        if frame is None:
            print(f"[free_solver] audio round {round_no}: challenge frame gone.")
            return False
        try:
            # 1. Switch to the audio challenge (if not already on it).
            try:
                btn = frame.locator("#recaptcha-audio-button").first
                if btn.is_visible(timeout=3000):
                    btn.click(timeout=5000)
                    time.sleep(1.5)
            except Exception:
                pass
            # 2. Fresh audio URL for THIS round (never reuse the old one).
            src = _wait_audio_src(frame, prev_src)
            if not src:
                print(f"[free_solver] audio round {round_no}: no audio source.")
                _audio_reload(frame)
                continue
            if src.startswith("/"):
                from urllib.parse import urljoin
                src = urljoin(frame.url or "https://www.google.com", src)
            body = _download_audio(page, frame, src, round_no)
            if body is None:
                print(f"[free_solver] audio round {round_no}: download failed, "
                      "reloading for a fresh challenge.")
                prev_src = src
                _audio_reload(frame)
                continue
            prev_src = src
            mp3 = OUT_DIR / "audio.mp3"
            mp3.write_bytes(body)
            # 3. Transcribe (cleaned track first, then raw) -> digits.
            digits = _transcribe_digits(str(mp3))
            print(f"[free_solver] audio round {round_no}: digits={digits!r}")
            if not _valid_digits(digits):
                print(f"[free_solver] audio round {round_no}: digits invalid "
                      f"({digits!r}) — need 3-10 digits, reloading.")
                _audio_reload(frame)
                continue
            # 4. Type the digits and verify.
            frame.locator("#audio-response").first.fill(digits, timeout=5000)
            frame.locator("#recaptcha-verify-button").first.click(timeout=5000)
            time.sleep(2)
            if _recaptcha_solved(page):
                print(f"[free_solver] audio solver: SOLVED in round {round_no}.")
                return True
            print(f"[free_solver] audio round {round_no}: not solved, reloading.")
            _audio_reload(frame)
        except Exception as exc:
            print(f"[free_solver] audio round {round_no} failed: {exc}")
            try:
                _audio_reload(frame)
            except Exception:
                pass
    print(f"[free_solver] audio solver: gave up after {max_rounds} rounds.")
    return False


def try_image_challenge(page, label: str = "demo_image_challenge") -> dict | None:
    """Switch the open challenge to the image grid and save an agent-vision
    pack (screenshot + numbered tile boxes) so an operator/agent can solve
    it. Returns the pack dict, or None when there is no image challenge
    to switch to. Local, free, no keys — the pack is the handoff, the
    solving itself needs a vision reader (human or agent)."""
    frame = _find_bframe(page)
    if frame is None:
        return None
    try:
        btn = frame.locator("#recaptcha-image-button").first
        if not btn.is_visible(timeout=3000):
            print("[free_solver] no image-challenge button visible.")
            return None
        btn.click(timeout=5000)
        time.sleep(3)
    except Exception as exc:
        print(f"[free_solver] image switch failed: {exc}")
        return None
    pack = save_agent_pack(page, label)
    grid = pack.get("grid") or {}
    print(f"[free_solver] image challenge pack saved: "
          f"{grid.get('count', 0)} tiles "
          f"({grid.get('rows')}x{grid.get('cols')})")
    return pack


def _audio_reload(frame) -> None:
    try:
        frame.locator("#recaptcha-reload-button").first.click(timeout=5000)
    except Exception:
        try:
            frame.locator(".rc-button-reload").first.click(timeout=5000)
        except Exception:
            pass
    time.sleep(1.5)


def _recaptcha_solved(page) -> bool:
    try:
        return bool(page.evaluate(
            "() => { const e = document.querySelector('textarea[name=g-recaptcha-response]');"
            " return !!(e && e.value); }"
        ))
    except Exception:
        return False
