#!/usr/bin/env python3
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"output"
OUT.mkdir(parents=True,exist_ok=True)
W,H=1280,720
im=Image.new("RGB",(W,H))
px=im.load()
for y in range(H):
    t=y/H
    for x in range(W):
        px[x,y]=(int(7+9*t),int(18+18*t),int(33+25*t))
d=ImageDraw.Draw(im,"RGBA")
# Perspective server-hall artwork for the thumbnail only.
for i in range(5):
    x=700+i*112
    d.polygon([(x,160),(x+76,185),(x+76,615),(x,585)],fill=(20,39,60,255),outline=(105,139,171,190))
    d.polygon([(x+76,185),(x+106,165),(x+106,580),(x+76,615)],fill=(9,22,37,255),outline=(70,101,132,180))
    for j in range(7):
        y=205+j*53
        d.rectangle((x+9,y,x+68,y+38),fill=(7,18,31,255),outline=(75,107,140,180),width=2)
        for k in range(4):
            d.rectangle((x+16+k*12,y+10,x+21+k*12,y+14),fill=(55,205,255,230) if (i+j+k)%4 else (214,40,57,245))
        d.line((x+13,y+29,x+61,y+29),fill=(102,133,160,170),width=2)
for i in range(11):
    d.line((640,590,300+i*110,720),fill=(40,78,115,100),width=2)
d.rectangle((0,0,W,8),fill=(214,40,57,255))
d.rounded_rectangle((55,58,650,625),radius=24,fill=(5,14,28,224),outline=(82,122,160,145),width=2)
bold="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
regular="/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
def f(size,b=True): return ImageFont.truetype(bold if b else regular,size)
d.text((92,100),"UNDERNEATH EVERYTHING",font=f(22),fill=(188,215,238,255))
d.rectangle((92,148,198,156),fill=(214,40,57,255))
d.text((88,208),"THE CLOUD'S",font=f(62),fill=(255,255,255,255),stroke_width=2,stroke_fill=(4,12,22,255))
d.text((88,284),"ENGINE ROOM",font=f(65),fill=(255,255,255,255),stroke_width=2,stroke_fill=(4,12,22,255))
d.text((94,390),"INSIDE THE DATA CENTRE",font=f(24,False),fill=(150,194,226,255))
d.text((94,455),"POWER  •  COMPUTE  •  COOLING",font=f(18,False),fill=(205,222,238,255))
d.rounded_rectangle((1000,626,1232,682),radius=12,fill=(214,40,57,245),outline=(255,255,255,210),width=2)
d.text((1041,643),"DOCUMENTARY",font=f(18),fill=(255,255,255,255))
d.rectangle((0,H-10,W,H),fill=(23,70,162,255))
im.save(OUT/"thumbnail_rwb.png",optimize=True)
print(OUT/"thumbnail_rwb.png")
