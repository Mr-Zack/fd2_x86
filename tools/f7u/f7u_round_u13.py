#!/usr/bin/env python3
"""Round U13: member R (11,16) p2 probe, clean turn-1 state.
Path: map -> Right,Down,Down (member R) -> Return (status) -> Up -> Return (p1)
-> Return (p2) -> screenshot -> Up -> Return -> screenshot."""
import sys, time
sys.path.insert(0, '/home/hatch/workspace/fd2_x86/tools/f7u')
from f7u_drive import *

p = launch('u13')
try:
    to_map('u13')
    key('Right', 1.0); shot('f7u-u13-r1')
    key('Down', 1.0); shot('f7u-u13-d1')
    key('Down', 1.0); shot('f7u-u13-d2')
    key('Return', 1.5); shot('f7u-u13-status')
    key('Up', 1.0); shot('f7u-u13-up1')
    key('Return', 1.5); shot('f7u-u13-p1')
    key('Return', 1.5); shot('f7u-u13-p2')
    key('Up', 1.0); shot('f7u-u13-p2up')
    key('Return', 1.5); shot('f7u-u13-p2ret')
    time.sleep(2); shot('f7u-u13-p2ret2')
    key('Escape', 1.0); shot('f7u-u13-e1')
    key('Escape', 1.0); shot('f7u-u13-e2')
    key('Escape', 1.0); shot('f7u-u13-e3')
    names = ['f7u-u13-map', 'f7u-u13-r1', 'f7u-u13-d1', 'f7u-u13-d2', 'f7u-u13-status',
             'f7u-u13-up1', 'f7u-u13-p1', 'f7u-u13-p2', 'f7u-u13-p2up', 'f7u-u13-p2ret',
             'f7u-u13-p2ret2', 'f7u-u13-e1', 'f7u-u13-e2', 'f7u-u13-e3']
    for a, b in zip(names, names[1:]):
        log(f'DIFF {a} -> {b} = {diff(a, b)} px')
finally:
    kill_dosbox(p)
log('ROUND U13 DONE')
