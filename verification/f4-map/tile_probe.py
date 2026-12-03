#!/usr/bin/env python3
"""Try F2 token-stream decoder (u16 w/h + tokens) on entries of candidate tile archives.
Report entries that decode exactly (consumed==len, sane dims)."""
import struct, sys
sys.path.insert(0, 'verification/f2-render')
# inline decoder (copy of f2_decode.py logic)
def decode(data):
    if len(data) < 4: return None
    w,h = struct.unpack('<HH', data[:4])
    if w==0 or h==0 or w>2000 or h>2000: return None
    px = bytearray(w*h)
    wr = bytearray(w*h)
    pos=4
    for y in range(h):
        x=0
        while x<w:
            if pos>=len(data): return None
            ctrl=data[pos]; pos+=1
            op=ctrl>>6; cnt=(ctrl&0x3F)+1
            if op==0:
                if pos>=len(data): return None
                v=data[pos]; pos+=1
                for _ in range(cnt):
                    if x>=w: return None
                    px[y*w+x]=v; wr[y*w+x]=1; x+=1
            elif op==1:
                for _ in range(cnt):
                    if x+1>=w and False: pass
                    if x>=w: return None
                    x+=1
                    if x>=w: return None
                    if pos>=len(data): return None
                    px[y*w+x]=data[pos]; wr[y*w+x]=1; pos+=1; x+=1
                # note: op1 semantics per f2_decode.py need exact check; this is approximate
            elif op==2:
                for _ in range(cnt):
                    if x>=w or pos>=len(data): return None
                    px[y*w+x]=data[pos]; wr[y*w+x]=1; pos+=1; x+=1
            else:
                x+=cnt
                if x>w: return None
        if x!=w: return None
    if pos!=len(data): return None
    return (w,h)
def load(p):
    d=open(p,'rb').read()
    first=struct.unpack('<I', d[6:10])[0]
    n=(first-6)//4
    vals=struct.unpack('<%dI'%n, d[6:6+4*n])
    return d, list(vals)
for name in ['FDSHAP','FIGANI','BG','TAI']:
    d, offs = load(f'/home/hatch/workspace/fd2/{name}.DAT')
    offs = offs[:-1]  # drop sentinel? vals includes sentinel as last; load returns all incl sentinel
    # offs from load: all table values incl sentinel; entries = len-1
    nent=len(offs)-1
    ok=[]
    for i in range(nent):
        e=d[offs[i]:offs[i+1]]
        r=decode(e)
        if r: ok.append((i, r[0], r[1], len(e)))
    print(name, 'entries', nent, 'decode-ok', len(ok))
    for o in ok[:40]: print('   ', o)
