#!/usr/bin/env python3
"""Render all 33 FDFIELD maps with FDSHAP 2g tilesets + FDOTHER pal0 (tolerant decoder)."""
import sys, struct
sys.path.insert(0, 'verification/f2-render')
sys.path.insert(0, 'verification/f4-map')
from f2_decode import dat_entries
from shap import decode_tokens
import numpy as np
from PIL import Image

def pal0():
    b, e = dat_entries('/home/hatch/workspace/fd2/FDOTHER.DAT')
    o,l = e[0]; d=b[o:o+l]
    return np.array([tuple(((d[j*3+k]<<2)|(d[j*3+k]>>4)) for k in range(3)) for j in range(256)], dtype=np.uint8)
PAL = pal0()

def load_tileset_tol(idx):
    b, e = dat_entries('/home/hatch/workspace/fd2/FDSHAP.DAT')
    o, l = e[idx]
    d = b[o:o+l]
    w, h, cnt = struct.unpack('<HHH', d[:6])
    offs = list(struct.unpack('<%dI' % cnt, d[6:6+4*cnt]))
    frames = []
    for i in range(cnt):
        end = offs[i+1] if i+1 < cnt else l
        try:
            frames.append(decode_tokens(d[offs[i]:end], w, h))
        except Exception:
            frames.append((bytes(w*h), bytes(w*h)))  # blank on failure
    return w, h, frames

def render_map(map_idx):
    b, e = dat_entries('/home/hatch/workspace/fd2/FDFIELD.DAT')
    o,l = e[map_idx*3]
    d=b[o:o+l]
    w,h = struct.unpack('<HH', d[:4])
    cells=struct.unpack('<%dI'%(w*h), d[4:4+4*w*h])
    tw, th, frames = load_tileset_tol(2*map_idx)
    idximg = np.zeros((h*24, w*24), dtype=np.uint8)
    for y in range(h):
        for x in range(w):
            lo=cells[y*w+x]&0xFFFF
            if lo >= len(frames): continue
            px, wr = frames[lo]
            arr=np.frombuffer(px,dtype=np.uint8).reshape(24,24)
            region = idximg[y*24:(y+1)*24, x*24:(x+1)*24]
            m=np.frombuffer(wr,dtype=np.uint8).reshape(24,24).astype(bool)
            region[m]=arr[m]
    return PAL[idximg]

if __name__ == '__main__':
    import os
    os.makedirs('verification/f4-map/allmaps', exist_ok=True)
    for g in range(33):
        rgb = render_map(g)
        Image.fromarray(rgb).save(f'verification/f4-map/allmaps/map{g:02d}.png')
        print(f'map {g}: {rgb.shape}')
