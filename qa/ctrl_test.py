import time, sys, scenarios as S, probe
from PIL import Image
S.VK.update({str(n): 0x30 + n for n in range(10)})
f,_=probe.ironmon_windows(); host=f["host"]
def tab():
    probe.screenshot(probe.SHOTS+"/kt.png"); im=Image.open(probe.SHOTS+"/kt.png").convert("RGB")
    r=probe.rect(host); y=r[1]+57
    xs=[x for x in range(max(r[0],0),r[0]+900) if (lambda p: p[0]>230 and p[1]>190 and p[2]<90)(im.getpixel((x,y)))]
    return (xs[0]-r[0], xs[-1]-r[0]) if xs else None
try:
    for n in "1234567":
        res=[]
        for start in ("1","3"):
            S.force_foreground(host); time.sleep(0.3); S.keys("ctrl",start); time.sleep(1.2)
            S.force_foreground(host); time.sleep(0.3); S.keys("ctrl",n); time.sleep(1.5)
            res.append((start, tab()))
        print("ctrl+"+n, res, flush=True)
    S.keys("ctrl","1")
except S.UserActive:
    print("stopped: user active")
