#!/usr/bin/env python3
"""Synthesize the CONTINUE-selected title frame (F3 check):
TITLE.DAT e0 background + e1 (START unselected) @ (129,164)
+ e3 (LOAD unselected) @ (129,173) + e6 (CONTINUE selected) @ (129,182),
honouring the decoder written-mask (op1 skipped slots / op3 transparent
skips never overwrite the background). Palette: FDOTHER entry 8.
Usage: synth_continue.py <out.png>
"""
import struct
import sys

import numpy as np
from PIL import Image

FD2 = '/home/hatch/workspace/fd2'


def dat_entries(path):
    b = open(path, 'rb').read()
    assert b[:6] == b'LLLLLL', path
    first = struct.unpack_from('<I', b, 6)[0]
    n = (first - 6) // 4
    offs = list(struct.unpack_from('<%dI' % n, b, 6))
    return b, [(offs[i], offs[i + 1] - offs[i]) for i in range(n - 1)]


def decode_image_masked(data):
    """Returns (w, h, pixels, written-mask)."""
    w, h = struct.unpack_from('<HH', data, 0)
    out = bytearray(w * h)
    mask = bytearray(w * h)
    src, pos = 4, 0
    for y in range(h):
        bx = w
        while bx > 0:
            ctrl = data[src]; src += 1
            cnt = (ctrl & 0x3F) + 1
            op = ctrl >> 6
            if op == 0:
                v = data[src]; src += 1
                out[pos:pos + cnt] = bytes([v]) * cnt
                mask[pos:pos + cnt] = b'\x01' * cnt
                pos += cnt; bx -= cnt
            elif op == 1:
                for _ in range(cnt):
                    pos += 1
                    out[pos] = data[src]; src += 1
                    mask[pos] = 1
                    pos += 1
                bx -= 2 * cnt
            elif op == 2:
                out[pos:pos + cnt] = data[src:src + cnt]
                mask[pos:pos + cnt] = b'\x01' * cnt
                src += cnt; pos += cnt; bx -= cnt
            else:
                pos += cnt; bx -= cnt
        assert pos == (y + 1) * w, 'row %d width mismatch' % y
    assert src == len(data), 'consumed %d of %d' % (src, len(data))
    return w, h, bytes(out), bytes(mask)


def main():
    tb, te = dat_entries(FD2 + '/TITLE.DAT')
    fb, fe = dat_entries(FD2 + '/FDOTHER.DAT')
    # palette entry 8
    po, pl = fe[8]
    pal = np.frombuffer(fb[po:po + pl], dtype=np.uint8).reshape(256, 3)
    pal = ((pal.astype(int) << 2) | (pal.astype(int) >> 4)).astype(np.uint8)
    # background e0
    o, ln = te[0]
    bw, bh, bg, _ = decode_image_masked(tb[o:o + ln])
    assert (bw, bh) == (320, 200)
    frame = np.frombuffer(bg, dtype=np.uint8).reshape(200, 320).copy()
    for idx, (x, y) in zip((1, 3, 6), ((129, 164), (129, 173), (129, 182))):
        o, ln = te[idx]
        w, h, px, mk = decode_image_masked(tb[o:o + ln])
        sp = np.frombuffer(px, dtype=np.uint8).reshape(h, w)
        sm = np.frombuffer(mk, dtype=np.uint8).reshape(h, w).astype(bool)
        region = frame[y:y + h, x:x + w]
        region[sm] = sp[sm]
    rgb = pal[frame]
    Image.fromarray(rgb).save(sys.argv[1])
    print('synthesized CONTINUE frame -> %s' % sys.argv[1])


if __name__ == '__main__':
    main()
