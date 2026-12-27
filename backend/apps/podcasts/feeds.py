"""Podcasts in folders: read a public RSS feed and keep its episodes in step.

Only what the feed itself publishes is stored: titles, short descriptions, dates and
links. The audio is played from the publisher's server and never copied.
"""

from __future__ import annotations

import hashlib
import html
import ipaddress
import re
import socket
import time
import uuid
import xml.etree.ElementTree as ET
from datetime import timezone as dt_timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urljoin, urlsplit

import requests
from django.db import transaction
from django.db.models import Max

from .models import Episode, PodcastSeries, PodcastSource

MAX_BYTES = 8 * 1024 * 1024
MAX_SECONDS = 20
MAX_REDIRECTS = 4
MAX_EPISODES = 300  # the newest ones, for feeds that go back years
MAX_FEEDS_PER_FOLDER = 20
ITUNES = "{http://www.itunes.com/dtds/podcast-1.0.dtd}"


class FeedError(Exception):
    """`code` is what the client translates."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _check_public_https(url: str) -> None:
    """The URL comes from a user and our server opens it, so it must not reach
    anything internal: https on the default port, to public addresses only."""
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        raise FeedError("bad_url") from None
    if parts.scheme != "https" or not parts.hostname or parts.username or port not in (None, 443):
        raise FeedError("bad_url")
    try:
        found = socket.getaddrinfo(parts.hostname, 443, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError):
        raise FeedError("unreachable") from None
    if not found or any(not ipaddress.ip_address(a[4][0].split("%")[0]).is_global for a in found):
        raise FeedError("bad_url")


def fetch(url: str) -> bytes:
    deadline = time.monotonic() + MAX_SECONDS
    for _ in range(MAX_REDIRECTS + 1):
        _check_public_https(url)
        try:
            with requests.get(
                url, stream=True, timeout=(5, 10), allow_redirects=False, headers={"User-Agent": "PodcastFeedReader/1.0"}
            ) as r:
                if r.is_redirect:
                    url = urljoin(url, r.headers["Location"])
                    continue
                if r.status_code != 200:
                    raise FeedError("unreachable")
                body = bytearray()
                for chunk in r.iter_content(64 * 1024):
                    body += chunk
                    if len(body) > MAX_BYTES or time.monotonic() > deadline:
                        raise FeedError("too_big")
                return bytes(body)
        except requests.RequestException:
            raise FeedError("unreachable") from None
    raise FeedError("unreachable")


def _https(url: str | None) -> str:
    """A link from the feed, or "" when it isn't one we'd put in front of a user."""
    url = (url or "").strip()
    return url if url.startswith("https://") and len(url) <= 1000 else ""


def _plain(text: str | None, title: str = "") -> str:
    text = html.unescape(re.sub(r"<[^>]+>", " ", text or ""))
    text = re.sub(r"See\s+omnystudio\.com/listener\s+for privacy information\.", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    if title and text.startswith(title):
        text = text[len(title):].lstrip(" –-:")
    return text[:1000]


def _seconds(text: str | None) -> int:
    """itunes:duration is seconds, mm:ss or hh:mm:ss."""
    total = 0
    try:
        for part in (text or "0").strip().split(":"):
            total = total * 60 + int(float(part))
    except (ValueError, OverflowError):
        return 0
    return total if 0 <= total < 2**31 else 0


def _date(text: str | None):
    try:
        d = parsedate_to_datetime(text or "")
    except (TypeError, ValueError):
        return None
    return d if d.tzinfo else d.replace(tzinfo=dt_timezone.utc)


def parse(body: bytes) -> dict:
    if b"<!DOCTYPE" in body[:2000].upper() or b"<!ENTITY" in body.upper():
        raise FeedError("not_a_feed")
    try:
        channel = ET.fromstring(body).find("channel")
    except (ET.ParseError, ValueError, LookupError):
        raise FeedError("not_a_feed") from None
    if channel is None:
        raise FeedError("not_a_feed")
    title = _plain(channel.findtext("title"))[:200] or "Podcast"
    m = re.search(r"\b([ABC][12])\b", title)
    episodes, seen = [], set()
    for item in channel.findall("item"):
        enclosure = item.find("enclosure")
        audio = _https(enclosure.get("url")) if enclosure is not None else ""
        if not audio or not (enclosure.get("type") or "").startswith("audio/"):
            continue
        guid = (item.findtext("guid") or audio).strip()
        if guid in seen:
            continue
        seen.add(guid)
        name = _plain(item.findtext("title"))[:200] or "–"
        episodes.append(
            {
                "guid": guid,
                "title": name,
                "description": _plain(item.findtext("description"), name),
                "published_at": _date(item.findtext("pubDate")),
                "duration_seconds": _seconds(item.findtext(f"{ITUNES}duration")),
                "remote_audio_url": audio,
                "page_url": _https(item.findtext("link")),
            }
        )
    if not episodes:
        raise FeedError("no_audio")
    return {
        "title": title,
        "description": _plain(channel.findtext("description")),
        "publisher": _plain(channel.findtext(f"{ITUNES}author"))[:200],
        "page_url": _https(channel.findtext("link")),
        "level": m[1] if m else "",
        "episodes": episodes,
    }


def _in_order(episodes: list[dict], order: list[str]) -> list[dict]:
    """First lesson first: the known course order, else oldest first."""
    if order:
        place = {guid: i for i, guid in enumerate(order)}
        return sorted(episodes, key=lambda e: place.get(e["guid"], len(place)))
    # Feeds list newest first, so reversing also settles equal dates.
    oldest = sorted(
        reversed(episodes), key=lambda e: e["published_at"].timestamp() if e["published_at"] else 0
    )
    return oldest[-MAX_EPISODES:]


def add_or_refresh(
    folder: PodcastSource, url: str, *, title: str = "", lessons: list | None = None
) -> tuple[PodcastSeries, int, int]:
    """Put the feed's podcast in the folder, or bring it up to date if it's already
    there. Matched on feed URL and episode guid, so repeating it never duplicates
    and listening progress is kept. `lessons` (see PodcastSeries.lessons) is stored,
    so a later refresh keeps the course's order, videos and text links. Returns (podcast, episodes created, updated)."""
    url = url.strip()
    if len(url) > 500:
        raise FeedError("bad_url")
    known = folder.series.filter(feed_url=url).first()
    if known is None and folder.series.count() >= MAX_FEEDS_PER_FOLDER:
        raise FeedError("folder_full")
    data = parse(fetch(url))
    if lessons is None:
        lessons = known.lessons if known else []
    extras = {guid: rest for guid, *rest in lessons}
    episodes = _in_order(data["episodes"], list(extras))
    for e in episodes:
        video, text, *_ = [*extras.get(e["guid"], []), "", ""]
        e["youtube_id"], e["text_url"] = video, _https(text)
    level = data["level"]
    about = {k: data[k] for k in ("description", "publisher", "page_url")} | {"lessons": lessons}

    with transaction.atomic():
        # Serialises two imports into the same folder.
        PodcastSource.objects.select_for_update().get(pk=folder.pk)
        series = folder.series.filter(feed_url=url).first()
        if series is None:
            last = folder.series.aggregate(m=Max("position"))["m"]
            series = PodcastSeries.objects.create(
                source=folder,
                slug=f"p-{uuid.uuid4().hex[:16]}",
                title=title or data["title"],
                feed_url=url,
                position=0 if last is None else last + 1,
                **about,
            )
        else:
            PodcastSeries.objects.filter(pk=series.pk).update(**about)

        existing = {e.key: e for e in series.episodes.defer("transcript", "glossary")}
        new, changed = [], []
        fields = ["number", "level", *(k for k in episodes[0] if k != "guid")]
        for number, item in enumerate(episodes, start=1):
            key = f"feed:{series.pk}:{hashlib.sha1(item['guid'].encode()).hexdigest()}"
            values = {**{k: v for k, v in item.items() if k != "guid"}, "number": number, "level": level}
            ep = existing.get(key)
            if ep is None:
                new.append(Episode(series=series, key=key, **values))
            elif any(getattr(ep, k) != v for k, v in values.items()):
                for k, v in values.items():
                    setattr(ep, k, v)
                changed.append(ep)
        Episode.objects.bulk_create(new, batch_size=200)
        Episode.objects.bulk_update(changed, fields, batch_size=200)
    return series, len(new), len(changed)
