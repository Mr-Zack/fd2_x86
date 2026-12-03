#!/usr/bin/env python3
"""Extract HUD A/D glyph bitmaps from original screenshots.
Glyphs live in the HUD text area (screen x36..70, rows y166..176 'A ...' and
y178..188 'D ...'); colours are palette-0 indices (bg 73, shadow 75,
face 169, mid 173/177). Output: src/hud_glyphs.inc with per-glyph
(x-offset within its row, width, height, rows of palette indices, 0=transparent/bg-skip).
Glyph segmentation: column projection on non-bg pixels in each text row band.
"""
import numpy as np
from PIL import Image
import sys
sys.path.insert(0, 'verification/f2-render')
from f2_decode import dat_entries

base='/home/hatch/workspace/fd2_x86/verification/f4-map/'
b, e = dat_entries('/home/hatch/workspace/fd2/FDOTHER.DAT')
o,l = e[0]; d=b[o:o+l]
PAL=[tuple(((d[j*3+k]<<2)|(d[j*3+k]>>4)) for k in range(3)) for j in range(256)]
RGB2IDX={c:i for i,c in enumerate(PAL)}

def load(p):
    return np.asarray(Image.open(base+p).convert('RGB'))

def glyphs_from(shot, y0, y1, chars):
    """Segment one text row band (screen coords) into glyph bitmaps."""
    band = shot[y0:y1, 36:71]  # (h, 35, 3)
    # text pixel = not bg (56,85,154)
    m = ~((band[:,:,0]==56)&(band[:,:,1]==85)&(band[:,:,2]==154))
    cols = m.any(axis=0)
    # find runs of True columns
    runs=[]; s=None
    for x,v in enumerate(cols):
        if v and s is None: s=x
        if not v and s is not None: runs.append((s,x)); s=None
    if s is not None: runs.append((s,len(cols)))
    # digits are 6px wide and adjacent (no empty column between them):
    # split any run wider than 6 into 6px pieces.
    runs2=[]
    for (x0,x1) in runs:
        while x1-x0>6:
            runs2.append((x0,x0+6)); x0+=6
        runs2.append((x0,x1))
    runs=runs2
    assert len(runs)==len(chars), (runs, chars)
    out={}
    for (x0,x1),ch in zip(runs,chars):
        g = band[:, x0:x1]
        idx = np.zeros(g.shape[:2], dtype=np.uint8)
        for yy in range(g.shape[0]):
            for xx in range(g.shape[1]):
                t=tuple(g[yy,xx])
                idx[yy,xx]=RGB2IDX.get(t, 0)
        # trim empty top/bottom rows (a row is empty if all pixels are bg 73)
        rows = (idx!=73).any(axis=1)
        ys=np.nonzero(rows)[0]
        idx = idx[ys.min():ys.max()+1]
        out[ch]=(36+x0, y0+int(ys.min()), idx)
    return out

# A+05 / D+00 frame (t8), A-05 / D+10 frame (move-step1), A+00 / D+00 (edge-step7)
f1 = load('runB-cont-t8s-native.png')
f2 = load('runB-move-step1-Up-native.png')
f3 = load('runB-edge-step7-Up-native.png')
g = {}
g.update(glyphs_from(f1, 166, 177, ['A','+','0','5']))
g.update(glyphs_from(f1, 178, 189, ['D','+','0','0']))
g.update(glyphs_from(f2, 166, 177, ['A','-','0','5']))
g.update(glyphs_from(f2, 178, 189, ['D','+','1','0']))
for ch,(x0,y0,idx) in sorted(g.items()):
    print(f"char {ch!r}: screen x0={x0} y0={y0} w={idx.shape[1]} h={idx.shape[0]}")
    for row in idx:
        print('   ', ' '.join(f'{v:3d}' for v in row))
# write .inc
with open('src/hud_glyphs.inc','w') as fh:
    fh.write('// HUD A/D glyphs extracted from original DOSBox screenshots\n'
             '// (verification/f4-map/extract_glyphs.py). Values are FDOTHER\n'
             '// palette-0 indices; 73 is the HUD background (skip).\n'
             '// A/D rows: A at y166, D at y178 (screen coords); glyph x0 is\n'
             '// the screen x of the glyph in the left-HUD layout.\n')
    for ch in ['A','D','+','-','0','1','5']:
        x0, y0, idx = g[ch]
        h,w = idx.shape
        fh.write(f'static const Glyph kGlyph_{ch if ch.isalnum() else ("plus" if ch=="+" else "minus")} = '
                 f'{{{x0}, {y0}, {w}, {h}, {{\n')
        for row in idx:
            fh.write('    ' + ','.join(str(int(v)) for v in row) + ',\n')
        fh.write('}};\n')
print('wrote src/hud_glyphs.inc')
