#!/usr/bin/env python3
"""V3c: END x6 (same flow as V3), then Esc-cycle status sweep over friendly
units to find the hero and read HP. Per unit: Escape (map cycle to next unit)
-> Return (status window) -> shot -> Escape (back to map). 7 sweeps cover all
7 friendlies. One status window will be hero LV.05 HP 029/029 if unharmed.
Shots: f7v-v3c-* (+ -strict)."""
import sys, time
sys.path.insert(0, '/home/hatch/workspace/fd2_x86/tools/f7u')
from f7v_drive import *

def end_turn(tag):
    key('Return', 1.5)
    key('Down', 1.0)
    key('Return', 1.5)
    key('Left', 1.0)
    key('Return', 2.0)
    time.sleep(28)
    shot(f'f7v-v3c-{tag}-p1')

p = launch('v3c')
try:
    to_map('v3c')
    for t in range(1, 7):
        end_turn(f't{t}')
    for i in range(1, 8):
        key('Escape', 1.0); shot(f'f7v-v3c-s{i}-cyc')
        key('Return', 1.5); shot(f'f7v-v3c-s{i}-status')
        key('Escape', 1.0); shot(f'f7v-v3c-s{i}-back')
    names = [f'f7v-v3c-t{t}-p1' for t in range(1, 7)]
    for i in range(1, 8):
        names += [f'f7v-v3c-s{i}-cyc', f'f7v-v3c-s{i}-status', f'f7v-v3c-s{i}-back']
    names = ['f7v-v3c-map'] + names
    for a, b in zip(names, names[1:]):
        log(f'DIFF {a} -> {b} = {diff(a, b)} px')
finally:
    kill_dosbox(p)
log('ROUND V3C DONE')
