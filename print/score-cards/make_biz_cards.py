#!/usr/bin/env python3
"""Universal mark-the-line score cards on Avery 8371/28371 business-card stock.
2x3.5in cards, 10 per letter sheet (2 cols x 5 rows), black + grey dotted axis.
Usage: make_biz_cards.py [--sheets N] [--out path]"""
import argparse
import os
from PIL import Image, ImageDraw, ImageFont

S = 300  # dpi
SCALE_LEFT, SCALE_RIGHT = 0.68, 3.10   # inches from the card's left edge
def font(sz, bold=False):
    b = '-Bold' if bold else ''
    for p in (f'/usr/share/fonts/truetype/dejavu/DejaVuSans{b}.ttf',
              f'/System/Library/Fonts/Supplemental/Arial{" Bold" if bold else ""}.ttf'):
        if os.path.exists(p):
            return ImageFont.truetype(p, int(sz * S / 72))
    raise SystemExit('No usable font found')

def draw_card(d, x0, y0):
    # x0,y0 = card top-left in px; card 3.5 x 2 in. No border, all black.
    def X(inch): return x0 + inch * S
    def Y(inch): return y0 + inch * S
    def boxes(x, y, n, bs=0.26, gap=0.05):
        for i in range(n):
            d.rectangle([X(x + i*(bs+gap)), Y(y), X(x + i*(bs+gap) + bs), Y(y + bs)], outline='black', width=4)
    d.text((X(0.12), Y(0.10)), 'My role:', fill='black', font=font(9, True))
    d.text((X(0.95), Y(0.10)), 'Leader / Follower', fill='black', font=font(10, True))
    d.text((X(2.55), Y(0.12)), '(circle one)', fill='black', font=font(8))
    d.text((X(0.12), Y(0.50)), 'My number', fill='black', font=font(9))
    boxes(0.95, 0.46, 2)
    d.text((X(1.80), Y(0.50)), 'Scoring for', fill='black', font=font(9))
    boxes(2.62, 0.46, 2)
    axes = [('Musicality', 'timing, phrasing, pauses'),
            ('Technique', 'balance, walk, embrace, clarity'),
            ('Teamwork', 'listening, comfort, recovery')]
    # No numbers anywhere on the scale: a printed number gets circled, and circling
    # cannot say 9.4, or anything past the ends. Scale is 1 to 10.
    d.text((X(0.12), Y(0.76)), 'Draw one upright line  |  anywhere on each scale. Middle = average.',
           fill='black', font=font(7.5, True))
    for i, (lab, defn) in enumerate(axes):
        yy = 0.90 + i * 0.33
        d.text((X(0.12), Y(yy)), lab, fill='black', font=font(9, True))
        d.text((X(1.05), Y(yy + 0.01)), defn, fill='black', font=font(7.5))
        lx0, lx1, ly = SCALE_LEFT, SCALE_RIGHT, yy + 0.22
        d.line([X(lx0), Y(ly), X(lx1), Y(ly)], fill=(90, 90, 90), width=4)
        for t in (0, 1):                      # solid end stops: 1 and 10
            tx = lx0 + (lx1 - lx0) * t
            d.line([X(tx), Y(ly - 0.07), X(tx), Y(ly + 0.07)], fill='black', width=6)
        # faint unnumbered ticks, one per point, so the operator can read a mark
        for t in range(1, 9):
            tx = lx0 + (lx1 - lx0) * t / 9
            d.line([X(tx), Y(ly), X(tx), Y(ly + 0.058)], fill=(100, 100, 100), width=4)
        for t in range(9):                    # shorter, lighter ticks at the halves
            tx = lx0 + (lx1 - lx0) * (t + 0.5) / 9
            d.line([X(tx), Y(ly), X(tx), Y(ly + 0.033)], fill=(125, 125, 125), width=3)
        mid = (lx0 + lx1) / 2                 # the one mark above the line: average
        d.line([X(mid), Y(ly - 0.045), X(mid), Y(ly)], fill=(110, 110, 110), width=4)
        w = d.textlength('beginner', font=font(7))
        d.text((X(lx0 - 0.07) - w, Y(ly - 0.055)), 'beginner', fill='black', font=font(7))
        d.text((X(lx1 + 0.07), Y(ly - 0.055)), 'pro', fill='black', font=font(7))

def draw_back(d, x0, y0):
    def X(inch): return x0 + inch * S
    def Y(inch): return y0 + inch * S
    def text(x, y, t, size=8, bold=False):
        d.text((X(x), Y(y)), t, fill='black', font=font(size, bold))
    def scale(x, y, w=0.80):
        d.line([X(x), Y(y), X(x + w), Y(y)], fill=(90, 90, 90), width=4)
        for tx in (x, x + w):
            d.line([X(tx), Y(y - 0.07), X(tx), Y(y + 0.07)], fill='black', width=6)
    def stroke(*p, width=7):
        d.line([c for x, y in zip(p[::2], p[1::2]) for c in (X(x), Y(y))], fill='black', width=width)

    text(0.14, 0.09, 'How to mark your card', 11, True)
    text(0.14, 0.32, 'One upright line on each scale, anywhere you like.', 7.5)

    # a large example, with the mark plainly BETWEEN two ticks
    lx0, lx1, ly = 0.25, 3.25, 0.78
    scale(lx0, ly, lx1 - lx0)
    step = (lx1 - lx0) / 9
    for t in range(1, 18):
        tx = lx0 + step * t / 2
        stroke(tx, ly, tx, ly + (0.058 if t % 2 == 0 else 0.033), width=3)
    mark = lx0 + step * 6.75              # a quarter of the way past a half tick
    stroke(mark, ly - 0.15, mark, ly + 0.13, width=9)
    label = 'YES: between ticks is fine'
    w = d.textlength(label, font=font(8, True)) / S
    text(mark - w / 2, 0.49, label, 8, True)

    for x, label in ((0.25, 'NO circles'), (1.95, 'NO two lines')):
        text(x, 1.01, label, 8, True)
        scale(x + 0.22, 1.28, 0.80)
    d.ellipse([X(0.25 + 0.68), Y(1.18), X(0.25 + 0.90), Y(1.38)], outline='black', width=6)
    for x in (1.95 + 0.50, 1.95 + 0.74):
        stroke(x, 1.18, x, 1.38)

    text(0.14, 1.47, 'Changed your mind? Scribble out the line and draw a new one.', 7.5)
    text(0.14, 1.63, 'On the front: circle Leader or Follower, write both numbers.', 7.5)
    text(0.14, 1.79, 'One card per dance. Hand it in right away.', 7.5)

def sheet(draw=None):
    im = Image.new('RGB', (int(8.5*S), int(11*S)), 'white')
    d = ImageDraw.Draw(im)
    for r in range(5):
        for c in range(2):
            (draw or draw_card)(d, (0.75 + c*3.5) * S, (0.5 + r*2) * S)
    return im

if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--sheets', type=int, default=20)
    ap.add_argument('--out', default='jj-score-cards-biz-print.pdf')
    a = ap.parse_args()
    front, back = sheet(), sheet(draw_back)
    pages = [front, back] * a.sheets          # print two-sided, flip on the long edge
    pages[0].save(a.out, save_all=True, append_images=pages[1:], resolution=S)
    front.save('preview-biz-sheet.png')
    back.save('preview-biz-sheet-back.png')
    print(f'{a.out}: {a.sheets} two-sided sheets, {a.sheets*10} cards')
