#!/usr/bin/env python3
"""Check the port's hud= trace against the measured probe sides.

Replays each probe sequence file through the port (--map 3
--move-sequence) and compares the trace hud value at every shot step
with the measured side from /tmp/hudfix/probe-table.csv.
"""
import csv, re, subprocess, sys

BIN = "/home/hatch/workspace/fd2_x86/build/fd2x86"
sys.path.insert(0, "/tmp/hudfix")
from analyze import step

exp = {r["label"]: r["side"] for r in
       csv.DictReader(open("/tmp/hudfix/probe-table.csv"))}


def check(seqfile):
    keys, shots = [], {}  # shots: step index -> label
    state = (10, 15, 96, 240)
    n = 0
    for line in open(seqfile):
        kind, arg = line.split()
        if kind == "K":
            keys.append(arg)
            state = step(state, arg)
            n += 1
        else:
            shots[n] = arg
    cmd = [BIN, "--map", "3", "--no-window", "--dump-steps",
           "/tmp/hudfix/port-check", "--move-sequence", ",".join(keys)]
    p = subprocess.run(cmd, capture_output=True, text=True,
                       cwd="/home/hatch/workspace/fd2_x86")
    assert p.returncode == 0, (p.stdout, p.stderr)
    trace = {}
    for line in p.stdout.splitlines():
        m = re.match(r"fd2x86: map step (\d+): key=(\S+) cursor=\((\d+),(\d+)\) "
                     r"cam=\((\d+),(\d+)\) hud=([LR])", line)
        if m:
            trace[int(m.group(1))] = m.group(7)
    # step 0 (initial) has no trace line; the port prints step 0 too?
    # accept_f4 parses steps 0..N from the trace, so step 0 exists.
    bad, total = [], 0
    for st, label in sorted(shots.items()):
        if label not in exp:
            continue
        total += 1
        got = trace.get(st)
        if got != exp[label]:
            bad.append((label, st, exp[label], got))
    print("%s: %d compared, %d mismatches" % (seqfile, total, len(bad)))
    for b in bad[:15]:
        print("   ", b)
    return len(bad)


if __name__ == "__main__":
    n = 0
    for f in ("/tmp/hudfix/seqA.txt", "/tmp/hudfix/seqB.txt"):
        n += check(f)
    print("TOTAL mismatches:", n)
