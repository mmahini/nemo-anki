"""Printable one-page sheets for Learn topics: A4 PDF + PNG preview.

    python3 frontend/scripts/make_topic_sheets.py [slug ...]

Prints scripts/sheets/<lang>-<slug>.html in both page languages to
public/topics/<lang>/<slug>-sheet.<ui>.pdf and .png. Run it again after
changing a sheet, or a topic whose words or data its sheet uses. Needs Google
Chrome (or set CHROME) and poppler (pdfinfo, pdftoppm). Fails if a sheet runs
over one page.
"""
import concurrent.futures
import os
import pathlib
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
CHROME = os.environ.get("CHROME", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")


def make(src, ui):
    lang, slug = src.stem.split("-", 1)
    out = ROOT / f"public/topics/{lang}/{slug}-sheet.{ui}"
    pdf = f"{out}.pdf"
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        subprocess.run([CHROME, "--headless=new", "--disable-gpu", f"--user-data-dir={profile}",
                        "--allow-file-access-from-files", "--no-pdf-header-footer", "--virtual-time-budget=5000",
                        f"--print-to-pdf={pdf}", f"{src.as_uri()}?ui={ui}"],
                       check=True, stderr=subprocess.DEVNULL, timeout=90)
    info = subprocess.run(["pdfinfo", pdf], check=True, capture_output=True, text=True).stdout
    field = {k: v.strip() for k, _, v in (line.partition(":") for line in info.splitlines())}
    subprocess.run(["pdftoppm", "-png", "-f", "1", "-singlefile", "-scale-to-x", "1000", "-scale-to-y", "1414", pdf, str(out)], check=True)
    if field["Pages"] != "1":
        return f"{out.name}: {field['Pages']} pages, expected 1 ({field.get('Title')})"
    print("wrote", out.relative_to(ROOT), flush=True)


def main():
    only = sys.argv[1:]
    sources = [s for s in sorted((ROOT / "scripts/sheets").glob("*.html")) if not only or s.stem.split("-", 1)[1] in only]
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        errors = [e for e in pool.map(lambda a: make(*a), [(s, ui) for s in sources for ui in ("fa", "en")]) if e]
    if errors:
        raise SystemExit("\n".join(errors))


if __name__ == "__main__":
    main()
