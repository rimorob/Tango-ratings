#!/usr/bin/env python3
"""Name tags for competitor-judged Jack & Jill.
Stock: L LIKED 2x4in labels, 10/sheet (ASIN B0BZHH4BM6), Avery 5163/8163 geometry.
Design: pencil-sketch festival logo left, pairing-sheet chip right (navy L / light-green F).
Usage: python3 make_name_tags.py [--leaders 70] [--followers 70] [--out jj-name-tags.pdf]
Print at 100% / Actual Size. Test one sheet on plain paper against label sheet first.
"""
import argparse, os
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
# The faded festival logo behind each number, ready to paste.
BACKGROUND = os.path.join(HERE, "tag-background.png")
DPI = 300
PAGE_W, PAGE_H = int(8.5 * DPI), int(11 * DPI)
LABEL_W, LABEL_H = 4 * DPI, 2 * DPI
MARGIN_X, MARGIN_Y, GAP_X = int(0.1875 * DPI), int(0.5 * DPI), int(0.125 * DPI)
NAVY, GREEN_BG, GREEN_TX = (27, 42, 107), (223, 240, 226), (20, 83, 45)

def font(size, bold=True):
    names = ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold
             else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
             "/System/Library/Fonts/Helvetica.ttc"]
    for n in names:
        if os.path.exists(n):
            return ImageFont.truetype(n, size)
    return ImageFont.load_default()

def label(role, number, background):
    im = background.copy()
    d = ImageDraw.Draw(im)
    text = f"{'L' if role == 'leader' else 'F'} {number}"
    f = font(int(1.15 * DPI) if number < 10 else int(0.95 * DPI))
    fg = NAVY if role == "leader" else GREEN_TX
    d.text((LABEL_W * 0.68, LABEL_H / 2), text, font=f, fill=fg, anchor="mm")
    return im

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--leaders", type=int, default=70)
    ap.add_argument("--followers", type=int, default=70)
    ap.add_argument("--out", default=os.path.join(HERE, "jj-name-tags.pdf"))
    a = ap.parse_args()
    background = Image.open(BACKGROUND).convert("RGB")
    tags = [("leader", n) for n in range(1, a.leaders + 1)] + \
           [("follower", n) for n in range(1, a.followers + 1)]
    pages = []
    for s in range(0, len(tags), 10):
        page = Image.new("RGB", (PAGE_W, PAGE_H), "white")
        for idx, (role, n) in enumerate(tags[s:s + 10]):
            col, row = idx % 2, idx // 2
            x = MARGIN_X + col * (LABEL_W + GAP_X)
            y = MARGIN_Y + row * LABEL_H
            page.paste(label(role, n, background), (x, y))
        pages.append(page)
    pages[0].save(a.out, save_all=True, append_images=pages[1:], resolution=DPI)
    print(f"{len(tags)} tags ({a.leaders} L + {a.followers} F), {len(pages)} sheets -> {a.out}")

if __name__ == "__main__":
    main()
