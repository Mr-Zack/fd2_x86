#!/usr/bin/env python3
"""Match each original native frame's map area against the map03 render:
returns camera offset (oy,ox) and cursor tile (from light-grey box pixels)."""
import sys, numpy as np
from PIL import Image
base='/home/hatch/workspace/fd2_x86/verification/f4-map/'
full=np.asarray(Image.open(base+'allmaps/map03.png').convert('RGB')).astype(int)
def match(shotfile):
    shot=np.asarray(Image.open(shotfile).convert('RGB')).astype(int)
    area=shot[4:196, 4:316]
    W=np.ones((192,312)); W[152:192, 0:62]=0; W[91:192, 117:196]=0
    Ws=W.sum()
    best=(1e9,None,None)
    H,Wd,_=full.shape
    for oy in range(0, H-192+1, 24):
        for ox in range(0, Wd-312+1, 24):
            d=np.abs(full[oy:oy+192, ox:ox+312]-area)
            s=float((d.mean(axis=2)*W).sum()/Ws)
            if s<best[0]: best=(s,oy,ox)
    # refine +-24
    s0,oy0,ox0=best
    for oy in range(max(0,oy0-24), min(H-192,oy0+24)+1):
        for ox in range(max(0,ox0-24), min(Wd-312,ox0+24)+1):
            d=np.abs(full[oy:oy+192, ox:ox+312]-area)
            s=float((d.mean(axis=2)*W).sum()/Ws)
            if s<best[0]: best=(s,oy,ox)
    # cursor box: light grey (195,211,211) pixels in map area
    m=(np.abs(area[:,:,0]-195)<12)&(np.abs(area[:,:,1]-211)<12)&(np.abs(area[:,:,2]-211)<12)
    ys,xs=np.nonzero(m)
    cur=None
    if len(xs):
        # cursor box is 24x24 outline: take min/max of the densest cluster (exclude HUD x<62,y>150)
        sel=(xs>60)|(ys<150)
        if sel.sum():
            cur=(int(xs[sel].min()),int(xs[sel].max()),int(ys[sel].min()),int(ys[sel].max()))
    return best, cur
if __name__=='__main__':
    for f in sys.argv[1:]:
        (s,oy,ox), cur = match(base+f)
        print(f'{f}: cam=({oy},{ox}) diff={s:.2f} cursor_box_area={cur}')
