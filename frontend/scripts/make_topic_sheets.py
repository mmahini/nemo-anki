"""Printable one-page sheets for Learn topics: A4 PDF + PNG preview.

    python3 frontend/scripts/make_topic_sheets.py [slug ...] [--ui fa,en,...]
    python3 frontend/scripts/make_topic_sheets.py [slug ...] --strings

Prints scripts/sheets/<lang>-<slug>.html in every page language to
public/topics/<lang>/<slug>-sheet.<ui>.pdf and .png. Run it again after
changing a sheet, or a topic whose words or data its sheet uses. Needs Google
Chrome (or set CHROME) and poppler (pdfinfo, pdftoppm). Fails if a sheet runs
over one page or a text isn't translated. --strings adds the texts that are
missing from scripts/sheets/i18n/<slug>.<ui>.json, with an empty translation.
"""
import argparse
import concurrent.futures
import html
import json
import os
import pathlib
import re
import subprocess
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
CHROME = os.environ.get("CHROME", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
UIS = ["fa", "en", "de", "ar", "tr"]


def chrome(src, query, *args):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        return subprocess.run([CHROME, "--headless=new", "--disable-gpu", f"--user-data-dir={profile}",
                               "--allow-file-access-from-files", "--no-pdf-header-footer", "--virtual-time-budget=5000",
                               *args, f"{src.as_uri()}?{query}"],
                              check=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=90).stdout.decode()


def strings(src):
    """Keep the translation files in step with the English texts of a sheet."""
    slug = src.stem.split("-", 1)[1]
    page = chrome(src, "ui=en&strings=1", "--dump-dom")
    want = json.loads(html.unescape(re.search(r"<pre>(.*?)</pre>", page, re.S).group(1)))
    for ui in UIS[2:]:
        path = ROOT / f"scripts/sheets/i18n/{slug}.{ui}.json"
        have = json.loads(path.read_text()) if path.exists() else {}
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps({k: have.get(k, "") for k in want}, ensure_ascii=False, indent=1) + "\n")
        print(path.relative_to(ROOT), sum(not have.get(k) for k in want), "to translate")


def make(src, ui):
    lang, slug = src.stem.split("-", 1)
    out = ROOT / f"public/topics/{lang}/{slug}-sheet.{ui}"
    pdf = f"{out}.pdf"
    chrome(src, f"ui={ui}", f"--print-to-pdf={pdf}")
    info = subprocess.run(["pdfinfo", pdf], check=True, capture_output=True, text=True).stdout
    field = {k: v.strip() for k, _, v in (line.partition(":") for line in info.splitlines())}
    subprocess.run(["pdftoppm", "-png", "-f", "1", "-singlefile", "-scale-to-x", "1000", "-scale-to-y", "1414", pdf, str(out)], check=True)
    if field["Pages"] != "1":
        return f"{out.name}: {field['Pages']} pages, expected 1 ({field.get('Title')})"
    print("wrote", out.relative_to(ROOT), flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("slug", nargs="*")
    ap.add_argument("--ui", default=",".join(UIS))
    ap.add_argument("--strings", action="store_true")
    args = ap.parse_args()
    only = args.slug
    sources = [s for s in sorted((ROOT / "scripts/sheets").glob("*.html")) if not only or s.stem.split("-", 1)[1] in only]
    if args.strings:
        for src in sources:
            strings(src)
        return
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        errors = [e for e in pool.map(lambda a: make(*a), [(s, ui) for s in sources for ui in args.ui.split(",")]) if e]
    if errors:
        raise SystemExit("\n".join(errors))


if __name__ == "__main__":
    main()
