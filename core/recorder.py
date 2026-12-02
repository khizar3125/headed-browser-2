"""Screen recorder: records the X display (Docker/Xvfb) or the local screen with ffmpeg.

In Docker the entrypoint records by itself; this class is for local runs.
Linux: x11grab | Windows: gdigrab | macOS: avfoundation (index from env)
"""
from __future__ import annotations

import os
import subprocess
import time
from pathlib import Path


class Recorder:
    def __init__(self, out_dir: str | Path = "data/recordings", fps: int = 15):
        self.out_dir = Path(out_dir)
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self.fps = fps
        self.proc: subprocess.Popen | None = None
        self.path: Path | None = None

    def _cmd(self, out: Path) -> list[str]:
        if os.name == "nt":
            src = ["-f", "gdigrab", "-framerate", str(self.fps), "-i", "desktop"]
        elif os.uname().sysname == "Darwin":
            idx = os.getenv("AVFOUNDATION_INDEX", "1")
            src = ["-f", "avfoundation", "-framerate", str(self.fps), "-i", idx]
        else:
            # LOCAL FIX: was hardcoded 1920x1080, which is wrong for mobile
            # portrait displays (and small Xvfb screens). Override with
            # RECORD_SIZE, e.g. RECORD_SIZE=412x915.
            # LOCAL FIX (Fix 17): the Xvfb display is :99 (XVFB_DISPLAY),
            # not :0. Previously DISPLAY defaulted to ":0", so a run started
            # without DISPLAY in the environment recorded nothing at all
            # (ffmpeg found no :0 display) and stop() silently returned None.
            display = os.getenv("DISPLAY", f":{os.getenv('XVFB_DISPLAY', '99')}")
            size = os.getenv("RECORD_SIZE", "1920x1080")
            # FIX 16: draw_mouse=1 forces the X pointer into the capture.
            # Without it some ffmpeg builds drop the cursor, and then no
            # amount of human mouse work is visible in the recording.
            # LOCAL FIX (Fix 18): RECORD_DRAW_MOUSE=0 hides the cursor —
            # a phone screen recording has no mouse arrow, and a visible
            # arrow would give away that this is a desktop recording.
            # Default stays 1 so desktop videos keep the Fix 16 behaviour.
            draw_mouse = os.getenv("RECORD_DRAW_MOUSE", "1")
            src = ["-f", "x11grab", "-draw_mouse", draw_mouse, "-framerate",
                   str(self.fps), "-video_size", size, "-i", display]
        return [
            # LOCAL FIX (Fix 17): force even dimensions — libx264/yuv420p
            # rejects odd sizes (e.g. mobile Xvfb 432x975) and ffmpeg then
            # writes a 0-byte file. Same trunc() trick as ScreencastRecorder.
            "ffmpeg", "-y", *src,
            "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2",
            "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
            "-crf", "26", str(out),
        ]

    def start(self) -> Path:
        self.path = self.out_dir / f"session_{time.strftime('%Y%m%d_%H%M%S')}.mp4"
        self.proc = subprocess.Popen(
            self._cmd(self.path), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
        time.sleep(1.0)
        return self.path

    def stop(self) -> Path | None:
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        return self.path if self.path and self.path.exists() else None
