#!/usr/bin/env python3
"""Round U5a: member L attack attempt, corrected per U4 lesson:
confirm an EMPTY tile in p1 (do NOT confirm own tile), then Up+Return in p2.
Stops at target selection so the cursor position can be read from the frame."""
import sys, time
sys.path.insert(0, '/home/hatch/workspace/fd2_x86/tools/f7u')
from f7u_drive import *

p = launch('u5a')
try:
    to_map('u5a')
    key('Left', 1.0); shot('f7u-u5a-l1')
    key('Down', 1.0); shot('f7u-u5a-d1')
    key('Down', 1.0); shot('f7u-u5a-d2')
    key('Return', 1.5); shot('f7u-u5a-status')
    key('Up', 1.0); shot('f7u-u5a-up1')
    key('Return', 1.5); shot('f7u-u5a-p1')
    key('Return', 1.5); shot('f7u-u5a-p2')
    key('Up', 1.0); shot('f7u-u5a-p2up')
    key('Return', 1.5); shot('f7u-u5a-p2ret')
    time.sleep(2); shot('f7u-u5a-p2ret2')
    names = ['f7u-u5a-map', 'f7u-u5a-l1', 'f7u-u5a-d1', 'f7u-u5a-d2', 'f7u-u5a-status',
             'f7u-u5a-up1', 'f7u-u5a-p1', 'f7u-u5a-p2', 'f7u-u5a-p2up', 'f7u-u5a-p2ret',
             'f7u-u5a-p2ret2']
    for a, b in zip(names, names[1:]):
        log(f'DIFF {a} -> {b} = {diff(a, b)} px')
finally:
    kill_dosbox(p)
log('ROUND U5A DONE')
