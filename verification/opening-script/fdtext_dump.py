#!/usr/bin/env python3
"""T1 helper: dump every FDTXT entry/sub/block as glyph-index sequences.

Mirrors src/text.cpp (flowBlockLines / FdText::load / parseSub) and
src/dat.cpp (LLLLLL + u32 offset table, trailing sentinel == file size).
Reads only the project data copy (fd2_x86/data/FDTXT.DAT), never the
read-only original. Output: fdtext-dump.json + fdtext-dump.txt in the
same directory as this script's --out prefix.
"""
import json
import struct
import sys
from pathlib import Path

REPO = Path("/home/hatch/workspace/fd2_x86")
DATA = REPO / "data" / "FDTXT.DAT"
GMAP = REPO / "verification" / "f6-text" / "font" / "glyph-map.tsv"

CTRL = {0xFFFE: "LF", 0xFFFD: "PAUSE", 0xFFFF: "END",
        0xFFFA: "FA", 0xFFFB: "FB", 0xFFFC: "FC"}
HEADERS = {0xFFEC, 0xFFED, 0xFFEE, 0xFFEF}


def load_dat(path):
    raw = Path(path).read_bytes()
    assert raw[:6] == b"LLLLLL", "bad magic"
    first = struct.unpack_from("<I", raw, 6)[0]
    n = (first - 6) // 4
    table = list(struct.unpack_from("<%dI" % n, raw, 6))
    if table and table[-1] == len(raw):
        table.pop()
    entries = []
    for i, off in enumerate(table):
        end = table[i + 1] if i + 1 < len(table) else len(raw)
        entries.append(raw[off:end])
    return entries


def load_glyph_map():
    m = {}
    for line in GMAP.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) >= 2:
            m[int(parts[0], 16)] = parts[1]
    return m


def flow_lines(body):
    """Replicate flowBlockLines: returns list of (glyph list, pauseBefore)."""
    lines, cur, first, pause_next = [], [], True, False

    def cap():
        return 13 if first else 12

    def flush():
        nonlocal first, pause_next
        if cur or pause_next:
            lines.append((list(cur), pause_next))
            cur.clear()
            pause_next = False
            first = False

    i = 0
    while i < len(body):
        v = body[i]
        if v in (0xFFFE, 0xFFFD):
            # The 0xFFFD pause belongs to the NEXT line (T3: the
            # original types the line before the 0xFFFD, then pauses
            # before the following line). Flush first, then mark.
            was_pause = (v == 0xFFFD)
            flush()
            if was_pause:
                pause_next = True
            if i + 1 < len(body) and body[i + 1] == 0x00B5:
                i += 1
        elif v == 0x00B5:
            if len(cur) >= cap():
                flush()
            cur.append(v)
        elif v >= 0xFFEC:
            if v in (0xFFFA, 0xFFFB, 0xFFFC):
                pass  # skipped, semantics undecoded (entry 0 only)
            else:
                raise ValueError("unexpected control 0x%04x" % v)
        else:
            if len(cur) >= cap():
                flush()
            cur.append(v)
        i += 1
    flush()
    # Kinsoku (mirrors flowBlockLines in src/text.cpp): a line of a
    # single closing punctuation (comma 370, closing quote 561) is
    # appended to the previous line when the merged line still fits
    # at the margin (13 glyphs). e1 s0 b2's single comma merges (13
    # glyphs); e33 s0 b0's single closing quote does not (14 would
    # overflow). A line behind a pause is never merged.
    i = 1
    while i < len(lines):
        glyphs, pause = lines[i]
        if len(glyphs) == 1 and not pause and glyphs[0] in (370, 561):
            prev_glyphs, prev_pause = lines[i - 1]
            if len(prev_glyphs) + 1 <= 13:
                lines[i - 1] = (prev_glyphs + glyphs, prev_pause)
                del lines[i]
                i -= 1
        i += 1
    return lines


def parse_sub(entry_bytes, sub_idx):
    nsub = struct.unpack_from("<H", entry_bytes, 0)[0] // 2
    offs = [struct.unpack_from("<H", entry_bytes, 2 * i)[0]
            for i in range(nsub)]
    s = offs[sub_idx]
    e = offs[sub_idx + 1] if sub_idx + 1 < nsub else len(entry_bytes)
    u = list(struct.unpack_from("<%dH" % ((e - s) // 2), entry_bytes, s))
    blocks = []
    if not (0xFFEC <= u[0] <= 0xFFEF):
        body = []
        i = 0
        while i < len(u) and u[i] != 0xFFFF:
            body.append(u[i])
            i += 1
        assert i < len(u) and i + 1 == len(u), "plain sub bad end"
        blocks.append({"header": 0, "speaker": 0, "body": body,
                       "lines": flow_lines(body)})
        return blocks, nsub
    i = 0
    while i < len(u):
        v = u[i]
        if v == 0xFFFF:
            break
        assert 0xFFEC <= v <= 0xFFEF, "expected header at %d got 0x%04x" % (i, v)
        header, speaker = v, u[i + 1]
        i += 2
        body = []
        while i < len(u) and not (0xFFEC <= u[i] <= 0xFFEF) and u[i] != 0xFFFF:
            body.append(u[i])
            i += 1
        blocks.append({"header": header, "speaker": speaker, "body": body,
                       "lines": flow_lines(body)})
    return blocks, nsub


def main():
    entries = load_dat(DATA)
    gmap = load_glyph_map()
    print("entries=%d glyph-map-known=%d" % (len(entries), len(gmap)))
    out = {"entries": []}
    total_subs = total_blocks = 0
    for ei, eb in enumerate(entries):
        nsub = struct.unpack_from("<H", eb, 0)[0] // 2
        esubs = []
        for si in range(nsub):
            blocks, _ = parse_sub(eb, si)
            total_subs += 1
            total_blocks += len(blocks)
            sblocks = []
            for b in blocks:
                lines = []
                for glyphs, pause in b["lines"]:
                    txt = "".join(gmap.get(g, "\ufffd") for g in glyphs)
                    lines.append({"glyphs": glyphs, "pause": pause,
                                  "text": txt})
                sblocks.append({"header": b["header"], "speaker": b["speaker"],
                                "lines": lines,
                                "glyph_count": sum(len(g) for g, _ in b["lines"])})
            esubs.append({"sub": si, "blocks": sblocks})
        out["entries"].append({"entry": ei, "subs": esubs})
    print("subs=%d blocks=%d" % (total_subs, total_blocks))
    outdir = Path(sys.argv[1]) if len(sys.argv) > 1 else REPO / "verification" / "opening-script"
    outdir.mkdir(parents=True, exist_ok=True)
    (outdir / "fdtext-dump.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    lines = []
    for e in out["entries"]:
        for s in e["subs"]:
            for bi, b in enumerate(s["blocks"]):
                full = "".join(l["text"] for l in b["lines"])
                unk = sum(l["text"].count("\ufffd") for l in b["lines"])
                lines.append("e%d s%d b%d hdr=0x%04x spk=%d glyphs=%d unknown=%d :: %s"
                             % (e["entry"], s["sub"], bi, b["header"], b["speaker"],
                                b["glyph_count"], unk, full))
    (outdir / "fdtext-dump.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("wrote", outdir / "fdtext-dump.json", "and fdtext-dump.txt",
          "lines=%d" % len(lines))


if __name__ == "__main__":
    main()
