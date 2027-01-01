"""Keep the Render routes for the public Learn pages in step with the topic
catalogue. CI runs it on every push to main that touches the topics
(.github/workflows/learn-routes.yml); by hand:

    RENDER_API_KEY=... python3 frontend/scripts/sync_render_routes.py [--dry-run] [--wait-live]

--wait-live first waits until each new rule's target page is deployed, so a
new address never points at a file that isn't there yet.

Why one exact rule per page: the build writes each page as
dist/learn/<path>/index.html, but Render only finds that file when the address
ends in "/". The shared, canonical addresses have no trailing slash, so each
gets an exact rewrite to its file. A rewrite with placeholders can't be used:
when its target is missing, Render answers 200 with an empty body. Everything
else under /learn falls to the /learn/* rule and gets the not-found page.
"""
import argparse
import json
import os
import pathlib
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
SITE = os.environ.get("SITE_URL", "https://anki.nemowise.com").rstrip("/")
SERVICE = os.environ.get("RENDER_FRONTEND_SERVICE", "srv-d9ksj0taeets73a4haog")
API = f"https://api.render.com/v1/services/{SERVICE}/routes"


def wanted():
    src = (ROOT / "src/lib/topics.ts").read_text()
    topics = [(re.search(r'language:\s*"([^"]+)"', b).group(1), re.search(r'slug:\s*"([^"]+)"', b).group(1))
              for b in re.findall(r'\{\s*slug:\s*".*?summary:', src, re.S)]
    # Page languages: every interface language. Persian has no suffix.
    uis = re.findall(r'\{ code: "([a-z]{2})"', (ROOT / "src/i18n/languages.ts").read_text())
    if "fa" not in uis or "en" not in uis:
        sys.exit("Can't read the languages from src/i18n/languages.ts. Nothing changed.")
    suffixes = [""] + ["/" + ui for ui in uis if ui != "fa"]
    pages = [f"/learn/{lang}" for lang in dict.fromkeys(l for l, _ in topics)]
    pages += [f"/learn/{lang}/{slug}" for lang, slug in topics]
    paths = [p + s for p in pages for s in suffixes]
    rules = [("redirect", "/learn", "/learn/de")]
    rules += [("rewrite", p, p + "/index.html") for p in paths]
    rules.append(("rewrite", "/learn/*", "/learn/404.html"))
    return rules


def call(method, url, body=None):
    req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body else None, headers={
        "Authorization": "Bearer " + os.environ["RENDER_API_KEY"], "Content-Type": "application/json"})
    with urllib.request.urlopen(req) as r:
        data = r.read()
        return json.loads(data) if data else None


def list_routes():
    """Every route, in order. Render returns 20 per page unless told otherwise,
    and the last ones (/learn/*, /*) are the ones this script depends on."""
    rows, page = [], call("GET", API + "?limit=100")
    while page:
        rows += page
        if len(page) < 100:
            break
        page = call("GET", API + "?limit=100&cursor=" + urllib.parse.quote(page[-1]["cursor"]))
    routes = sorted((r["route"] for r in rows), key=lambda r: r["priority"])
    if not any(r["source"] == "/*" for r in routes):
        sys.exit("No /* route in the list, so it looks incomplete. Nothing changed.")
    return routes


def is_live(dest):
    try:
        with urllib.request.urlopen(SITE + dest, timeout=20) as r:
            return r.status == 200 and len(r.read()) > 0
    except (urllib.error.URLError, TimeoutError):
        return False


def wait_live(dests, minutes=20):
    pending = set(dests)
    deadline = time.time() + minutes * 60
    while pending:
        pending = {d for d in pending if not is_live(d)}
        if not pending:
            return
        if time.time() > deadline:
            sys.exit("Not deployed after %d min: %s" % (minutes, ", ".join(sorted(pending))))
        print("waiting for deploy:", ", ".join(sorted(pending)), flush=True)
        time.sleep(30)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--wait-live", action="store_true")
    args = ap.parse_args()
    dry = args.dry_run
    current = list_routes()
    have = {(r["type"], r["source"], r["destination"]): r for r in current if r["source"].startswith("/learn")}
    want = wanted()
    if args.wait_live:
        wait_live([d for t, s, d in want if t == "rewrite" and d.endswith("/index.html") and (t, s, d) not in have])
    # Add missing rules at the top, in reverse, so they land in order before /* .
    for rule in reversed(want):
        if rule not in have:
            print("add", *rule)
            if not dry:
                call("POST", API, {"type": rule[0], "source": rule[1], "destination": rule[2],
                                   # the catch-all goes near the end, never in front of the pages
                                   "priority": len(current) - 1 if rule[1] == "/learn/*" else 0})
    for rule, r in have.items():
        if rule not in want:
            print("delete", *rule)
            if not dry:
                call("DELETE", f"{API}/{r['id']}")
    if dry:
        return  # the order can only be checked once the rules exist
    # The catch-alls must come after the exact rules and /* last of all.
    routes = list_routes()
    order = [r["source"] for r in routes]
    if order[-1] != "/*" or order.index("/learn/*") < max(i for i, s in enumerate(order) if s.startswith("/learn/") and s != "/learn/*"):
        r = next(r for r in routes if r["source"] == "/learn/*")
        print("move /learn/* after the exact rules")
        call("DELETE", f"{API}/{r['id']}")
        call("POST", API, {"type": "rewrite", "source": "/learn/*", "destination": "/learn/404.html",
                           "priority": order.index("/*") - 1})
    for r in list_routes():
        print(r["priority"], r["type"], r["source"], "->", r["destination"])


if __name__ == "__main__":
    main()
