#!/usr/bin/env python3
"""Round U14: movement test - can a unit WALK (Case C)? Member L, p1 cursor
starts at (9,15). Confirm (9,13) [Up,Up] - open grass 2 north, in range.
Watch for walk animation, then p2 state."""
import sys, time
sys.path.insert(0, '/home/hatch/workspace/fd2_x86/tools/f7u')
from f7u_drive import *

p = launch('u14')
try:
    to_map('u14')
    key('Left', 1.0); shot('f7u-u14-l1')
    key('Down', 1.0); shot('f7u-u14-d1')
    key('Down', 1.0); shot('f7u-u14-d2')
    key('Return', 1.5); shot('f7u-u14-status')
    key('Up', 1.0); shot('f7u-u14-up1')
    key('Return', 1.5); shot('f7u-u14-p1')
    key('Up', 1.0); shot('f7u-u14-p1u1')
    key('Up', 1.0); shot('f7u-u14-p1u2')
    key('Return', 1.0); shot('f7u-u14-walk1')
    time.sleep(2); shot('f7u-u14-walk2')
    time.sleep(2); shot('f7u-u14-walk3')
    time.sleep(2); shot('f7u-u14-p2')
    key('Up', 1.0); shot('f7u-u14-p2up')
    key('Return', 1.5); shot('f7u-u14-p2ret')
    time.sleep(2); shot('f7u-u14-p2ret2')
    key('Escape', 1.0); shot('f7u-u14-e1')
    key('Escape', 1.0); shot('f7u-u14-e2')
    key('Escape', 1.0); shot('f7u-u14-e3')
    names = ['f7u-u14-map', 'f7u-u14-l1', 'f7u-u14-d1', 'f7u-u14-d2', 'f7u-u14-status',
             'f7u-u14-up1', 'f7u-u14-p1', 'f7u-u14-p1u1', 'f7u-u14-p1u2', 'f7u-u14-walk1',
             'f7u-u14-walk2', 'f7u-u14-walk3', 'f7u-u14-p2', 'f7u-u14-p2up', 'f7u-u14-p2ret',
             'f7u-u14-p2ret2', 'f7u-u14-e1', 'f7u-u14-e2', 'f7u-u14-e3']
    for a, b in zip(names, names[1:]):
        log(f'DIFF {a} -> {b} = {diff(a, b)} px')
finally:
    kill_dosbox(p)
log('ROUND U14 DONE')
