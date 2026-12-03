#!/usr/bin/env python3
"""Map objdump calls onto Ghidra function bodies (F3 input-path hunt).

For every Ghidra function, list call targets of interest:
  0x382e9 DPMI INT31 AX=0300 wrapper, 0x3f113 (its worker),
  0x4e98d blitter, 0x4e8d3 blitter variant, 0x3f1ed vsync wait,
  0x4e31c palette cycler, 0x468cb trampoline-dispatch helper,
  0x3ebb4 PIT programming.
Prints functions calling >=1 of these, with counts.
"""
import re
import sys

FUN_RE = re.compile(r'^([0-9a-f]{8}) (FUN_[0-9a-f]+) [0-9a-f]{8} ([0-9a-f]{8})')
CALL_RE = re.compile(r'^\s+([0-9a-f]+):\t.*\bcall\s+0x([0-9a-f]+)')

funcs = []
with open('/home/hatch/workspace/fd2_x86/analysis/ghidra-functions-2026-12-02.txt') as f:
    for line in f:
        m = FUN_RE.match(line)
        if m:
            funcs.append((int(m.group(1), 16), m.group(2), int(m.group(3), 16)))
funcs.sort()
print('# functions: %d' % len(funcs), file=sys.stderr)

TARGETS = {0x382e9: 'DPMI-wrap', 0x3f113: 'DPMI-0300', 0x4e98d: 'blit',
           0x4e8d3: 'blit-var', 0x3f1ed: 'vsync', 0x4e31c: 'cycler',
           0x468cb: 'tramp-dispatch', 0x3ebb4: 'PIT', 0x383f1: 'vsync-caller?'}

# parse objdump calls: (site_addr, target)
calls = []
with open('/home/hatch/workspace/fd2_x86/analysis/objdump-obj1-2026-12-02.txt') as f:
    for line in f:
        m = CALL_RE.match(line)
        if m:
            calls.append((int(m.group(1), 16), int(m.group(2), 16)))
print('# call instructions: %d' % len(calls), file=sys.stderr)


def containing(addr):
    # binary search
    lo, hi = 0, len(funcs) - 1
    while lo <= hi:
        mid = (lo + hi) // 2
        s, name, e = funcs[mid]
        if s <= addr <= e:
            return name, s
        if addr < s:
            hi = mid - 1
        else:
            lo = mid + 1
    return None, None


from collections import defaultdict
per_func = defaultdict(lambda: defaultdict(list))
for site, tgt in calls:
    if tgt in TARGETS:
        fn, fs = containing(site)
        if fn:
            per_func[(fn, fs)][tgt].append(site)

for (fn, fs) in sorted(per_func, key=lambda x: x[1]):
    parts = []
    for tgt in sorted(per_func[(fn, fs)]):
        sites = per_func[(fn, fs)][tgt]
        parts.append('%s x%d @%s' % (TARGETS[tgt], len(sites),
                                     ','.join('0x%x' % s for s in sites)))
    print('0x%05x %-16s %s' % (fs, fn, '; '.join(parts)))
