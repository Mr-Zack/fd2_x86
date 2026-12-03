#!/usr/bin/env python3
"""Extract the 24x24 cursor bracket ring from a clean original frame
(runB-move-step3-Up: cursor (10,13), no sprite under it) as FDOTHER
palette-0 indices into src/cursor_frame.inc. Ring = the 4 corner
brackets (10x3 top/bottom segments + 9x3 left/right segments, 4px
gaps at the edge midpoints); interior (18x18) is the bare tile and
is NOT stored.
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
# ring cells: top rows 0..2 cols 0..9 and 14..23; bottom rows 21..23 same cols;
# left cols 0..2 rows 3..8 and 15..20; right cols 21..23 same rows.
cells=set()
for r in (0,1,2,21,22,23):
    for c in list(range(0,10))+list(range(14,24)):
        cells.add((r,c))
for c in (0,1,2,21,22,23):
    for r in list(range(3,9))+list(range(13,21)):
        cells.add((r,c))
print('ring cells:', len(cells))
def ring_of(img, x0, y0):
    ring={}
    for (r,c) in cells:
        t=tuple(img[y0+r, x0+c])
        assert t in RGB2IDX, (x0+c, y0+r, t)
        ring[(r,c)]=RGB2IDX[t]
    return ring
s3=np.asarray(Image.open(base+'runB-move-step3-Up-native.png').convert('RGB'))
ring=ring_of(s3, 148, 76)
with open('src/cursor_frame.inc','w') as fh:
    fh.write('// Cursor corner brackets (24x24 ring), extracted from the\n'
             '// original DOSBox screenshot runB-move-step3-Up-native.png\n'
             '// (verification/f4-map/extract_cursor.py). Values are\n'
             '// FDOTHER palette-0 indices. Only the ring cells are\n'
             '// stored (interior = bare tile, gap cells = bare tile).\n'
             '#pragma once\n#include <cstdint>\n\n'
             'static const std::uint8_t kCursorRing[24][24] = {\n')
    for r in range(24):
        row=[]
        for c in range(24):
            row.append(str(ring.get((r,c), 255)))
        fh.write('    {' + ','.join(row) + '},\n')
    fh.write('};\n')
print('wrote src/cursor_frame.inc')
# verify identical ring at two other clean positions:
# step1: cursor (10,14) -> screen (148,100); step5 (1st Left): cursor (9,13) -> screen (124,76)
s1=np.asarray(Image.open(base+'runB-move-step1-Up-native.png').convert('RGB'))
s5=np.asarray(Image.open(base+'runB-move-step5-Left-native.png').convert('RGB'))
for name, img, x0, y0 in [('step1', s1, 148, 100), ('step5', s5, 124, 76)]:
    other=ring_of(img, x0, y0)
    bad=[k for k in ring if ring[k]!=other[k]]
    print(name, 'ring mismatches vs step3:', len(bad), 'of', len(ring), bad[:5])
