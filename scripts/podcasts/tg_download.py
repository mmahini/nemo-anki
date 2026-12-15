"""Download the @dhochd podcast episodes (audio + transcript PDF) to a local folder.

Local-only: uses the Telethon session in .secrets/. Writes
    <out>/<series>-<audio_msg_id>/{audio.mp3, transcript.pdf, meta.json}
and skips episodes already on disk, so it is safe to re-run for new episodes.

    ~/.venvs/nemo-podcasts/bin/python scripts/podcasts/tg_download.py ~/nemo-podcasts/raw
"""
from __future__ import annotations

import asyncio
import json
import re
import sys
from pathlib import Path

from telethon import TelegramClient
from telethon.tl.types import DocumentAttributeAudio, DocumentAttributeFilename

from tg_login import CHANNEL, SESSION, load_creds

SERIES = {
    "Langsame_Nachrichten": "langsame-nachrichten",
    "Lamgsame_Nachrichten": "langsame-nachrichten",  # typo seen in the channel
    "Grüße_aus_Deutschland": "gruesse-aus-deutschland",
}
LEVEL_RE = re.compile(r"#([ABC][12](?:_[ABC][12])?)\b")


def doc_name(msg) -> str:
    for a in msg.document.attributes:
        if isinstance(a, DocumentAttributeFilename):
            return a.file_name
    return ""


def duration(msg) -> int:
    for a in msg.document.attributes:
        if isinstance(a, DocumentAttributeAudio):
            return int(a.duration)
    return 0


def series_of(text: str) -> str | None:
    for tag, slug in SERIES.items():
        if f"#{tag}" in text:
            return slug
    return None


async def main(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    async with TelegramClient(str(SESSION), *load_creds()) as client:
        msgs = [m async for m in client.iter_messages(CHANNEL, reverse=True)]
        last_audio = None
        for m in msgs:
            if not m.document:
                continue
            if m.document.mime_type == "audio/mpeg":
                last_audio = m
                continue
            text = m.message or ""
            if m.document.mime_type != "application/pdf" or "#Skript" not in text or last_audio is None:
                continue
            audio, pdf = last_audio, m
            last_audio = None
            series = series_of(text) or series_of(audio.message or "")
            level = LEVEL_RE.search(text)
            if not series or not level:
                print(f"skip pdf {pdf.id}: unknown series/level", file=sys.stderr)
                continue
            ep_dir = out / f"{series}-{audio.id}"
            ep_dir.mkdir(exist_ok=True)
            meta = {
                "series": series,
                "level": level.group(1).replace("_", "-"),
                "audio_msg_id": audio.id,
                "pdf_msg_id": pdf.id,
                "published_at": audio.date.isoformat(),
                "audio_filename": doc_name(audio),
                "pdf_filename": doc_name(pdf),
                "duration": duration(audio),
                "audio_size": audio.document.size,
                "pdf_size": pdf.document.size,
            }
            for msg, name, size in ((audio, "audio.mp3", audio.document.size), (pdf, "transcript.pdf", pdf.document.size)):
                dest = ep_dir / name
                if dest.exists() and dest.stat().st_size == size:
                    continue
                await msg.download_media(file=str(dest))
            (ep_dir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2))
            print(f"{ep_dir.name} {meta['level']} ok")


if __name__ == "__main__":
    asyncio.run(main(Path(sys.argv[1]).expanduser()))
