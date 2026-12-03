#!/usr/bin/env python3
"""Round X4 (f7x): F7 DAMAGE capture -- burst-capture damage numbers.

Reproduces X3 turns 1-3 (L walks (9,17)->(8,12)->(8,10)), then in turn 3
L attacks the adjacent enemy with a <1s-interval burst (KBURST: Return
trigger + rapid raw `import` frames, strict-converted afterwards).
Then pauses for plan files for turns 4+ (other friendlies attack).
Plan directives: KEY <k> [wait] | SHOT <name> | SLEEP <s> |
  BURST <prefix> [n] | KBURST <key> <prefix> [n]
Log: logs/2026-12-03-f7-complete.log. No email. Own-pid kill only.
"""
import sys, time, os, subprocess, hashlib
sys.path.insert(0, '/home/hatch/workspace/fd2_x86/tools/f7u')
from f7x_drive98 import *

def burst(prefix, n=20, gap=0.10):
    """Rapid raw captures, then strict-convert. Returns list of strict names."""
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
    log(f'X4 {tag} -- WAITING FOR PLAN FILE {planf} (timeout {timeout}s)')
    t0 = time.time()
    while time.time() - t0 < timeout:
        if os.path.exists(planf):
            log(f'X4 {tag} PLAN FILE FOUND -- executing')
            break
        time.sleep(5)
    else:
        log(f'X4 {tag} WAIT TIMEOUT -- {"ending round" if required else "skipping (optional)"}')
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
    log(f'X4 {tag} DONE')
    return shots

log('=== ROUND X4 START: F7 DAMAGE capture (burst <1s/frame) ===')
log('X4 plan: turn1 L->(8,12), turn2 L->(8,10), turn3 L attacks adjacent enemy w/ burst, then turns 4+ other friendlies attack w/ burst')
log('X4 env: rea 7.0.0 reinstalled (npm i -g rea-agents@latest, was missing after VM replace); dosbox-x/xdotool/imagemagick present; Xvfb :98 pid 2779 running; orig FD2.EXE sha verified 8f4fdf4a...')
log('X4 formula baseline (FUN_0002f7b6, decompile-menu4): hit iff rand%100 < HIT-EV; dmg=((AP-DP)*9)/10 + rand%(dmg/9), floor 0; crit iff rand%100 < table[unit+0x20 - 1] (eff: hero5 u1:3 L:3 u3:0 u4:3 u5:5 u6:5 soldier:0) -> DP halved; terrain: AP +5% grass / -5% tree, DP +10% tree (tables obj2 0x1a12/0x1a2a verified); counter iff dist==1 and target weapon byte0xb==1 (all except u5)')

p = launch('x4')
try:
    to_map('x4')  # f7x-x4-map
    run_plan('/tmp/f7x-x4-planA.txt', 'PHASE A (turn 1)')
    run_plan('/tmp/f7x-x4-planB.txt', 'PHASE B (turn 2)')
    run_plan('/tmp/f7x-x4-planC.txt', 'PHASE C (turn 3 L attack burst)')
    run_plan('/tmp/f7x-x4-planC2.txt', 'PHASE C2 (turn 3 END + enemy watch)')
    run_plan('/tmp/f7x-x4-planD.txt', 'PHASE D (turn 4 attacks)')
    run_plan('/tmp/f7x-x4-planE.txt', 'PHASE E (turn 5 attacks)', timeout=900, required=False)
finally:
    kill_dosbox(p)
log('ROUND X4 DONE')
