"""List @dhochd messages with media metadata (no downloads). Local-only.

    ~/.venvs/nemo-podcasts/bin/python scripts/podcasts/tg_list.py > out.jsonl
"""
from __future__ import annotations

import asyncio
import json

from telethon import TelegramClient
from telethon.tl.types import DocumentAttributeAudio, DocumentAttributeFilename

from tg_login import CHANNEL, SESSION, load_creds


def describe(msg) -> dict:
    row = {
        "id": msg.id,
        "date": msg.date.isoformat(),
        "grouped_id": msg.grouped_id,
        "text": msg.message or "",
        "kind": None,
    }
    doc = msg.document
    if doc:
        row.update(kind="document", mime=doc.mime_type, size=doc.size)
        for a in doc.attributes:
            if isinstance(a, DocumentAttributeFilename):
                row["filename"] = a.file_name
            if isinstance(a, DocumentAttributeAudio):
                row["duration"] = a.duration
                row["voice"] = bool(a.voice)
                row["title"] = a.title
    elif msg.photo:
        row["kind"] = "photo"
    elif msg.media:
        row["kind"] = type(msg.media).__name__
    return row


async def main() -> None:
    api_id, api_hash = load_creds()
    async with TelegramClient(str(SESSION), api_id, api_hash) as client:
        async for msg in client.iter_messages(CHANNEL, reverse=True):
            print(json.dumps(describe(msg), ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(main())
