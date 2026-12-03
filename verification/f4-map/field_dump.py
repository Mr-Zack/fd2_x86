#!/usr/bin/env python3
"""Dump FDFIELD.DAT structure: all 99 entries, map dims for mod3==0, raw stats for others."""
import struct
def load(p):
    d=open(p,'rb').read()
    assert d[:6]==b'LLLLLL'
    offs=list(struct.unpack('<%dI'%((len(d)-6)//4), d[6:6+4*((len(d)-6)//4)])) if False else None
    # offsets: table until sentinel==filesize; first offset = 6+4*N
    # find N: first value
    first=struct.unpack('<I', d[6:10])[0]
    n=(first-6)//4
    vals=struct.unpack('<%dI'%n, d[6:6+4*n])
    assert vals[-1]==len(d), (vals[-1], len(d))
    return d, list(vals[:-1]), vals[-1]
d, offs, _ = load('/home/hatch/workspace/fd2/FDFIELD.DAT')
print('entries', len(offs))
for g in range(33):
    i0=g*3
    for j in range(3):
        i=i0+j; ln=offs[i+1]-offs[i] if i+1<len(offs) else len(d)-offs[i]
        # length via next offset (last uses filesize sentinel stored in vals[-1])
        e=d[offs[i]:offs[i]+ln]
        if j==0:
            w,h=struct.unpack('<HH', e[:4])
            cells=struct.unpack('<%dI'%(w*h), e[4:4+4*w*h])
            from collections import Counter
            c=Counter(cells)
            print(f'group {g:2d} map entry {i:2d}: w={w} h={h} len={ln} distinct_cells={len(c)} top={c.most_common(5)}')
        else:
            print(f'group {g:2d} other entry {i:2d} (mod3={j}): len={ln} first16={e[:16].hex()}')
