#!/usr/bin/env python3
"""V3: enemy-AI long observation. Fresh launch, END x6 (U9-proven flow:
map Return (menu A) -> Down (END) -> Return (dialog) -> Left (YES) -> Return).
Enemy phase ~15-20s; 3 shots per turn (+6s/+14s/+22s) to catch any enemy
approach/attack/combat, + player-phase map shot (+28s). Watch HUD HP
(hero 029) and southern enemy positions each turn.
Shots: f7v-v3-* (+ -strict)."""
import sys, time
sys.path.insert(0, '/home/hatch/workspace/fd2_x86/tools/f7u')
from f7v_drive import *

def end_turn(tag):
    key('Return', 1.5); shot(f'f7v-v3-{tag}-menua')
    key('Down', 1.0); shot(f'f7v-v3-{tag}-end')
    key('Return', 1.5); shot(f'f7v-v3-{tag}-dlg')
    key('Left', 1.0); shot(f'f7v-v3-{tag}-yes')
    key('Return', 2.0); shot(f'f7v-v3-{tag}-go')
    time.sleep(6); shot(f'f7v-v3-{tag}-e1')
    time.sleep(8); shot(f'f7v-v3-{tag}-e2')
    time.sleep(8); shot(f'f7v-v3-{tag}-e3')
    time.sleep(6); shot(f'f7v-v3-{tag}-p1')

p = launch('v3')
try:
    to_map('v3')
    for t in range(1, 7):
        end_turn(f't{t}')
    names = []
    for t in range(1, 7):
        names += [f'f7v-v3-t{t}-menua', f'f7v-v3-t{t}-end', f'f7v-v3-t{t}-dlg',
                  f'f7v-v3-t{t}-yes', f'f7v-v3-t{t}-go', f'f7v-v3-t{t}-e1',
                  f'f7v-v3-t{t}-e2', f'f7v-v3-t{t}-e3', f'f7v-v3-t{t}-p1']
    names = ['f7v-v3-map'] + names
    for a, b in zip(names, names[1:]):
        log(f'DIFF {a} -> {b} = {diff(a, b)} px')
finally:
    kill_dosbox(p)
log('ROUND V3 DONE')
