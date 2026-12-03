#!/usr/bin/env python3
"""FD2 image decoder (F2, verified 2026-12-02).

Format (reverse-engineered from FUN_0004e98d, Ghidra flat addr 0x4e98d,
path A = 5th arg == -1, i.e. opaque blit):
  - Archive entry (all LLLLLL DATs incl. TITLE.DAT, TAI.DAT, BG.DAT,
    FDOTHER.DAT): u16 LE width, u16 LE height, then a token stream.
  - Per scanline, tokens until width pixels are produced:
      ctrl byte: op = ctrl >> 6, count = (ctrl & 0x3F) + 1  (1..64)
      op 0 (00): RLE run: count copies of the next byte.
      op 1 (01): skip-1-copy-1, count times: dest advances 2*count,
                 count source bytes copied to every 2nd dest pixel.
      op 2 (10): literal: count source bytes copied directly.
      op 3 (11): transparent skip: dest advances count, no source bytes.
  - Verified: TITLE.DAT 7/7, BG.DAT 8/8, TAI.DAT 7/7 entries decode with
    exact byte consumption (consumed == entry length) and exact row widths.
  - Palette: FDOTHER.DAT entry 8 (768 bytes, 256 x RGB 6-bit DAC);
    RGB8 = (v << 2) | (v >> 4)  (DOSBox-X DAC expansion).
"""
import struct

def dat_entries(path):
    b = open(path, 'rb').read()
    assert b[:6] == b'LLLLLL', path
    first = struct.unpack_from('<I', b, 6)[0]
    n = (first - 6) // 4
    offs = list(struct.unpack_from('<%dI' % n, b, 6))
    return b, [(offs[i], offs[i + 1] - offs[i]) for i in range(n - 1)]

def decode_image(data):
    """Decode one image entry (header + token stream). Returns (w, h, pixels bytes)."""
    w, h = struct.unpack_from('<HH', data, 0)
    out = bytearray(w * h)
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
                pos += cnt; bx -= cnt
            elif op == 1:
                for _ in range(cnt):
                    pos += 1
                    out[pos] = data[src]; src += 1; pos += 1
                bx -= 2 * cnt
            elif op == 2:
                out[pos:pos + cnt] = data[src:src + cnt]
                src += cnt; pos += cnt; bx -= cnt
            else:
                pos += cnt; bx -= cnt
        assert pos == (y + 1) * w, 'row %d width mismatch' % y
    assert src == len(data), 'consumed %d of %d' % (src, len(data))
    return w, h, bytes(out)

def fdother_palette_entry8():
    b, e = dat_entries('/home/hatch/workspace/fd2/FDOTHER.DAT')
    o, l = e[8]
    assert l == 768
    d = b[o:o + 768]
    return [tuple(((d[i * 3 + j] << 2) | (d[i * 3 + j] >> 4)) for j in range(3))
            for i in range(256)]

if __name__ == '__main__':
    import sys
    from PIL import Image
    import numpy as np
    path, idx = sys.argv[1], int(sys.argv[2])
    b, e = dat_entries(path)
    o, l = e[idx]
    w, h, px = decode_image(b[o:o + l])
    pal = fdother_palette_entry8()
    rgb = np.zeros((h, w, 3), dtype=np.uint8)
    arr = np.frombuffer(px, dtype=np.uint8).reshape(h, w)
    for i in range(256):
        rgb[arr == i] = pal[i]
    print('%s entry %d: %dx%d, %d bytes -> %d pixels' % (path, idx, w, h, l, w * h))
    Image.fromarray(rgb).save('/tmp/f2_decoded_%d.png' % idx)
