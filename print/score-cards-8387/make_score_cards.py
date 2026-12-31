#!/usr/bin/env python3
"""Original-size score cards, ink-light: 4.25x5.5in, 4-up letter (Avery 8387).
White body, faint header, color in header/border/text only.
Usage: python3 make_score_cards.py [--sheets-per-role 1]
"""
import argparse, os
from PIL import Image, ImageDraw, ImageFont

DPI=300; PAGE_W,PAGE_H=int(8.5*DPI),11*DPI
CARD_W,CARD_H=int(4.25*DPI),int(5.5*DPI)
NAVY=(27,42,107); NAVY_FAINT=(232,236,247)
GREEN=(20,83,45); GREEN_FAINT=(233,246,237); GRAY=(90,90,90)
LOGO=os.path.join(os.path.dirname(os.path.abspath(__file__)),".src","media","sdtf-logo.png")

def font(size,bold=True):
    p="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    return ImageFont.truetype(p,size)

def graphite_logo(width):
    import numpy as np
    im=Image.open(LOGO).convert("RGBA")
    im=Image.alpha_composite(Image.new("RGBA",im.size,"white"),im).convert("RGB")
    arr=np.asarray(im).astype(float); sat=arr.max(2)-arr.min(2)
    dark=np.clip(255-(sat*2.2+(255-arr.mean(2))*0.9),0,255)
    out=Image.fromarray((255-(255-dark)*0.78).astype("uint8")).convert("RGB")
    return out.resize((width,int(out.height*width/out.width)),Image.LANCZOS)

def boxes(d,x,y,n=2,box=int(0.42*DPI),gap=int(0.09*DPI),color=(0,0,0)):
    for i in range(n):
        d.rounded_rectangle([x+i*(box+gap),y,x+i*(box+gap)+box,y+box],radius=10,outline=color,width=5)
    return x+n*(box+gap)

def card(role,logo):
    leader=role=="leader"; main=NAVY if leader else GREEN; faint=NAVY_FAINT if leader else GREEN_FAINT
    im=Image.new("RGB",(CARD_W,CARD_H),"white"); d=ImageDraw.Draw(im); pad=int(0.24*DPI)
    d.rounded_rectangle([8,8,CARD_W-8,CARD_H-8],radius=30,outline=main,width=6)
    if not leader:
        d.rounded_rectangle([20,20,CARD_W-20,CARD_H-20],radius=24,outline=main,width=3)
    hh=int(0.72*DPI)
    d.rounded_rectangle([8,8,CARD_W-8,hh],radius=30,fill=faint); d.rectangle([8,hh-30,CARD_W-8,hh],fill=faint)
    d.text((pad,int(0.10*DPI)),"LEADER'S CARD" if leader else "FOLLOWER'S CARD",font=font(int(0.36*DPI) if leader else int(0.30*DPI)),fill=main)
    d.text((pad,int(0.50*DPI)),"You led. You are scoring a follower." if leader else "You followed. You are scoring a leader.",
           font=font(int(0.165*DPI),False),fill=main)
    d.text((CARD_W-pad,int(0.38*DPI)),"L" if leader else "F",font=font(int(0.52*DPI)),fill=main,anchor="rm")
    y=hh+int(0.16*DPI)
    im.paste(logo,(pad,y)); d=ImageDraw.Draw(im)
    d.text((pad+logo.width+int(0.14*DPI),y+int(0.04*DPI)),"Jack & Jill",font=font(int(0.32*DPI)),fill=main)
    d.text((pad+logo.width+int(0.14*DPI),y+int(0.42*DPI)),"Score Card · Jan 2",font=font(int(0.19*DPI)),fill=GRAY)
    y+=logo.height+int(0.10*DPI)
    d.line([pad,y,CARD_W-pad,y],fill=main,width=4); y+=int(0.16*DPI)
    opp="Follower" if leader else "Leader"
    d.text((pad,y),f"{opp} scored:",font=font(int(0.19*DPI)),fill=main)
    d.text((int(2.42*DPI),y),"Your number:",font=font(int(0.19*DPI)),fill=main)
    y+=int(0.27*DPI)
    boxes(d,pad,y,2,color=main); boxes(d,int(2.42*DPI),y,2,color=main)
    d.text((pad+int(1.05*DPI),y+int(0.05*DPI)),"one digit:\nright box",font=font(int(0.125*DPI),False),fill=GRAY)
    d.text((int(3.47*DPI),y+int(0.05*DPI)),"one digit:\nright box",font=font(int(0.125*DPI),False),fill=GRAY)
    y+=int(0.62*DPI)
    axes=[("Musicality","timing, phrasing, pauses"),
          ("Technique","balance, walk, embrace, clarity"),
          ("Teamwork","listening, comfort, recovery")]
    for name,definition in axes:
        d.text((pad,y),name,font=font(int(0.26*DPI)),fill=(0,0,0))
        # wrap definition manually at ~30 chars
        words,lines,cur=definition.split(),[],""
        for w in words:
            if len(cur)+len(w)>30: lines.append(cur); cur=w
            else: cur=(cur+" "+w).strip()
        lines.append(cur)
        for i,ln in enumerate(lines[:2]):
            d.text((pad,y+int(0.30*DPI)+i*int(0.17*DPI)),ln,font=font(int(0.14*DPI),False),fill=GRAY)
        box=int(0.42*DPI); gap=int(0.07*DPI); x=int(2.45*DPI)
        cx=boxes(d,x,y,2,box,gap,main)
        d.ellipse([cx+2,y+box-16,cx+18,y+box],fill=main)
        boxes(d,cx+int(0.13*DPI),y,1,box,gap,main)
        y+=int(0.52*DPI)
    d.text((CARD_W//2,y), "0 beginner · 5 average · 10 pro — decimals fine (7.3);",
           font=font(int(0.145*DPI),False),fill=GRAY,anchor="ma")
    d.text((CARD_W//2,y+int(0.20*DPI)),"whole number, leave the last box empty",
           font=font(int(0.145*DPI),False),fill=GRAY,anchor="ma")
    d.text((CARD_W//2,y+int(0.44*DPI)),"Write legibly — illegible doesn't count.",
           font=font(int(0.15*DPI)),fill=(0,0,0),anchor="ma")
    d.text((CARD_W//2,y+int(0.64*DPI)),"Hand in right away. One card per dance.",
           font=font(int(0.15*DPI)),fill=(0,0,0),anchor="ma")
    return im

def main():
    ap=argparse.ArgumentParser(); ap.add_argument("--sheets-per-role",type=int,default=1)
    ap.add_argument("--out",default=os.path.join(os.path.dirname(os.path.abspath(__file__)),"jj-score-cards.pdf"))
    a=ap.parse_args(); logo=graphite_logo(int(0.70*DPI)); pages=[]
    for role in ("leader","follower"):
        c=card(role,logo)
        for _ in range(a.sheets_per_role):
            page=Image.new("RGB",(PAGE_W,PAGE_H),"white")
            for r in range(2):
                for col in range(2): page.paste(c,(col*CARD_W,r*CARD_H))
            pages.append(page)
    pages[0].save(a.out,save_all=True,append_images=pages[1:],resolution=DPI)
    print(f"{len(pages)} sheets, {len(pages)*4} cards -> {a.out}")

if __name__=="__main__": main()
