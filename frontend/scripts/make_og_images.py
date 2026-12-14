"""Share-preview (Open Graph) images, 1200x630 PNG, for the landing and for
every Learn topic. Run after adding a topic (see docs/LEARN_TOPICS.md):

    python3 frontend/scripts/make_og_images.py

Reads slugs and English titles from frontend/src/lib/topics.ts and writes
frontend/public/og/nemo-anki.png and public/og/topics/<lang>-<slug>.png.
English only on purpose: Persian text needs shaping that Pillow doesn't do.
Needs Pillow and a bold sans font (macOS paths below; pass --font otherwise).
"""
import argparse
import pathlib
import re

from PIL import Image, ImageDraw, ImageFont

ROOT = pathlib.Path(__file__).resolve().parents[1]
W, H = 1200, 630
INK, MUTED, BRAND, BG = (28, 34, 48), (91, 100, 120), (76, 110, 245), (246, 247, 251)
DER, DIE, DAS = (47, 111, 237), (226, 59, 84), (31, 157, 87)
FONTS = ["/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/Library/Fonts/Arial Bold.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]
LANG = {"de": "German", "en": "English"}


def font(path, size):
    return ImageFont.truetype(path, size)


def wrap(draw, text, f, width):
    words, lines, line = text.split(), [], ""
    for w in words:
        trial = (line + " " + w).strip()
        if draw.textlength(trial, font=f) <= width:
            line = trial
        else:
            lines.append(line)
            line = w
    lines.append(line)
    return lines


def card(path, kicker, title, sub, fontpath):
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((40, 40, W - 40, H - 40), radius=36, fill=(255, 255, 255), outline=(225, 228, 238), width=2)
    for i, c in enumerate((DER, DIE, DAS)):  # the der/die/das bar
        d.rounded_rectangle((90 + i * 64, 96, 90 + i * 64 + 52, 108), radius=6, fill=c)
    d.text((90, 140), kicker.upper(), font=font(fontpath, 30), fill=BRAND)
    size = 76
    while size > 44:
        f = font(fontpath, size)
        lines = wrap(d, title, f, W - 180)
        if len(lines) <= 3:
            break
        size -= 6
    y = 196
    for line in lines:
        d.text((90, y), line, font=f, fill=INK)
        y += int(size * 1.18)
    d.text((90, H - 132), sub, font=font(fontpath, 30), fill=MUTED)
    d.text((W - 90, H - 132), "anki.nemowise.com", font=font(fontpath, 30), fill=BRAND, anchor="ra")
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, optimize=True)
    print("wrote", path.relative_to(ROOT))


def topics():
    src = (ROOT / "src/lib/topics.ts").read_text()
    for block in re.findall(r'\{\s*slug:\s*".*?summary:', src, re.S):
        slug = re.search(r'slug:\s*"([^"]+)"', block).group(1)
        lang = re.search(r'language:\s*"([^"]+)"', block).group(1)
        level = re.search(r'level:\s*"([^"]+)"', block).group(1)
        title = re.search(r'title:\s*\{\s*en:\s*"([^"]+)"', block).group(1)
        yield slug, lang, level, title


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--font", default=next((f for f in FONTS if pathlib.Path(f).exists()), None))
    fp = ap.parse_args().font
    if not fp:
        raise SystemExit("No bold font found; pass --font /path/to/Bold.ttf")
    card(ROOT / "public/og/nemo-anki.png", "Nemo Anki", "Learn words that stick",
         "Spaced repetition · books · grammar", fp)
    for slug, lang, level, title in topics():
        card(ROOT / f"public/og/topics/{lang}-{slug}.png", f"{LANG.get(lang, lang)} grammar · Nemo Anki",
             title, f"Free interactive topic · {level}", fp)


if __name__ == "__main__":
    main()
