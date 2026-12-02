#!/usr/bin/env python3
"""CLI runner.

Docker:
    python run.py --task tasks/example_task.py

Local machine (real Chrome window):
    python run.py --task tasks/example_task.py --launch

With screen recording (local runs):
    python run.py --task tasks/example_task.py --launch --record

Device profiles (desktop Linux/Windows or mobile):
    python run.py --task tasks/example_task.py --sandbox --device pixel-7
    python run.py --task tasks/example_task.py --sandbox --device desktop-windows

In sandbox mode recording is automatic (CDP screencast -> MP4).
"""
from __future__ import annotations

import argparse
import importlib.util
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

from core.bot import Bot
from core.devices import apply_device, get_device, profile_dir_suffix, verify_device
from core.recorder import Recorder
from core.sandbox import ScreencastRecorder, is_sandbox, start_chrome
from core.stealth_chrome import CDP_URL, launch_local_chrome, open_session


def load_task(path: str):
    task_path = Path(path).resolve()
    spec = importlib.util.spec_from_file_location("task", task_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"could not load task: {path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    if not hasattr(mod, "run"):
        raise AttributeError(f"{path} must define a `run(bot)` function.")
    return mod.run


def main() -> int:
    ap = argparse.ArgumentParser(description="Human-like Chrome automation")
    ap.add_argument("--task", required=True, help="Task file, e.g. tasks/example_task.py")
    ap.add_argument("--url", default="", help="Start URL (task may override it)")
    ap.add_argument("--launch", action="store_true", help="Launch local Chrome first")
    ap.add_argument("--record", action="store_true", help="Local screen recording (automatic in Docker/sandbox)")
    ap.add_argument("--sandbox", action="store_true", help="Sandbox mode: Xvfb + headed Chrome + MP4 recording")
    ap.add_argument("--device", default=os.getenv("DEVICE", ""), help="Device profile: desktop-linux | desktop-windows | pixel-7 | galaxy-s23 | iphone-14")
    ap.add_argument("--cdp", default=CDP_URL, help="CDP endpoint (default env CDP_URL)")
    ap.add_argument("--live", action="store_true", help="Live sharing: unique watch+control link (human takeover pauses the agent)")
    ap.add_argument("--account", default=os.getenv("ACCOUNT", ""), help="Vault identity (python vault.py create <name>)")
    ap.add_argument("--proxy", default="", help="Proxy URL (http/socks5, user:pass@host:port) + auto geo-match")
    args = ap.parse_args()

    device = get_device(args.device or None)
    if args.device:
        os.environ["DEVICE"] = device.name

    recorder = Recorder() if (args.record and not args.sandbox) else None
    sandbox_recorder = None

    if args.sandbox or (is_sandbox() and not args.launch):
        from core.stealth_chrome import wait_for_cdp
        if args.account:
            from core.vault import use
            u = use(args.account)
            os.environ["CHROME_PROFILE"] = u["chrome_profile"]
            print(f"[runner] vault identity: {args.account} (seed {u['fingerprint']['seed']})")
        elif not os.environ.get("CHROME_PROFILE"):
            os.environ["CHROME_PROFILE"] = str(
                (Path("data/chrome-profile") / f"profile-{profile_dir_suffix(device)}").resolve()
            )
        Path(os.environ["CHROME_PROFILE"]).mkdir(parents=True, exist_ok=True)
        if args.proxy:
            os.environ["PROXY_URL"] = args.proxy
        start_chrome(width=device.width, height=device.height, mobile=device.mobile)
        wait_for_cdp()

    run = load_task(args.task)

    if args.launch:
        print("[runner] Launching Chrome (with debug port)...")
        launch_local_chrome(width=device.width, height=device.height)

    with open_session() as (_pw, _chrome, _ctx, page):
        if args.device and device.name != "desktop-linux":
            report = apply_device(_ctx, page, device)
            print(f"[runner] device applied: {device.name}")
        else:
            report = None
        if recorder:
            out = recorder.start()
            print(f"[runner] Recording: {out}")
        # LOCAL FIX: --sandbox must imply recording even off the author's
        # rootfs box, where is_sandbox() is False. Previously recording only
        # started on the rootfs layout, so --sandbox silently recorded nothing.
        if (args.sandbox or is_sandbox()) and os.getenv("SANDBOX_RECORDING", "1") != "0":
            sandbox_recorder = ScreencastRecorder(_ctx, page)
            sandbox_recorder.start()
            print("[runner] CDP screencast recording ON")
        bot = Bot(page, touch=device.touch)
        if args.account and not args.launch:
            from core.fingerprint import inject, report as fp_report
            from core.vault import use
            inject(page, use(args.account)["fingerprint"])
            print("[runner] fingerprint injected for", args.account)
        if args.proxy:
            from core.geo_proxy import apply_geo, geo_of_ip, parse_proxy
            geo = geo_of_ip(parse_proxy(args.proxy)["host"])
            if geo:
                applied = apply_geo(page, geo)
                print(f"[runner] proxy geo-match: {geo.get('country_code')} {geo.get('city')} -> {applied}")
            else:
                print("[runner] proxy geo lookup failed (proxy may be down)")
        if args.live:
            from core.live import start_live_server, wait_for_agent_control
            link = start_live_server()
            bot.control_gate = wait_for_agent_control
            print(f"[runner] LIVE LINK: {link}")
        if report:
            print("[runner] fingerprint:", verify_device(page, device))
        try:
            if args.url:
                bot.goto(args.url)
            run(bot)
            print("[runner] Task complete.")
        except Exception as exc:
            print(f"[runner] FAILED: {exc}")
            try:
                print(f"[runner] Screenshot: {bot.screenshot('failure')}")
            except Exception:
                pass
            return 1
        finally:
            if recorder:
                out = recorder.stop()
                if out:
                    print(f"[runner] Recording saved: {out}")
            if sandbox_recorder:
                out = sandbox_recorder.stop()
                if out:
                    print(f"[runner] MP4 saved: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
