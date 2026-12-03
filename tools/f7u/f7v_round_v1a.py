#!/usr/bin/env python3
"""V1a: p1 cursor travel test (member L). p1 cursor starts at (9,15).
Press Left x5 with a shot after each: does the cursor travel freely west
(9,15)->(8,15)->(7,15)->(6,15)->(5,15)->(4,15), or stop after 1 step
(ring-limited adjacent selector)? Then Return = confirm far west tile,
watch for walk animation (Case C) vs p2-mode-0 vs cancel-to-map.
Shots: f7v-v1a-* (+ -strict)."""
import sys, time
sys.path.insert(0, '/home/hatch/workspace/fd2_x86/tools/f7u')
from f7v_drive import *

p = launch('v1a')
try:
    to_map('v1a')
    key('Left', 1.0); shot('f7v-v1a-l1')
    key('Down', 1.0); shot('f7v-v1a-d1')
    key('Down', 1.0); shot('f7v-v1a-d2')
    key('Return', 1.5); shot('f7v-v1a-status')
    key('Up', 1.0); shot('f7v-v1a-up1')
    key('Return', 1.5); shot('f7v-v1a-p1')
    for i in range(1, 6):
        key('Left', 1.0); shot(f'f7v-v1a-p1l{i}')
    key('Return', 1.0); shot('f7v-v1a-conf1')
    time.sleep(2); shot('f7v-v1a-conf2')
    time.sleep(3); shot('f7v-v1a-conf3')
    time.sleep(3); shot('f7v-v1a-conf4')
    key('Escape', 1.0); shot('f7v-v1a-e1')
    key('Escape', 1.0); shot('f7v-v1a-e2')
    key('Escape', 1.0); shot('f7v-v1a-e3')
    names = ['f7v-v1a-map', 'f7v-v1a-l1', 'f7v-v1a-d1', 'f7v-v1a-d2', 'f7v-v1a-status',
             'f7v-v1a-up1', 'f7v-v1a-p1', 'f7v-v1a-p1l1', 'f7v-v1a-p1l2', 'f7v-v1a-p1l3',
             'f7v-v1a-p1l4', 'f7v-v1a-p1l5', 'f7v-v1a-conf1', 'f7v-v1a-conf2',
             'f7v-v1a-conf3', 'f7v-v1a-conf4', 'f7v-v1a-e1', 'f7v-v1a-e2', 'f7v-v1a-e3']
    for a, b in zip(names, names[1:]):
        log(f'DIFF {a} -> {b} = {diff(a, b)} px')
        diffbox(a, b)
finally:
    kill_dosbox(p)
log('ROUND V1A DONE')
