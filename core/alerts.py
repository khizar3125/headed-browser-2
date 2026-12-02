"""Human alerts: notify the operator's phone when the agent needs help or a task ends.

Telegram (free, no service keys): create a bot with @BotFather, send it any message,
then run `python alerts_setup.py <bot_token>` — the script fetches your chat_id
and saves data/alerts_config.json. From then on ask_human() and notify() ping your phone.

Also supports a generic webhook (data/alerts_config.json -> "webhook" URL).
No third-party SDKs — plain urllib, fail-open (never breaks a task).
"""
from __future__ import annotations

import json
import os
import urllib.request
from pathlib import Path

CONFIG = Path("data/alerts_config.json")


def _cfg() -> dict:
    cfg = {}
    try:
        if CONFIG.exists():
            cfg = json.loads(CONFIG.read_text())
    except Exception:
        cfg = {}
    cfg.setdefault("telegram_token", os.getenv("TELEGRAM_BOT_TOKEN", ""))
    cfg.setdefault("telegram_chat_id", os.getenv("TELEGRAM_CHAT_ID", ""))
    cfg.setdefault("webhook", os.getenv("ALERT_WEBHOOK", ""))
    return cfg


def telegram_chat_id(token: str) -> str | None:
    """Reads the latest chat that messaged the bot (send it any message first)."""
    try:
        raw = urllib.request.urlopen(
            f"https://api.telegram.org/bot{token}/getUpdates", timeout=10).read()
        updates = json.loads(raw).get("result", [])
        for u in reversed(updates):
            msg = u.get("message") or u.get("channel_post")
            if msg and msg.get("chat", {}).get("id"):
                return str(msg["chat"]["id"])
    except Exception:
        pass
    return None


def save_config(token: str = "", chat_id: str = "", webhook: str = "") -> Path:
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    cfg = {}
    if CONFIG.exists():
        cfg = json.loads(CONFIG.read_text())
    if token:
        cfg["telegram_token"] = token
    if chat_id:
        cfg["telegram_chat_id"] = chat_id
    if webhook:
        cfg["webhook"] = webhook
    CONFIG.write_text(json.dumps(cfg, indent=1))
    return CONFIG


def notify(text: str, link: str = "") -> bool:
    """Push a notification; returns True if any channel accepted it."""
    cfg = _cfg()
    full = f"{text}" + (f"\n{link}" if link else "")
    ok = False
    token, chat = cfg.get("telegram_token", ""), cfg.get("telegram_chat_id", "")
    if token and chat:
        try:
            url = f"https://api.telegram.org/bot{token}/sendMessage"
            body = json.dumps({"chat_id": chat, "text": full[:4000]}).encode()
            req = urllib.request.Request(url, data=body,
                                         headers={"Content-Type": "application/json"})
            urllib.request.urlopen(req, timeout=8)
            ok = True
            print("[alerts] telegram sent")
        except Exception as exc:
            print(f"[alerts] telegram failed: {str(exc)[:80]}")
    hook = cfg.get("webhook", "")
    if hook:
        try:
            req = urllib.request.Request(hook, data=json.dumps({"text": full}).encode(),
                                         headers={"Content-Type": "application/json"})
            urllib.request.urlopen(req, timeout=8)
            ok = True
            print("[alerts] webhook sent")
        except Exception as exc:
            print(f"[alerts] webhook failed: {str(exc)[:80]}")
    if not ok:
        print("[alerts] no channel configured (python alerts_setup.py <bot_token>)")
    return ok
