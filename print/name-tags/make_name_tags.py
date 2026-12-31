#!/usr/bin/env python3
"""Name tags for competitor-judged Jack & Jill.
Stock: L LIKED 2x4in labels, 10/sheet (ASIN B0BZHH4BM6), Avery 5163/8163 geometry.
Design: pencil-sketch festival logo left, pairing-sheet chip right (navy L / light-green F).
Usage: python3 make_name_tags.py [--leaders 50] [--followers 50] [--out jj-name-tags.pdf]
Print at 100% / Actual Size. Test one sheet on plain paper against label sheet first.
"""
import argparse, os
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

HERE = os.path.dirname(os.path.abspath(__file__))
LOGO = os.path.join(HERE, "..", "jj-score-cards", ".src", "media", "sdtf-logo.png")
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

def pencil_sketch(path, width):
    """Graphite version of the logo. Source is only 200px and its text is a
    light color gradient, so a classic dodge sketch washes the lettering out;
    darkness from saturation+ luminance keeps bridge and text legible."""
    import numpy as np
    im = Image.open(path).convert("RGBA")
    bg = Image.new("RGBA", im.size, "white")
    im = Image.alpha_composite(bg, im).convert("RGB")
    arr = np.asarray(im).astype(float)
    sat = arr.max(2) - arr.min(2)
    dark = np.clip(255 - (sat * 2.2 + (255 - arr.mean(2)) * 0.9), 0, 255)
    graphite = (255 - (255 - dark) * 0.78).astype("uint8")  # pencil gray, not black
    out = Image.fromarray(graphite).convert("RGB")
    h = int(out.height * width / out.width)
    return out.resize((width, h), Image.LANCZOS)

def label(role, number, logo):
    # very light full-label pencil sketch background, solid number over it, no chip/circle
    im = Image.new("RGB", (LABEL_W, LABEL_H), "white")
    # logo fitted inside the label, as large as fits, centered
    scale = min(LABEL_W / logo.width, LABEL_H / logo.height)
    bg = logo.resize((int(logo.width * scale), int(logo.height * scale)), Image.LANCZOS)
    # fade sketch to ~16% strength
    import numpy as np
    arr = np.asarray(bg).astype(float)
    arr = 255 - (255 - arr) * 0.16
    bg = Image.fromarray(arr.astype("uint8"))
    im.paste(bg, (int(0.15 * DPI), (LABEL_H - bg.height) // 2))
    d = ImageDraw.Draw(im)
    text = f"{'L' if role == 'leader' else 'F'} {number}"
    f = font(int(1.15 * DPI) if number < 10 else int(0.95 * DPI))
    fg = NAVY if role == "leader" else GREEN_TX
    d.text((LABEL_W * 0.68, LABEL_H / 2), text, font=f, fill=fg, anchor="mm")
    return im

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--leaders", type=int, default=50)
    ap.add_argument("--followers", type=int, default=50)
    ap.add_argument("--out", default=os.path.join(HERE, "jj-name-tags.pdf"))
    a = ap.parse_args()
    logo = pencil_sketch(LOGO, int(4 * DPI))
    tags = [("leader", n) for n in range(1, a.leaders + 1)] + \
           [("follower", n) for n in range(1, a.followers + 1)]
    pages = []
    for s in range(0, len(tags), 10):
        page = Image.new("RGB", (PAGE_W, PAGE_H), "white")
        for idx, (role, n) in enumerate(tags[s:s + 10]):
            col, row = idx % 2, idx // 2
            x = MARGIN_X + col * (LABEL_W + GAP_X)
            y = MARGIN_Y + row * LABEL_H
            page.paste(label(role, n, logo), (x, y))
        pages.append(page)
    pages[0].save(a.out, save_all=True, append_images=pages[1:], resolution=DPI)
    print(f"{len(tags)} tags ({a.leaders} L + {a.followers} F), {len(pages)} sheets -> {a.out}")

if __name__ == "__main__":
    main()
