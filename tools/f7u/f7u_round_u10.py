#!/usr/bin/env python3
"""Round U10: MAP-LEVEL menu A attack test. Menu A appears on Return at map
level; it uses direction+Return (Down+Return = END, proven in U4).
Test Up+Return (top = sword = attack) in menu A."""
import sys, time
sys.path.insert(0, '/home/hatch/workspace/fd2_x86/tools/f7u')
from f7u_drive import *

p = launch('u10')
try:
    to_map('u10')
    key('Return', 1.5); shot('f7u-u10-menua')
    key('Up', 1.0); shot('f7u-u10-up')
    key('Return', 1.5); shot('f7u-u10-ret')
    time.sleep(2); shot('f7u-u10-ret2')
    key('Down', 1.0); shot('f7u-u10-tgt1')
    key('Return', 1.5); shot('f7u-u10-tgtret')
    time.sleep(3); shot('f7u-u10-c1')
    time.sleep(4); shot('f7u-u10-c2')
    time.sleep(5); shot('f7u-u10-c3')
    key('Escape', 1.0); shot('f7u-u10-e1')
    key('Escape', 1.0); shot('f7u-u10-e2')
    key('Escape', 1.0); shot('f7u-u10-e3')
    names = ['f7u-u10-map', 'f7u-u10-menua', 'f7u-u10-up', 'f7u-u10-ret', 'f7u-u10-ret2',
             'f7u-u10-tgt1', 'f7u-u10-tgtret', 'f7u-u10-c1', 'f7u-u10-c2', 'f7u-u10-c3',
             'f7u-u10-e1', 'f7u-u10-e2', 'f7u-u10-e3']
    for a, b in zip(names, names[1:]):
        log(f'DIFF {a} -> {b} = {diff(a, b)} px')
finally:
    kill_dosbox(p)
log('ROUND U10 DONE')
