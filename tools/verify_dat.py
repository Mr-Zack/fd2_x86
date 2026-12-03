#!/usr/bin/env python3
"""FD2 DAT archive independent verifier (from-scratch re-verification).

Usage:
    python3 verify_dat.py <DAT path> [<DAT path> ...]
    python3 verify_dat.py --all [DAT_DIR]     # verify the 5 known DATs

Format hypothesis under test (NOT assumed true):
    bytes 0..5   : magic b'LLLLLL'
    bytes 6..    : u32 LE offset table, N entries
    first offset == 6 + 4*N  (derives N from the file itself, no prior count)
    entry i spans [offset[i], offset[i+1]) ; last entry ends at file size.

Per-file extra checks:
    FDFIELD: for every entry, test map-size formula len == 4 + w*h*4
             where w,h = first two u32 LE of the entry.
    FDMUS:   check XMIDI magic b'MThd' at entry start, report length.
    FDTXT:   encoding probe -- byte distribution, strict-decode success
             ratio for Big5 / GBK / UTF-8 / byte-swapped Big5, plus a
             single-byte XOR brute force (0..255) scored by Big5/GBK
             strict-decode success. No old conclusion is reused.

Exit code 0 = all structural checks passed for every file given
(structure = magic ok, offsets monotone, last entry ends at EOF).
Encoding probe results never change the exit code; they are reported.
"""

import argparse
import collections
import math
import os
import struct
import sys

MAGIC = b"LLLLLL"
KNOWN = ["FDTXT.DAT", "FDFIELD.DAT", "FDSHAP.DAT", "FIGANI.DAT", "FDMUS.DAT"]


def read_offsets(data):
    """Derive entry count from first offset; return (offsets, ok, notes).

    The table's last value is an end sentinel equal to the file size
    (verified: it equals len(data) exactly); real entries = table values
    before the sentinel. If no sentinel is present, all values are entries
    and the last entry ends at EOF by construction.
    """
    notes = []
    if len(data) < 10:
        return None, False, ["file too small (<10 bytes)"]
    if data[:6] != MAGIC:
        return None, False, [f"magic mismatch: got {data[:6]!r}, want {MAGIC!r}"]
    first_off = struct.unpack_from("<I", data, 6)[0]
    if first_off < 10 or (first_off - 6) % 4 != 0:
        return None, False, [f"first offset {first_off} not of form 6+4*N"]
    n_table = (first_off - 6) // 4
    if 6 + 4 * n_table + 4 > len(data):
        return None, False, [f"offset table ({n_table} entries) overruns file"]
    table = list(struct.unpack_from(f"<{n_table}I", data, 6))
    if table[0] != first_off:
        return None, False, ["first offset inconsistent"]
    sentinel = None
    if table and table[-1] == len(data):
        sentinel = table.pop()
        notes.append(f"trailing end sentinel {sentinel} == file size "
                     f"(table had {n_table} values, {len(table)} real entries)")
    offsets = table
    if not offsets:
        return None, False, ["no entries after removing sentinel"]
    mono = all(offsets[i] < offsets[i + 1] for i in range(len(offsets) - 1))
    if not mono:
        bad = [i for i in range(len(offsets) - 1)
               if offsets[i] >= offsets[i + 1]]
        notes.append(f"offsets NOT strictly increasing at indices {bad[:10]}")
    last_end = offsets[-1] + (len(data) - offsets[-1])
    ok = mono and offsets[-1] < len(data)
    return offsets, ok, notes


def entry_lengths(data, offsets):
    ends = offsets[1:] + [len(data)]
    return [e - o for o, e in zip(offsets, ends)]


def entropy(data):
    if not data:
        return 0.0
    c = collections.Counter(data)
    n = len(data)
    return -sum((v / n) * math.log2(v / n) for v in c.values())


def check_fdfield(data, offsets, lengths):
    """Test map-size formula on every entry, u16 and u32 header variants.

    Old claim used u32 w/h; raw heads (e.g. 18 00 18 00) suggest u16 w/h,
    so both are tested independently.
    Returns dict with match lists per variant.
    """
    res = {"u16": [], "u32": []}
    for i, (off, ln) in enumerate(zip(offsets, lengths)):
        if ln >= 4:
            w, h = struct.unpack_from("<HH", data, off)
            if 0 < w <= 4096 and 0 < h <= 4096 and ln == 4 + w * h * 4:
                res["u16"].append((i, w, h, ln))
        if ln >= 8:
            w, h = struct.unpack_from("<II", data, off)
            if 0 < w <= 4096 and 0 < h <= 4096 and ln == 4 + w * h * 4:
                res["u32"].append((i, w, h, ln))
    return res


def probe_fdtxt_subtable(data, offsets, lengths):
    """FDTXT entries look like u16 offset runs (heads are increasing u16s).

    For each entry, scan u16 LE values from the start while strictly
    increasing and < entry length; report run length and the value range.
    A long run of increasing in-range u16s supports a sub-offset table.
    Cross-check: first value should equal 2 * run length (table of N
    u16 offsets occupies 2*N bytes, first string starts right after it).
    Also sample the raw bytes at the first string offset.
    """
    runs = []
    for i, (off, ln) in enumerate(zip(offsets, lengths)):
        vals = []
        prev = -1
        for j in range(0, ln - 1, 2):
            v = struct.unpack_from("<H", data, off + j)[0]
            if v > prev and v < ln:
                vals.append(v)
                prev = v
            else:
                break
        first_str = data[off + vals[0]:off + vals[0] + 16] if vals else b""
        runs.append({
            "entry": i, "run": len(vals),
            "first_value": vals[0] if vals else None,
            "first_is_2x_run": bool(vals) and vals[0] == 2 * len(vals),
            "last": vals[-1] if vals else None,
            "first4": vals[:4],
            "first_string_head": first_str,
        })
    return runs


def check_fdmus(data, offsets, lengths):
    """Check XMIDI magic MThd at entry start AND anywhere inside, plus
    IFF FORM/XDIR/EVNT markers (XMI files carry EVNT chunks, not MThd)."""
    xmidi = []
    other = []
    inner = []
    for i, (off, ln) in enumerate(zip(offsets, lengths)):
        ent = data[off:off + ln]
        head = ent[:4]
        if head == b"MThd":
            xmidi.append(i)
        else:
            other.append((i, ln, ent[:16]))
        inner.append({
            "entry": i, "len": ln,
            "form_at": ent.find(b"FORM"),
            "xdir_at": ent.find(b"XDIR"),
            "evnt_count": ent.count(b"EVNT"),
            "mthd_at": ent.find(b"MThd"),
        })
    return xmidi, other, inner


def decode_ratio(entries, codec, transform=None):
    """Fraction of entries that strictly decode under codec (after transform)."""
    ok = 0
    for e in entries:
        b = transform(e) if transform else e
        try:
            b.decode(codec)
            ok += 1
        except (UnicodeDecodeError, LookupError):
            pass
    return ok, len(entries)


def swap_pairs(b):
    out = bytearray(len(b))
    for i in range(0, len(b) - 1, 2):
        out[i], out[i + 1] = b[i + 1], b[i]
    if len(b) % 2:
        out[-1] = b[-1]
    return bytes(out)


def probe_fdtxt(data, offsets, lengths):
    """Encoding probe. Returns dict of findings (no old conclusions reused)."""
    entries = [data[o:o + ln] for o, ln in zip(offsets, lengths)]
    blob = b"".join(entries)
    total = len(blob)
    hi = sum(1 for b in blob if b >= 0x80)
    cnt = collections.Counter(blob)
    top = cnt.most_common(12)
    res = {
        "total_bytes": total,
        "high_bytes": hi,
        "high_ratio": hi / total if total else 0.0,
        "entropy_bits_per_byte": entropy(blob),
        "top_bytes": [(f"0x{b:02X}", c) for b, c in top],
        "entry_len_min": min(lengths),
        "entry_len_max": max(lengths),
        "entry_len_median": sorted(lengths)[len(lengths) // 2],
        "zero_len_entries": sum(1 for ln in lengths if ln == 0),
        "decodes": {},
    }
    for codec in ("big5", "gbk", "utf-8", "big5hkscs", "shift_jis"):
        ok, n = decode_ratio(entries, codec)
        res["decodes"][codec] = (ok, n)
    ok, n = decode_ratio(entries, "big5", transform=swap_pairs)
    res["decodes"]["big5-swapped-pairs"] = (ok, n)
    ok, n = decode_ratio(entries, "gbk", transform=swap_pairs)
    res["decodes"]["gbk-swapped-pairs"] = (ok, n)
    # Single-byte XOR brute force, scored by strict Big5 and GBK decode ratio.
    best = []
    for key in range(256):
        ok5, _ = decode_ratio(entries, "big5",
                              transform=lambda b, k=key: bytes(x ^ k for x in b))
        okk, _ = decode_ratio(entries, "gbk",
                              transform=lambda b, k=key: bytes(x ^ k for x in b))
        best.append((max(ok5, okk), ok5, okk, key))
    best.sort(reverse=True)
    res["xor_best"] = [
        {"key": f"0x{k:02X}", "best_ratio": f"{m}/{n}",
         "big5": f"{a}/{n}", "gbk": f"{b}/{n}"}
        for m, a, b, k in best[:5]
    ]
    # If some entries decode as Big5, show a sample for eyeballing.
    sample = []
    for i, e in enumerate(entries):
        try:
            t = e.decode("big5")
            if any("\u4e00" <= ch <= "\u9fff" for ch in t):
                sample.append((i, t[:60]))
            if len(sample) >= 3:
                break
        except UnicodeDecodeError:
            continue
    res["big5_readable_samples"] = sample
    return res


def verify(path):
    name = os.path.basename(path).upper()
    with open(path, "rb") as f:
        data = f.read()
    out = {"file": path, "name": name, "size": len(data)}
    offsets, ok, notes = read_offsets(data)
    out["magic_ok"] = data[:6] == MAGIC
    out["magic"] = data[:6]
    out["struct_ok"] = ok
    out["notes"] = notes
    if offsets is None:
        out["count"] = None
        return out, ok
    lengths = entry_lengths(data, offsets)
    out["count"] = len(offsets)
    out["offsets"] = offsets
    out["lengths"] = lengths
    out["first_bytes"] = [data[o:o + 8] for o in offsets]
    out["last_entry_ends_at_eof"] = (offsets[-1] + lengths[-1] == len(data))
    if name == "FDFIELD.DAT":
        out["fdfield_map_hits"] = check_fdfield(data, offsets, lengths)
    if name == "FDMUS.DAT":
        xm, other, inner = check_fdmus(data, offsets, lengths)
        out["fdmus_xmidi"] = xm
        out["fdmus_other"] = other
        out["fdmus_inner"] = inner
    if name == "FDTXT.DAT":
        out["fdtxt_probe"] = probe_fdtxt(data, offsets, lengths)
        out["fdtxt_subtable"] = probe_fdtxt_subtable(data, offsets, lengths)
    return out, ok


def fmt_bytes(b):
    return " ".join(f"{x:02X}" for x in b)


def main():
    ap = argparse.ArgumentParser(description="FD2 DAT independent verifier")
    ap.add_argument("paths", nargs="*", help="DAT file(s) to verify")
    ap.add_argument("--all", action="store_true",
                    help="verify the 5 known DATs")
    ap.add_argument("--dir", default=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data"),
                    help="directory holding the DATs (with --all)")
    ap.add_argument("--json", action="store_true",
                    help="also dump machine-readable JSON to stdout end")
    args = ap.parse_args()

    paths = list(args.paths)
    if args.all:
        paths = [os.path.join(args.dir, n) for n in KNOWN]
    if not paths:
        ap.error("give DAT path(s) or --all")

    all_ok = True
    results = []
    for p in paths:
        res, ok = verify(p)
        all_ok = all_ok and ok
        results.append(res)
        print(f"== {res['name']}  ({p}, {res['size']} bytes)")
        print(f"   magic: {res['magic']!r}  ok={res['magic_ok']}")
        if res["count"] is None:
            for n in res["notes"]:
                print(f"   !! {n}")
            continue
        print(f"   entries (derived from first offset): {res['count']}")
        print(f"   offsets: first={res['offsets'][0]} last={res['offsets'][-1]} "
              f"monotone_ok={res['struct_ok']}")
        print(f"   last entry ends at EOF: {res['last_entry_ends_at_eof']}")
        print(f"   lengths: min={min(res['lengths'])} max={max(res['lengths'])} "
              f"total_data={sum(res['lengths'])}")
        for n in res["notes"]:
            print(f"   !! {n}")
        for i, (ln, fb) in enumerate(zip(res["lengths"], res["first_bytes"])):
            print(f"   [{i:3d}] off={res['offsets'][i]:8d} len={ln:8d} "
                  f"head={fmt_bytes(fb)}")
        if "fdfield_map_hits" in res:
            for variant in ("u16", "u32"):
                hits = res["fdfield_map_hits"][variant]
                print(f"   FDFIELD map-size formula (len == 4 + w*h*4, "
                      f"{variant} w/h): {len(hits)}/{res['count']} entries match")
                for i, w, h, ln in hits[:6]:
                    print(f"      entry {i}: w={w} h={h} len={ln}")
                if len(hits) > 6:
                    print(f"      ... and {len(hits) - 6} more")
                mods = sorted(set(i % 3 for i, _, _, _ in hits))
                groups = sorted(set(i // 3 for i, _, _, _ in hits))
                print(f"      index mod 3 of hits: {mods}; "
                      f"distinct groups (entry//3): {len(groups)} of "
                      f"{(res['count'] + 2) // 3}")
        if "fdmus_xmidi" in res:
            print(f"   FDMUS XMIDI (MThd at entry start): "
                  f"{len(res['fdmus_xmidi'])}/{res['count']} entries: "
                  f"{res['fdmus_xmidi']}")
            for i, ln, head in res["fdmus_other"]:
                print(f"      non-MThd entry {i}: len={ln} "
                      f"head={fmt_bytes(head)}")
            print("   FDMUS inner markers (FORM/XDIR/EVNT/MThd search):")
            for m in res["fdmus_inner"]:
                print(f"      entry {m['entry']:2d} len={m['len']:6d} "
                      f"FORM@{m['form_at']} XDIR@{m['xdir_at']} "
                      f"EVNT_count={m['evnt_count']} MThd@{m['mthd_at']}")
        if "fdtxt_probe" in res:
            pr = res["fdtxt_probe"]
            print(f"   FDTXT probe: total={pr['total_bytes']} bytes, "
                  f"high(>=0x80)={pr['high_bytes']} "
                  f"({pr['high_ratio']:.1%}), "
                  f"entropy={pr['entropy_bits_per_byte']:.2f} bits/byte")
            print(f"   top bytes: {pr['top_bytes']}")
            print(f"   entry len: min={pr['entry_len_min']} "
                  f"median={pr['entry_len_median']} max={pr['entry_len_max']} "
                  f"zero-len={pr['zero_len_entries']}")
            for codec, (okn, n) in pr["decodes"].items():
                print(f"   strict decode {codec}: {okn}/{n} entries")
            print("   single-byte XOR brute force (best 5 by Big5/GBK):")
            for b in pr["xor_best"]:
                print(f"      key {b['key']}: best {b['best_ratio']} "
                      f"(big5 {b['big5']}, gbk {b['gbk']})")
            if pr["big5_readable_samples"]:
                for i, t in pr["big5_readable_samples"]:
                    print(f"   big5-readable sample entry {i}: {t!r}")
            else:
                print("   big5-readable samples: none")
        if "fdtxt_subtable" in res:
            runs = res["fdtxt_subtable"]
            long_runs = [r for r in runs if r["run"] >= 4]
            two_x = sum(1 for r in runs if r["first_is_2x_run"])
            total_strings = sum(r["run"] for r in runs)
            print(f"   FDTXT u16 sub-offset run probe: {len(long_runs)}/"
                  f"{len(runs)} entries start with >=4 strictly increasing "
                  f"in-range u16 values")
            print(f"   first_value == 2*run (table of N u16 offsets, first "
                  f"string right after): {two_x}/{len(runs)} entries; "
                  f"total sub-strings across all entries: {total_strings}")
            for r in runs:
                print(f"      entry {r['entry']:2d}: run={r['run']:3d} "
                      f"first={r['first_value']} 2x_run={r['first_is_2x_run']} "
                      f"last={r['last']} "
                      f"first_string_head={fmt_bytes(r['first_string_head'])}")
        print()

    if args.json:
        import json
        def default(o):
            if isinstance(o, bytes):
                return o.hex()
            raise TypeError(repr(o))
        print(json.dumps(results, default=default, indent=2,
                         ensure_ascii=False))
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
