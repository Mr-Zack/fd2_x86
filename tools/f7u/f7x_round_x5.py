#!/usr/bin/env python3
"""Round X5 (f7x): F7 DAMAGE precise capture -- L attacks full-HP soldier (8,8) HP70.

Reproduces X3/X4 turns 1-2 (L (9,17)->(8,12)->(8,10)), turn 3 probes enemies,
then attacks a FULL-HP soldier so post-combat HP is precisely readable
(formula predicts non-crit 40-43 -> HP 27-30; crit 46-50 -> HP 20-24).
Attack split into two plan files: planC = probe + enter target select (shot atk1);
planC2 = target cycling (decided after viewing atk1) + KBURST + post-combat reads.
Then planD = END + enemy watch + turn-4 probe (AI fitting + 2nd sample setup);
planE = turn-4 second attack (optional); planF = END + turn-5 probe (optional).
Plan directives: KEY <k> [wait] | SHOT <name> | SLEEP <s> | BURST <prefix> [n] | KBURST <key> <prefix> [n]
Log: logs/2026-12-03-f7-complete.log. No email. Own-pid kill only. Display :98.
"""
import sys, time, os, subprocess, hashlib
sys.path.insert(0, '/home/hatch/workspace/fd2_x86/tools/f7u')
from f7x_drive98 import *

def burst(prefix, n=20, gap=0.10):
    import numpy as np
    from PIL import Image
    raws = []
    t0 = time.time()
    for i in range(n):
        raw = os.path.join(V, f'{prefix}-b{i:02d}.png')
        subprocess.run(['import', '-window', 'root', raw], check=True)
        raws.append(raw)
        time.sleep(gap)
    log(f'BURST {prefix} n={n} wall={time.time()-t0:.2f}s avg={(time.time()-t0)/n:.2f}s/frame')
    names = []
    for i, raw in enumerate(raws):
        name = f'{prefix}-b{i:02d}'
        s = strict(raw, os.path.join(V, name + '-strict.png'))
        md5 = hashlib.md5(open(s, 'rb').read()).hexdigest()[:12]
        log(f'BURSTFRAME {name} strict-md5={md5}')
        names.append(name)
    for a, b in zip(names, names[1:]):
        d = diff(a, b)
        if d is not None and d != 0:
            log(f'BURSTDIFF {a} -> {b} = {d} px')
    return names

def run_plan(planf, tag, timeout=1500, required=True):
    log(f'X5 {tag} -- WAITING FOR PLAN FILE {planf} (timeout {timeout}s)')
    t0 = time.time()
    while time.time() - t0 < timeout:
        if os.path.exists(planf):
            log(f'X5 {tag} PLAN FILE FOUND -- executing')
            break
        time.sleep(5)
    else:
        log(f'X5 {tag} WAIT TIMEOUT -- {"ending round" if required else "skipping (optional)"}')
        if required:
            raise SystemExit(0)
        return []
    shots = []
    lines = [l.strip() for l in open(planf) if l.strip() and not l.strip().startswith('#')]
    for ln in lines:
        parts = ln.split()
        if parts[0] == 'KEY':
            k = parts[1]; w = float(parts[2]) if len(parts) > 2 else 1.0
            key(k, w)
        elif parts[0] == 'SHOT':
            shot(parts[1]); shots.append(parts[1])
        elif parts[0] == 'SLEEP':
            s = float(parts[1]); log(f'SLEEP {s}s'); time.sleep(s)
        elif parts[0] == 'BURST':
            burst(parts[1], int(parts[2]) if len(parts) > 2 else 20)
        elif parts[0] == 'KBURST':
            k = parts[1]; prefix = parts[2]; n = int(parts[3]) if len(parts) > 3 else 20
            key(k, 0.05)
            burst(prefix, n)
        else:
            log(f'PLAN SKIP unknown line: {ln}')
    for a, b in zip(shots, shots[1:]):
        log(f'DIFF {a} -> {b} = {diff(a, b)} px')
        diffbox(a, b)
    log(f'X5 {tag} DONE')
    return shots

log('=== ROUND X5 START: F7 DAMAGE precise capture (L vs full-HP soldier HP70) ===')
log('X5 plan: turn1 L->(8,12), turn2 L->(8,10), turn3 probe + L attacks full-HP soldier (8,8) HP70 w/ burst, post-combat precise HP read; turn4 2nd sample attempt; enemy positions each turn for AI fitting')
log('X5 env: rea/dosbox-x/xdotool/imagemagick present; Xvfb :98 pid 2779 running; orig FD2.EXE sha verified 8f4fdf4a...; p2 submit single-step confirm (X4 planE lesson); probe target tile before walking')
log('X5 formula baseline (FUN_0002f7b6): hit iff rand%100 < HIT-EV; dmg=((AP-DP)*9)/10 + rand%(dmg/9); crit (L 3%) halves DP; terrain grass AP+5%/DP+0%; L AP56->58 vs soldier DP13: non-crit 40-43 -> HP70->27-30; crit 46-50 -> HP 20-24; counter soldier AP55 vs L DP30 -> 22-23 if target survives at dist 1')

p = launch('x5')
try:
    to_map('x5')  # f7x-x5-map
    run_plan('/tmp/f7x-x5-planA.txt', 'PHASE A (turn 1)')
    run_plan('/tmp/f7x-x5-planB.txt', 'PHASE B (turn 2)')
    run_plan('/tmp/f7x-x5-planC.txt', 'PHASE C (turn 3 probe + target select)')
    run_plan('/tmp/f7x-x5-planC2.txt', 'PHASE C2 (turn 3 attack burst + post reads)')
    run_plan('/tmp/f7x-x5-planD.txt', 'PHASE D (turn 3 END + enemy watch + turn 4 probe)')
    run_plan('/tmp/f7x-x5-planE.txt', 'PHASE E (turn 4 second sample)', timeout=900, required=False)
    run_plan('/tmp/f7x-x5-planF.txt', 'PHASE F (turn 4 END + turn 5 probe)', timeout=900, required=False)
finally:
    kill_dosbox(p)
log('ROUND X5 DONE')
