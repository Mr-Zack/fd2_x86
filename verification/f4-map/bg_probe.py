#!/usr/bin/env python3
"""Decode all BG.DAT entries; template-match screenshot tile crops against them."""
import sys, struct
sys.path.insert(0, 'verification/f2-render')
from f2_decode import dat_entries, decode_image, fdother_palette_entry8
import numpy as np
from PIL import Image
pal = fdother_palette_entry8()
def to_rgb(px, w, h):
    arr = np.frombuffer(px, dtype=np.uint8).reshape(h, w)
    rgb = np.zeros((h, w, 3), dtype=np.uint8)
    for i in range(256):
        rgb[arr == i] = pal[i]
    return rgb
b, e = dat_entries('/home/hatch/workspace/fd2/BG.DAT')
bgs = []
for i,(o,l) in enumerate(e):
    w,h,px = decode_image(b[o:o+l])
    bgs.append((w,h,to_rgb(px,w,h)))
    print('BG', i, w, h, l)
np.save('/tmp/bg_count.npy', np.array([len(bgs)]))
# crops from native screenshots (320x200 RGB)
def crop(p, x0,y0,x1,y1):
    a = np.asarray(Image.open(p).convert('RGB')).astype(int)
    return a[y0:y1, x0:x1]
base='/home/hatch/workspace/fd2_x86/verification/f4-map/'
# wild grass tile: hero tile area is busy; pick plain grass at (200,60)-(224,84) in cont t8
# wild tree: tree at ~(185,20)-(209,44) in cont t8? use (180,10)-(204,34)
# hall carpet: t4 native carpet centre (150,100)-(174,124); hall floor grey (40,100)-(64,124)
crops = {
 'wild-grass': crop(base+'runB-cont-t8s-native.png', 200,60,224,84),
 'wild-tree': crop(base+'runB-cont-t8s-native.png', 180,8,204,32),
 'hall-carpet': crop(base+'runA-start-t4s-native.png', 150,100,174,124),
 'hall-floor': crop(base+'runA-start-t4s-native.png', 40,100,64,124),
}
for name, c in crops.items():
    best=[]
    for i,(w,h,bg) in enumerate(bgs):
        # template match via sum abs diff at all positions (24x24)
        ch,cw,_ = c.shape
        if h<ch or w<cw: continue
        # use float32, sliding via stride tricks: simple loop over y in steps
        diffs=[]
        for y in range(0, h-ch+1):
            row = np.abs(bg[y:y+ch, :, :].astype(int) - c[None,:,:]).mean(axis=(1,2))
            j = int(np.argmin(row))
            diffs.append((float(row[j]), y, j))
        diffs.sort()
        best.append((diffs[0][0], i, diffs[0][1], diffs[0][2]))
    best.sort()
    print(name, 'best matches (meanAbsDiff, BGidx, y, x):', [(round(d,1),i,y,x) for d,i,y,x in best[:3]])
