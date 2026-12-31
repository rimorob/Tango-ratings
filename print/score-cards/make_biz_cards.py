#!/usr/bin/env python3
"""Universal mark-the-line score cards on Avery 8371/28371 business-card stock.
2x3.5in cards, 10 per letter sheet (2 cols x 5 rows), black + grey dotted axis.
Usage: make_biz_cards.py [--sheets N] [--out path]"""
import argparse
from PIL import Image, ImageDraw, ImageFont

S = 300  # dpi
def font(sz, bold=False):
    p = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf' if bold else '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
    return ImageFont.truetype(p, int(sz * S / 72))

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
    for i, (lab, defn) in enumerate(axes):
        yy = 0.76 + i * 0.40
        d.text((X(0.12), Y(yy)), lab, fill='black', font=font(9, True))
        d.text((X(1.05), Y(yy + 0.01)), defn, fill='black', font=font(7.5))
        lx0, lx1, ly = 0.35, 3.35, yy + 0.24
        # dotted light axis, anchor words printed on the axis itself
        x = lx0
        while x < lx1:
            d.line([X(x), Y(ly), X(min(x + 0.045, lx1)), Y(ly)], fill=(170,170,170), width=3)
            x += 0.09
        for t in range(11):
            tx = lx0 + (lx1 - lx0) * t / 10
            h = 0.09 if t % 5 == 0 else 0.055
            d.line([X(tx), Y(ly - h/2), X(tx), Y(ly + h/2)], fill='black', width=3)
            num = str(t)
            w = d.textlength(num, font=font(6.5))
            d.text((X(tx) - w/2, Y(ly + 0.055)), num, fill='black', font=font(6.5))
        for t, txt in [(0, 'beginner'), (5, 'average'), (10, 'pro')]:
            tx = lx0 + (lx1 - lx0) * t / 10
            w = d.textlength(txt, font=font(6.5))
            d.rectangle([X(tx) - w/2 - 4, Y(ly) - 0.055*S, X(tx) + w/2 + 4, Y(ly) + 0.055*S], fill='white')
            d.text((X(tx) - w/2, Y(ly - 0.048)), txt, fill=(120,120,120), font=font(6.5))
        # redraw ticks over the anchor words so 0/5/10 ticks stay visible
        for t in range(11):
            tx = lx0 + (lx1 - lx0) * t / 10
            h = 0.09 if t % 5 == 0 else 0.055
            d.line([X(tx), Y(ly - h/2), X(tx), Y(ly + h/2)], fill='black', width=3)

def sheet():
    im = Image.new('RGB', (int(8.5*S), int(11*S)), 'white')
    d = ImageDraw.Draw(im)
    for r in range(5):
        for c in range(2):
            draw_card(d, (0.75 + c*3.5) * S, (0.5 + r*2) * S)
    return im

if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--sheets', type=int, default=20)
    ap.add_argument('--out', default='jj-score-cards-biz-print.pdf')
    a = ap.parse_args()
    pages = [sheet() for _ in range(a.sheets)]
    pages[0].save(a.out, save_all=True, append_images=pages[1:], resolution=S)
    pages[0].save('preview-biz-sheet.png')
    print(f'{a.out}: {a.sheets} sheets, {a.sheets*10} cards')
