#!/usr/bin/env python3
"""V1b: hero walk test to (11,14). Hero p1 cursor starts at (10,14);
Right once -> (11,14) (task-suggested open grass tile, 2 from hero).
Confirm, watch for walk (Case C) vs p2-mode-0 vs cancel.
Then Up+Return in p2 (attack probe), Esc x3.
Shots: f7v-v1b-* (+ -strict)."""
import sys, time
sys.path.insert(0, '/home/hatch/workspace/fd2_x86/tools/f7u')
from f7v_drive import *

p = launch('v1b')
try:
    to_map('v1b')
    key('Down', 1.0); shot('f7v-v1b-d1')
    key('Return', 1.5); shot('f7v-v1b-status')
    key('Up', 1.0); shot('f7v-v1b-up1')
    key('Return', 1.5); shot('f7v-v1b-p1')
    key('Right', 1.0); shot('f7v-v1b-p1r1')
    key('Return', 1.0); shot('f7v-v1b-conf1')
    time.sleep(2); shot('f7v-v1b-conf2')
    time.sleep(3); shot('f7v-v1b-conf3')
    time.sleep(3); shot('f7v-v1b-conf4')
    key('Up', 1.0); shot('f7v-v1b-p2up')
    key('Return', 1.5); shot('f7v-v1b-p2ret')
    time.sleep(2); shot('f7v-v1b-p2ret2')
    key('Escape', 1.0); shot('f7v-v1b-e1')
    key('Escape', 1.0); shot('f7v-v1b-e2')
    key('Escape', 1.0); shot('f7v-v1b-e3')
    names = ['f7v-v1b-map', 'f7v-v1b-d1', 'f7v-v1b-status', 'f7v-v1b-up1', 'f7v-v1b-p1',
             'f7v-v1b-p1r1', 'f7v-v1b-conf1', 'f7v-v1b-conf2', 'f7v-v1b-conf3',
             'f7v-v1b-conf4', 'f7v-v1b-p2up', 'f7v-v1b-p2ret', 'f7v-v1b-p2ret2',
             'f7v-v1b-e1', 'f7v-v1b-e2', 'f7v-v1b-e3']
    for a, b in zip(names, names[1:]):
        log(f'DIFF {a} -> {b} = {diff(a, b)} px')
        diffbox(a, b)
finally:
    kill_dosbox(p)
log('ROUND V1B DONE')
