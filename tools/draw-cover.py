"""Draw the repository cover from the four-pass listening demo (requires Pillow)."""
import array
from pathlib import Path
import sys
import wave
from PIL import Image, ImageDraw, ImageFont

ROOT=Path(__file__).resolve().parents[1]
INK="#11251e"
WHITE="#f5f2dd"
MINT="#82bfa6"
ORANGE="#f3a472"
DIM="#a9baab"

def font(size,serif=False,mono=False):
    names=(["georgia.ttf","DejaVuSerif.ttf"] if serif else
           ["consola.ttf","DejaVuSansMono.ttf"] if mono else ["segoeui.ttf","DejaVuSans.ttf"])
    for name in names:
        try:return ImageFont.truetype(name,size)
        except OSError:pass
    return ImageFont.load_default(size=size)

def read_takes():
    with wave.open(str(ROOT/"media"/"afterimage-demo.wav"),"rb") as f:
        assert f.getnchannels()==2 and f.getsampwidth()==2
        rate=f.getframerate()
        pcm=array.array("h",f.readframes(f.getnframes()))
    if sys.byteorder!="little":pcm.byteswap()
    return [pcm[(offset*rate*2):(offset*rate*2+round(3.7*rate)*2)] for offset in (0,4,8)]

def draw_file(path,height,takes):
    w=1280
    canvas=Image.new("RGB",(w,height),INK);d=ImageDraw.Draw(canvas)
    left=52; start=639; end=1226
    d.line((left,53,end,53),fill="#426152",width=1)
    d.text((left,20),"FINALPANTASY",font=font(16,mono=True),fill=DIM)
    right_label="REAPER  /  JSFX"
    d.text((end,20),right_label,font=font(16,mono=True),fill=DIM,anchor="ra")
    group_y=height/2-118
    d.text((left-5,group_y),"Afterimage",font=font(90,serif=True),fill=WHITE)
    d.text((left-3,group_y+96),"REAPER Lab",font=font(58,serif=True),fill=WHITE)
    d.text((left,group_y+198),"Mix revision and phrase analysis",font=font(24),fill=MINT)
    rowheight=min(92,(height-105)/3.5)
    y0=(height-3*rowheight)/2+7
    for k,label in enumerate(["Captured phrase","Edited phrase","Difference"]):
        y=y0+k*rowheight
        d.text((start,y),label,font=font(14,mono=True),fill=WHITE if k==2 else DIM)
        center=y+rowheight*.62
        d.line((start,center,end,center),fill="#375448",width=1)
        data=takes[k]
        for x in range(start,end,3):
            a=int((x-start)/(end-start)*len(data));b=int(min(1,(x-start+3)/(end-start))*len(data))
            amp=max((abs(v) for v in data[a:b]),default=0)/32768
            half=amp*(rowheight*.48)
            if half>.35:d.line((x,center-half,x,center+half),fill=ORANGE if k==2 else MINT,width=2)
    d.line((left,height-33,end,height-33),fill="#426152",width=1)
    canvas.save(path,optimize=True)

if __name__=="__main__":
    signals=read_takes()
    for name,height in [("cover.png",640),("readme-cover.png",388)]:
        draw_file(ROOT/"media"/name,height,signals)
