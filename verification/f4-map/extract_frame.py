#!/usr/bin/env python3
"""Extract the HUD panel frame (3px ring around the 63x28 blue box).
Frame outer rect: screen x5..73, y161..194 (left HUD); right HUD = +241 x.
Ring pixels are stored as FDOTHER palette-0 indices in src/hud_frame.inc.
Interior (x8..70, y164..191) is NOT stored: the port fills it with
index 73 and draws thumbnail + text on top.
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
a=np.asarray(Image.open(base+'runB-cont-t8s-native.png').convert('RGB'))
# ring: rows y161..163 and y192..194 (all x5..73), cols x5..7 and x71..73 (y164..191)
ring={}
for y in range(161,195):
    for x in range(5,74):
        if 164<=y<=191 and 8<=x<=70:
            continue  # interior: redrawn by the port
        t=tuple(a[y,x])
        assert t in RGB2IDX, (x,y,t)
        ring[(x-5,y-161)]=RGB2IDX[t]
print('ring pixels:', len(ring), '(expect 69*34 - 63*28 =', 69*34-63*28, ')')
with open('src/hud_frame.inc','w') as fh:
    fh.write('// HUD panel frame (3px ring), extracted from the original\n'
             '// DOSBox screenshot runB-cont-t8s-native.png\n'
             '// (verification/f4-map/extract_frame.py). Values are\n'
             '// FDOTHER palette-0 indices. Outer rect 69x34 at screen\n'
             '// (5,161) for the left HUD, (246,161) for the right HUD.\n'
             '// Interior (63x28) is not stored; the port fills it.\n'
             '#pragma once\n#include <cstdint>\n\n'
             'static const std::uint8_t kHudFrameRing[34][69] = {\n')
    for y in range(34):
        row=[]
        for x in range(69):
            row.append(str(ring.get((x,y), 73)))
        fh.write('    {' + ','.join(row) + '},\n')
    fh.write('};\n')
print('wrote src/hud_frame.inc')
# sanity: verify the same ring appears in the right-HUD frame (edge2-step8)
c=np.asarray(Image.open(base+'runB-edge2-step8-Down-native.png').convert('RGB'))
bad=0
for (rx,ry),idx in ring.items():
    if tuple(c[ry+161, rx+5+241])!=PAL[idx]:
        bad+=1
print('right-HUD ring mismatches:', bad, 'of', len(ring))
