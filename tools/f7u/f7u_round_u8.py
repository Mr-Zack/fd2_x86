#!/usr/bin/env python3
"""Round U8: member L attack attempt v4. p1 cursor starts at (9,15).
Move Down,Down,Down to (9,18) (passing own tile (9,16) and enemy (9,17)),
confirm (9,18) -> hopefully walk + p2 mode 1, attack from adjacent to enemy L."""
import sys, time
sys.path.insert(0, '/home/hatch/workspace/fd2_x86/tools/f7u')
from f7u_drive import *

p = launch('u8')
try:
    to_map('u8')
    key('Left', 1.0); shot('f7u-u8-l1')
    key('Down', 1.0); shot('f7u-u8-d1')
    key('Down', 1.0); shot('f7u-u8-d2')
    key('Return', 1.5); shot('f7u-u8-status')
    key('Up', 1.0); shot('f7u-u8-up1')
    key('Return', 1.5); shot('f7u-u8-p1')
    key('Down', 1.0); shot('f7u-u8-p1d1')
    key('Down', 1.0); shot('f7u-u8-p1d2')
    key('Down', 1.0); shot('f7u-u8-p1d3')
    key('Return', 2.5); shot('f7u-u8-p2')
    time.sleep(2); shot('f7u-u8-p2b')
    key('Up', 1.0); shot('f7u-u8-p2up')
    key('Return', 1.5); shot('f7u-u8-p2ret')
    time.sleep(2); shot('f7u-u8-p2ret2')
    key('Up', 1.0); shot('f7u-u8-tgt1')
    key('Return', 1.5); shot('f7u-u8-tgtret')
    time.sleep(3); shot('f7u-u8-c1')
    time.sleep(4); shot('f7u-u8-c2')
    time.sleep(5); shot('f7u-u8-c3')
    key('Escape', 1.0); shot('f7u-u8-e1')
    key('Escape', 1.0); shot('f7u-u8-e2')
    key('Escape', 1.0); shot('f7u-u8-e3')
    names = ['f7u-u8-map', 'f7u-u8-l1', 'f7u-u8-d1', 'f7u-u8-d2', 'f7u-u8-status',
             'f7u-u8-up1', 'f7u-u8-p1', 'f7u-u8-p1d1', 'f7u-u8-p1d2', 'f7u-u8-p1d3',
             'f7u-u8-p2', 'f7u-u8-p2b', 'f7u-u8-p2up', 'f7u-u8-p2ret', 'f7u-u8-p2ret2',
             'f7u-u8-tgt1', 'f7u-u8-tgtret', 'f7u-u8-c1', 'f7u-u8-c2', 'f7u-u8-c3',
             'f7u-u8-e1', 'f7u-u8-e2', 'f7u-u8-e3']
    for a, b in zip(names, names[1:]):
        log(f'DIFF {a} -> {b} = {diff(a, b)} px')
finally:
    kill_dosbox(p)
log('ROUND U8 DONE')
