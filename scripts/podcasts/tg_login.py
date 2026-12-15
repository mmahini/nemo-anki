"""One-time Telegram login for the local @dhochd podcast importer.

Run this yourself in a terminal on this Mac. You type the phone number, the
login code and any 2FA password; nothing is echoed back or logged here.

    ~/.venvs/nemo-podcasts/bin/python scripts/podcasts/tg_login.py

Credentials are read from .secrets/telegram.env (TG_API_ID / TG_API_HASH) and the
session is saved to .secrets/telegram_dhochd.session. Both paths are gitignored.
They stay on this Mac: never copy them to Render, CI, GitHub secrets or git.
"""
from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
# NEMO_SECRETS lets a git worktree reuse the main checkout's .secrets/.
SECRETS = Path(os.environ.get("NEMO_SECRETS") or REPO / ".secrets")
ENV_FILE = SECRETS / "telegram.env"
SESSION = SECRETS / "telegram_dhochd"  # Telethon adds ".session"
CHANNEL = "dhochd"


def load_creds() -> tuple[int, str]:
    vals: dict[str, str] = {}
    for line in ENV_FILE.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            vals[k.strip()] = v.strip().strip('"').strip("'")
    try:
        return int(vals["TG_API_ID"]), vals["TG_API_HASH"]
    except (KeyError, ValueError):
        sys.exit(f"{ENV_FILE} must define TG_API_ID and TG_API_HASH")


async def main() -> None:
    from telethon import TelegramClient

    api_id, api_hash = load_creds()
    client = TelegramClient(str(SESSION), api_id, api_hash)
    await client.start()  # prompts for phone, code and 2FA password in this terminal
    os.chmod(f"{SESSION}.session", 0o600)

    me = await client.get_me()
    print(f"Logged in as {me.first_name or 'user'}. Session saved under .secrets/ (gitignored).")

    channel = await client.get_entity(CHANNEL)
    total = (await client.get_messages(channel, limit=0)).total
    print(f"Channel check: '{channel.title}', {total} messages visible.")
    await client.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
