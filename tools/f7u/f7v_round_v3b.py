#!/usr/bin/env python3
"""V3b: repeat V3 (END x6) then read hero HP from the status window.
END flow (U9-proven): Return -> Down -> Return -> Left -> Return; enemy
phase ~28s per turn. After turn 7 map: Down (cursor onto hero) -> Return
(status) -> shot. Verifies HP unchanged (029) after 6 enemy phases.
Shots: f7v-v3b-* (+ -strict)."""
import sys, time
sys.path.insert(0, '/home/hatch/workspace/fd2_x86/tools/f7u')
from f7v_drive import *

def end_turn(tag):
    key('Return', 1.5); shot(f'f7v-v3b-{tag}-menua')
    key('Down', 1.0)
    key('Return', 1.5)
    key('Left', 1.0)
    key('Return', 2.0)
    time.sleep(6); shot(f'f7v-v3b-{tag}-e1')
    time.sleep(8); shot(f'f7v-v3b-{tag}-e2')
    time.sleep(8); shot(f'f7v-v3b-{tag}-e3')
    time.sleep(6); shot(f'f7v-v3b-{tag}-p1')

p = launch('v3b')
try:
    to_map('v3b')
    for t in range(1, 7):
        end_turn(f't{t}')
    key('Down', 1.0); shot('f7v-v3b-hero-d1')
    key('Return', 1.5); shot('f7v-v3b-hero-status')
    time.sleep(2); shot('f7v-v3b-hero-status2')
    names = []
    for t in range(1, 7):
        names += [f'f7v-v3b-t{t}-menua', f'f7v-v3b-t{t}-e1', f'f7v-v3b-t{t}-e2',
                  f'f7v-v3b-t{t}-e3', f'f7v-v3b-t{t}-p1']
    names = ['f7v-v3b-map'] + names + ['f7v-v3b-hero-d1', 'f7v-v3b-hero-status',
                                        'f7v-v3b-hero-status2']
    for a, b in zip(names, names[1:]):
        log(f'DIFF {a} -> {b} = {diff(a, b)} px')
finally:
    kill_dosbox(p)
log('ROUND V3B DONE')
