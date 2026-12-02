"""Fingerprint engine: per-identity browser fingerprint injection.

Gives every vault identity its own consistent fingerprint: canvas/WebGL/Audio
noise with a fixed seed, randomized hardware hints, and timezone/locale via CDP.
Same identity => same fingerprint every run (sites see a stable "device").
"""
from __future__ import annotations

import json
import random
from pathlib import Path

WEBGL_VENDORS = [
    ("Intel Inc.", "Intel Iris OpenGL Engine"),
    ("Intel Open Source Technology Center", "Mesa DRI Intel(R) UHD Graphics 620"),
    ("Google Inc. (NVIDIA)", "ANGLE (NVIDIA, NVIDIA GeForce GTX 1650 Direct3D11 vs_5_0 ps_5_0)"),
    ("Google Inc. (AMD)", "ANGLE (AMD, AMD Radeon RX 6600 Direct3D11 vs_5_0 ps_5_0)"),
    ("Apple", "Apple M2"),
]
AUDIO_CODES = [124.04347527774176, 124.0434481630647, 124.08006593585014, 124.08099053016755]
CONCURRENCY = [2, 4, 6, 8, 12, 16]
MEMORY_GB = [2, 4, 8]


def fingerprint_config(seed: int) -> dict:
    """Deterministic fingerprint properties for a seed."""
    r = random.Random(seed)
    vendor, renderer = r.choice(WEBGL_VENDORS)
    return {
        "seed": seed,
        "webgl_vendor": vendor,
        "webgl_renderer": renderer,
        "audio_code": r.choice(AUDIO_CODES),
        "hardware_concurrency": r.choice(CONCURRENCY),
        "device_memory": r.choice(MEMORY_GB),
    }


def inject(page, cfg: dict) -> None:
    """Install fingerprint overrides as init scripts (apply before navigation)."""
    js = """
(cfg) => {
  const r = () => { cfg.seed = (cfg.seed * 1664525 + 1013904223) % 4294967296; return cfg.seed / 4294967296; };

  const origToDataURL = HTMLCanvasElement.prototype.toDataURL;
  const origToBlob = HTMLCanvasElement.prototype.toBlob;
  const origGetImageData = CanvasRenderingContext2D.prototype.getImageData;
  const noise = (ctx, w, h) => {
    try {
      const d = origGetImageData.call(ctx, 0, 0, w, h);
      for (let i = 0; i < d.data.length; i += 4) {
        const n = Math.floor((r() - 0.5) * 2.2);
        d.data[i] = Math.max(0, Math.min(255, d.data[i] + n));
      }
      ctx.putImageData(d, 0, 0);
    } catch (e) {}
  };
  HTMLCanvasElement.prototype.toDataURL = function(...a) {
    try { const c = this.getContext('2d'); if (c) noise(c, this.width, this.height); } catch (e) {}
    return origToDataURL.apply(this, a);
  };
  HTMLCanvasElement.prototype.toBlob = function(cb, ...a) {
    try { const c = this.getContext('2d'); if (c) noise(c, this.width, this.height); } catch (e) {}
    return origToBlob.call(this, cb, ...a);
  };
  CanvasRenderingContext2D.prototype.getImageData = function(x, y, w, h) {
    const d = origGetImageData.call(this, x, y, w, h);
    for (let i = 0; i < d.data.length; i += 4) {
      const n = Math.floor((r() - 0.5) * 1.4);
      d.data[i] = Math.max(0, Math.min(255, d.data[i] + n));
    }
    return d;
  };

  const getParameter = WebGLRenderingContext.prototype.getParameter;
  WebGLRenderingContext.prototype.getParameter = function(p) {
    if (p === 37445) return cfg.webgl_vendor;
    if (p === 37446) return cfg.webgl_renderer;
    return getParameter.call(this, p);
  };
  const getParameter2 = WebGL2RenderingContext.prototype.getParameter;
  WebGL2RenderingContext.prototype.getParameter = function(p) {
    if (p === 37445) return cfg.webgl_vendor;
    if (p === 37446) return cfg.webgl_renderer;
    return getParameter2.call(this, p);
  };

  const channelData = AnalyserNode.prototype.getFloatFrequencyData;
  AnalyserNode.prototype.getFloatFrequencyData = function(arr) {
    channelData.call(this, arr);
    for (let i = 0; i < arr.length; i++) arr[i] += (r() - 0.5) * 0.001;
  };

  Object.defineProperty(navigator, 'hardwareConcurrency', {get: () => cfg.hardware_concurrency});
  Object.defineProperty(navigator, 'deviceMemory', {get: () => cfg.device_memory});
}
"""
    page.add_init_script(
        f"const HC_FP_CFG = {json.dumps(cfg)};\n"
        + js.replace("(cfg) => {", "((cfg) => {").rstrip()
        + "})(HC_FP_CFG);"
    )


def report(page) -> dict:
    """Read the fingerprint the page currently sees."""
    try:
        return page.evaluate("""() => {
            const c = document.createElement('canvas');
            const g = c.getContext('webgl');
            return {
                timezone: Intl.DateTimeFormat().resolvedOptions().timeZone,
                language: navigator.language,
                hardware_concurrency: navigator.hardwareConcurrency,
                device_memory: navigator.deviceMemory,
                webgl_vendor: g ? g.getParameter(37445) : null,
                webgl_renderer: g ? g.getParameter(37446) : null,
            };
        }""")
    except Exception as exc:
        return {"error": str(exc)[:120]}
