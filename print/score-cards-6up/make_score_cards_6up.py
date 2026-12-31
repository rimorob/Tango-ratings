#!/usr/bin/env python3
"""6-up ink-light score cards, letter portrait, cut on lines.
Each card 4.25 x 3.667in. White, faint header, color in header/border/text only.
Usage: python3 make_score_cards_6up.py [--sheets-per-role 1]
"""
import argparse, os
from PIL import Image, ImageDraw, ImageFont

DPI=300; PAGE_W,PAGE_H=int(8.5*DPI),11*DPI
MARGIN=int(0.25*DPI)
CARD_W,CARD_H=(PAGE_W-2*MARGIN)//2,(PAGE_H-2*MARGIN)//3
NAVY=(27,42,107); NAVY_FAINT=(232,236,247)
GREEN=(20,83,45); GREEN_FAINT=(233,246,237); RED=(179,38,30); GRAY=(90,90,90)

def font(size,bold=True):
    p="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    return ImageFont.truetype(p,size)

def boxes(d,x,y,n=2,box=int(0.34*DPI),gap=int(0.07*DPI),color=(0,0,0)):
    for i in range(n):
        d.rounded_rectangle([x+i*(box+gap),y,x+i*(box+gap)+box,y+box],radius=8,outline=color,width=4)
    return x+n*(box+gap)

def score_boxes(d,x,y,color):
    # [] [] . []
    box=int(0.34*DPI); gap=int(0.06*DPI)
    cx=boxes(d,x,y,2,box,gap,color)
    d.ellipse([cx+2,y+box-14,cx+16,y+box],fill=color)
    boxes(d,cx+int(0.11*DPI),y,1,box,gap,color)

def card(role):
    leader=role=="leader"
    main=NAVY if leader else GREEN
    faint=NAVY_FAINT if leader else GREEN_FAINT
    im=Image.new("RGB",(CARD_W,CARD_H),"white"); d=ImageDraw.Draw(im)
    pad=int(0.18*DPI)
    d.rounded_rectangle([6,6,CARD_W-6,CARD_H-6],radius=26,outline=main,width=5)
    if not leader:  # double border: grayscale-sortable
        d.rounded_rectangle([16,16,CARD_W-16,CARD_H-16],radius=20,outline=main,width=3)
    # faint header
    hh=int(0.62*DPI)
    d.rounded_rectangle([6,6,CARD_W-6,hh],radius=26,fill=faint)
    d.rectangle([6,hh-26,CARD_W-6,hh],fill=faint)
    d.text((pad,int(0.08*DPI)),"LEADER'S CARD" if leader else "FOLLOWER'S CARD",font=font(int(0.30*DPI)),fill=main)
    d.text((pad,int(0.40*DPI)),"You led. Score your follower." if leader else "You followed. Score your leader.",
           font=font(int(0.145*DPI),False),fill=main)
    d.text((CARD_W-pad,int(0.30*DPI)),"L" if leader else "F",font=font(int(0.44*DPI)),fill=main,anchor="rm")
    y=hh+int(0.13*DPI)
    # numbers row: partner left, yours right
    opp="Follower" if leader else "Leader"
    d.text((pad,y),f"{opp} you scored:",font=font(int(0.16*DPI)),fill=main)
    d.text((int(2.35*DPI),y),"Your number:",font=font(int(0.16*DPI)),fill=main)
    y+=int(0.24*DPI)
    boxes(d,pad,y,2,color=main)
    boxes(d,int(2.35*DPI),y,2,color=main)
    d.text((pad+int(0.92*DPI),y+int(0.05*DPI)),"one digit:\nright box",font=font(int(0.115*DPI),False),fill=GRAY)
    d.text((int(3.27*DPI),y+int(0.05*DPI)),"one digit:\nright box",font=font(int(0.115*DPI),False),fill=GRAY)
    y+=int(0.48*DPI)
    axes=[("Musicality","timing, phrasing, pauses"),
          ("Technique","balance, walk, embrace, clarity"),
          ("Teamwork","listening, comfort, recovery")]
    for name,definition in axes:
        d.text((pad,y),name,font=font(int(0.20*DPI)),fill=(0,0,0))
        d.text((pad,y+int(0.23*DPI)),definition,font=font(int(0.12*DPI),False),fill=GRAY)
        score_boxes(d,int(2.55*DPI),y-int(0.02*DPI),main)
        y+=int(0.44*DPI)
    d.text((CARD_W//2,y+int(0.02*DPI)),"0 beginner · 5 average · 10 pro · decimals fine (7.3)",
           font=font(int(0.125*DPI),False),fill=GRAY,anchor="ma")
    d.text((CARD_W//2,y+int(0.20*DPI)),"Illegible doesn't count.",
           font=font(int(0.13*DPI)),fill=(0,0,0),anchor="ma")
    d.text((CARD_W//2,y+int(0.37*DPI)),"Whole number: last box empty. Hand in right away.",
           font=font(int(0.13*DPI)),fill=(0,0,0),anchor="ma")
    return im

def main():
    ap=argparse.ArgumentParser(); ap.add_argument("--sheets-per-role",type=int,default=1)
    ap.add_argument("--out",default=os.path.join(os.path.dirname(os.path.abspath(__file__)),"jj-score-cards-6up.pdf"))
    a=ap.parse_args(); pages=[]
    for role in ("leader","follower"):
        c=card(role)
        for _ in range(a.sheets_per_role):
            page=Image.new("RGB",(PAGE_W,PAGE_H),"white")
            for r in range(3):
                for col in range(2):
                    page.paste(c,(MARGIN+col*CARD_W,MARGIN+r*CARD_H))
            d=ImageDraw.Draw(page)
            for x in (MARGIN,MARGIN+CARD_W,PAGE_W-MARGIN): d.line([x,MARGIN,x,PAGE_H-MARGIN],fill=(180,180,180),width=2)
            for yy in (MARGIN,MARGIN+CARD_H,MARGIN+2*CARD_H,PAGE_H-MARGIN): d.line([MARGIN,yy,PAGE_W-MARGIN,yy],fill=(180,180,180),width=2)
            pages.append(page)
    pages[0].save(a.out,save_all=True,append_images=pages[1:],resolution=DPI,quality=88)
    print(f"{len(pages)} sheets, {len(pages)*6} cards -> {a.out}")

if __name__=="__main__": main()
