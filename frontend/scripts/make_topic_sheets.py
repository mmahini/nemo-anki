"""Printable one-page sheets for Learn topics: A4 PDF + PNG preview.

    python3 frontend/scripts/make_topic_sheets.py

Prints every scripts/sheets/<lang>-<slug>.html in both page languages to
public/topics/<lang>/<slug>-sheet.<ui>.pdf and .png. Run it again after
changing a sheet or the topic script it uses. Needs Google Chrome (or set
CHROME) and pdftoppm (poppler). Fails if a sheet runs over one page.
"""
import os
import pathlib
import subprocess
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
CHROME = os.environ.get("CHROME", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")


def main():
    for src in sorted((ROOT / "scripts/sheets").glob("*.html")):
        lang, slug = src.stem.split("-", 1)
        for ui in ("fa", "en"):
            out = ROOT / f"public/topics/{lang}/{slug}-sheet.{ui}"
            pdf = f"{out}.pdf"
            with tempfile.TemporaryDirectory() as profile:
                subprocess.run([CHROME, "--headless=new", "--disable-gpu", f"--user-data-dir={profile}",
                                "--allow-file-access-from-files", "--no-pdf-header-footer", "--virtual-time-budget=5000",
                                f"--print-to-pdf={pdf}", f"{src.as_uri()}?ui={ui}"],
                               check=True, stderr=subprocess.DEVNULL, timeout=90)
            info = subprocess.run(["pdfinfo", pdf], check=True, capture_output=True, text=True).stdout
            pages = next(line.split()[1] for line in info.splitlines() if line.startswith("Pages"))
            if pages != "1":
                raise SystemExit(f"{pdf}: {pages} pages, expected 1")
            subprocess.run(["pdftoppm", "-png", "-singlefile", "-scale-to-x", "1000", "-scale-to-y", "1414", pdf, str(out)], check=True)
            print("wrote", out.relative_to(ROOT))


if __name__ == "__main__":
    main()
