"""Unit test for the FIX 12 audio-download path (no browser needed).

Covers core.free_solver._download_audio:
  1. in-page fetch returns a valid MP3 -> bytes returned.
  2. in-page fetch raises -> `requests` fallback returns MP3 -> bytes returned.
  3. in-page fetch returns non-ok -> `requests` fallback returns MP3.
  4. both paths return HTML garbage (not an MP3) -> None after retries.

Run: .venv/bin/python tasks/test_audio_download.py
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import requests  # noqa: E402
from core.free_solver import _download_audio  # noqa: E402

FAKE_MP3 = b"ID3" + b"\x00" * 600
FAKE_HTML = b"<html><body>error</body></html>" + b" " * 600

# No real sleeps in the test (backoff would only slow it down).
time.sleep = lambda *_a, **_k: None  # noqa: E731


class FakeFrame:
    """Stands in for a Playwright frame; evaluate() returns canned fetch results."""

    def __init__(self, mode: str):
        self.mode = mode

    def evaluate(self, _js, _url):
        if self.mode == "mp3":
            import base64
            return {"ok": True, "status": 200,
                    "b64": base64.b64encode(FAKE_MP3).decode()}
        if self.mode == "raise":
            raise RuntimeError("frame navigated away")
        if self.mode == "http500":
            return {"ok": False, "status": 500}
        if self.mode == "html":
            import base64
            return {"ok": True, "status": 200,
                    "b64": base64.b64encode(FAKE_HTML).decode()}
        raise AssertionError(f"unknown mode {self.mode}")


class FakeResp:
    def __init__(self, body: bytes, status: int = 200):
        self.content = body
        self.status_code = status


def run_case(name: str, frame_mode: str, req_body, expect_mp3: bool) -> bool:
    real_get = requests.get
    if req_body is None:
        requests.get = lambda *a, **k: (_ for _ in ()).throw(
            RuntimeError("requests unreachable"))
    else:
        requests.get = lambda *a, **k: FakeResp(req_body)
    try:
        got = _download_audio(None, FakeFrame(frame_mode),
                              "https://example.test/audio.mp3",
                              round_no=1, tries=2)
    finally:
        requests.get = real_get
    ok = (got == FAKE_MP3) if expect_mp3 else (got is None)
    print(f"[test] {name}: {'PASS' if ok else 'FAIL'} "
          f"(got {'MP3 bytes' if got == FAKE_MP3 else got!r})")
    return ok


def main() -> int:
    results = [
        run_case("1 in-page fetch MP3", "mp3", None, True),
        run_case("2 fetch raises -> requests MP3", "raise", FAKE_MP3, True),
        run_case("3 fetch HTTP 500 -> requests MP3", "http500", FAKE_MP3, True),
        run_case("4 fetch HTML + requests HTML -> None", "html", FAKE_HTML, False),
    ]
    print(f"[test] {sum(results)}/{len(results)} download-path cases PASS")
    return 0 if all(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
