"""Fill in a course file's links to the publisher's own lesson texts (Deutsche Welle).

DW shows a lesson's script at the lesson's address plus "/lm". Only that address is
kept, never the text, which is DW's.

This never opens learngerman.dw.com. Its robots.txt forbids automated collection
without written permission, so a person saves the course overview page from their own
browser (e.g. https://learngerman.dw.com/en/nicos-weg/c-36519789 for A1) and this reads
the lesson links in that file. Lessons are matched by the name in their address, which
the podcast feed also carries. The links follow DW's pattern but are not tested: open a
few by hand.

    python3 scripts/podcasts/course_text_links.py course.json --out new.json \\
        --page "Nicos Weg A1=~/Downloads/a1.html" --page "Nicos Weg A2=~/Downloads/a2.html"

Each lesson becomes [guid, YouTube id, text link]. Safe to run again: a lesson that
already has a third value keeps it, so set it to "" by hand for one that turns out to
have no script. Then import the new file with `import_podcast_course`.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

SITE = "https://learngerman.dw.com"


def name_in(address: str) -> str:
    """"/de/nehmen-sie-…/l-123?x=y" → "nehmen-sie"."""
    parts = unquote(urlsplit(address).path).split("/")
    return parts[2].strip("-… ").lower() if len(parts) > 3 else ""


def lesson_links(page: str) -> dict[str, str]:
    """Lesson name → link to its text, from a saved course page."""
    found: dict[str, set[str]] = {}
    pattern = rf'href="(?:{re.escape(SITE)})?(/[a-z]{{2}}/[^"/]+/l-\d+)(?:/lm)?"'
    for path in re.findall(pattern, page):
        path = unquote(html.unescape(path))
        found.setdefault(name_in(path), set()).add(f"{SITE}{quote(path)}/lm")
    # A name used by two lessons can't be matched safely.
    return {name: links.pop() for name, links in found.items() if name and len(links) == 1}


def feed_lessons(body: bytes) -> dict[str, tuple[str, str]]:
    """guid → (lesson name, title)."""
    return {
        (i.findtext("guid") or "").strip(): (name_in(i.findtext("link") or ""), i.findtext("title") or "")
        for i in ET.fromstring(body).iter("item")
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("course")
    ap.add_argument("--out", required=True)
    ap.add_argument("--page", action="append", default=[], metavar="PODCAST=FILE")
    args = ap.parse_args()

    course = json.loads(Path(args.course).expanduser().read_text())
    pages = dict(p.split("=", 1) for p in args.page)
    if unknown := set(pages) - {p["title"] for p in course["podcasts"]}:
        ap.error(f"not in the course: {', '.join(sorted(unknown))}")

    for podcast in course["podcasts"]:
        page = pages.get(podcast["title"])
        links = lesson_links(Path(page).expanduser().read_text()) if page else {}
        request = urllib.request.Request(podcast["url"], headers={"User-Agent": "PodcastFeedReader/1.0"})
        with urllib.request.urlopen(request, timeout=30) as r:
            feed = feed_lessons(r.read())
        missing = []
        for i, lesson in enumerate(podcast["lessons"]):
            name, title = feed.get(lesson[0], ("", lesson[0]))
            if len(lesson) < 3 and name in links:
                podcast["lessons"][i] = lesson = [*lesson, links[name]]
            if len(lesson) < 3 or not lesson[2]:
                missing.append(title)
        total = len(podcast["lessons"])
        print(f"{podcast['title']}: {total - len(missing)} of {total} linked" + ("" if page else " (no page given)"))
        if missing:
            print("  without a link: " + ", ".join(missing))

    Path(args.out).expanduser().write_text(json.dumps(course, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
