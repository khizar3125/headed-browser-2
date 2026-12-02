#!/usr/bin/env python3
"""One-time alert setup: python alerts_setup.py <telegram_bot_token>

1. Create a bot with @BotFather on Telegram (free) -> get the token.
2. Send ANY message to your new bot in Telegram.
3. Run this script with the token — it finds your chat id and saves the config.
After that, bot.ask_human() and notify() ping your phone.
"""
import sys
from core.alerts import notify, save_config, telegram_chat_id

if len(sys.argv) < 2:
    print(__doc__)
    sys.exit(1)

token = sys.argv[1].strip()
chat = telegram_chat_id(token)
if not chat:
    print("[setup] could not find a chat - send your bot a message first, then retry.")
    sys.exit(2)
save_config(token=token, chat_id=chat)
print(f"[setup] saved telegram chat id {chat}")
ok = notify("Test alert from headed-chrome - alerts are working!")
print("[setup] test alert:", "sent" if ok else "FAILED")
