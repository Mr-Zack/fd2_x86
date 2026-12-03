#!/usr/bin/env python3
"""Round W1 (f7w): row-19 BFS discriminator H4 vs H5.

Fresh-copy flow via f7u_drive (copy + diff -r + EXE SHA check, copy only).
Sequence: CONTINUE -> map (cursor (10,15), cam (96,240)) -> Down x3 to
(10,18) [cam should roll to (96,288), rows 12-19 visible] -> Up x1 to
(10,17) [cam should STAY (96,288), cursor vrow 5] -> Return = u1 status
window (non-hero friendly) -> shots. Then close, Down to (10,18),
Return = u6 status window (control). Shots prefixed f7w-w1-.
Log: logs/2026-12-03-f7-bfs-north.log (override of f7w_drive98.LOGF).
No email. No src/ changes. No damage-formula work.
"""
import sys, time
sys.path.insert(0, '/home/hatch/workspace/fd2_x86/tools/f7u')
import f7w_drive98
f7w_drive98.LOGF = '/home/hatch/workspace/fd2_x86/logs/2026-12-03-f7-bfs-north.log'
from f7w_drive98 import *

log('ROUND W1 START: row-19 H4/H5 discriminator (u1 status @ cam 96,288 expected)')

p = launch('w1')
try:
    to_map('w1')  # f7w-w1-map
    key('Down', 1.0); shot('f7w-w1-d1')   # cursor (10,16)
    key('Down', 1.0); shot('f7w-w1-d2')   # cursor (10,17)
    key('Down', 1.0); shot('f7w-w1-d3')   # cursor (10,18), cam -> (96,288)?
    key('Up', 1.0); shot('f7w-w1-u1')     # cursor (10,17), cam should stay 288
    key('Return', 1.5); shot('f7w-w1-u1-status')   # u1 status window + blob
    time.sleep(2); shot('f7w-w1-u1-status2')       # repeat (time variance)
    key('Return', 1.0); shot('f7w-w1-back-map')    # close status -> map
    key('Down', 1.0); shot('f7w-w1-d4')   # cursor (10,18)
    key('Return', 1.5); shot('f7w-w1-u6-status')   # u6 status window (control)
    time.sleep(2); shot('f7w-w1-u6-status2')
    key('Return', 1.0); shot('f7w-w1-back-map2')
    names = ['f7w-w1-map', 'f7w-w1-d1', 'f7w-w1-d2', 'f7w-w1-d3', 'f7w-w1-u1',
             'f7w-w1-u1-status', 'f7w-w1-u1-status2', 'f7w-w1-back-map',
             'f7w-w1-d4', 'f7w-w1-u6-status', 'f7w-w1-u6-status2',
             'f7w-w1-back-map2']
    for a, b in zip(names, names[1:]):
        log(f'DIFF {a} -> {b} = {diff(a, b)} px')
finally:
    kill_dosbox(p)
log('ROUND W1 DONE')
