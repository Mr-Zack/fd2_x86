#!/usr/bin/env python3
"""FDSHAP tileset: even entries are 24x24 tilesets (w,h,count,u32 offsets);
frames are F2 token streams without a per-frame header."""
import sys, struct
sys.path.insert(0, 'verification/f2-render')
from f2_decode import dat_entries

def decode_tokens(data, w, h):
    """Decode token stream (no header) to (pixels, written-mask). Raises on error."""
    out = bytearray(w*h)
    wr = bytearray(w*h)
    src = 0; pos = 0
    for y in range(h):
        bx = w
        while bx > 0:
            ctrl = data[src]; src += 1
            cnt = (ctrl & 0x3F) + 1; op = ctrl >> 6
            if op == 0:
                v = data[src]; src += 1
                out[pos:pos+cnt] = bytes([v])*cnt
                wr[pos:pos+cnt] = b'\x01'*cnt
                pos += cnt; bx -= cnt
            elif op == 1:
                for _ in range(cnt):
                    pos += 1
                    out[pos] = data[src]; wr[pos] = 1; src += 1; pos += 1
                bx -= 2*cnt
            elif op == 2:
                out[pos:pos+cnt] = data[src:src+cnt]
                wr[pos:pos+cnt] = b'\x01'*cnt
                src += cnt; pos += cnt; bx -= cnt
            else:
                pos += cnt; bx -= cnt
        assert pos == (y+1)*w, 'row width'
    assert src == len(data), 'consumed %d of %d' % (src, len(data))
    return bytes(out), bytes(wr)

def load_tileset(idx):
    b, e = dat_entries('/home/hatch/workspace/fd2/FDSHAP.DAT')
    o, l = e[idx]
    d = b[o:o+l]
    w, h, cnt = struct.unpack('<HHH', d[:6])
    offs = list(struct.unpack('<%dI' % cnt, d[6:6+4*cnt]))
    assert offs[0] == 6+4*cnt
    frames = []
    for i in range(cnt):
        end = offs[i+1] if i+1 < cnt else l
        frames.append(decode_tokens(d[offs[i]:end], w, h))
    return w, h, frames

if __name__ == '__main__':
    for idx in [0, 2]:
        w, h, frames = load_tileset(idx)
        print(f'FDSHAP {idx}: {w}x{h} frames={len(frames)} all exact-consumption OK')
