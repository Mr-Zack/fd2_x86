#!/usr/bin/env python3
"""Round U6: member L attack attempt v2. Confirm tile (8,17) in p1
(empty, adjacent to enemy L at (9,17)), then Up+Return in p2,
then target enemy L (9,17) and Return for combat."""
import sys, time
sys.path.insert(0, '/home/hatch/workspace/fd2_x86/tools/f7u')
from f7u_drive import *

p = launch('u6')
try:
    to_map('u6')
    key('Left', 1.0); shot('f7u-u6-l1')
    key('Down', 1.0); shot('f7u-u6-d1')
    key('Down', 1.0); shot('f7u-u6-d2')
    key('Return', 1.5); shot('f7u-u6-status')
    key('Up', 1.0); shot('f7u-u6-up1')
    key('Return', 1.5); shot('f7u-u6-p1')
    key('Left', 1.0); shot('f7u-u6-p1l')
    key('Down', 1.0); shot('f7u-u6-p1d1')
    key('Down', 1.0); shot('f7u-u6-p1d2')
    key('Return', 1.5); shot('f7u-u6-p2')
    key('Up', 1.0); shot('f7u-u6-p2up')
    key('Return', 1.5); shot('f7u-u6-p2ret')
    time.sleep(2); shot('f7u-u6-p2ret2')
    key('Down', 1.0); shot('f7u-u6-tgt1')
    key('Return', 1.5); shot('f7u-u6-tgtret')
    time.sleep(3); shot('f7u-u6-c1')
    time.sleep(4); shot('f7u-u6-c2')
    time.sleep(5); shot('f7u-u6-c3')
    key('Escape', 1.0); shot('f7u-u6-e1')
    key('Escape', 1.0); shot('f7u-u6-e2')
    key('Escape', 1.0); shot('f7u-u6-e3')
    names = ['f7u-u6-map', 'f7u-u6-l1', 'f7u-u6-d1', 'f7u-u6-d2', 'f7u-u6-status',
             'f7u-u6-up1', 'f7u-u6-p1', 'f7u-u6-p1l', 'f7u-u6-p1d1', 'f7u-u6-p1d2',
             'f7u-u6-p2', 'f7u-u6-p2up', 'f7u-u6-p2ret', 'f7u-u6-p2ret2', 'f7u-u6-tgt1',
             'f7u-u6-tgtret', 'f7u-u6-c1', 'f7u-u6-c2', 'f7u-u6-c3', 'f7u-u6-e1',
             'f7u-u6-e2', 'f7u-u6-e3']
    for a, b in zip(names, names[1:]):
        log(f'DIFF {a} -> {b} = {diff(a, b)} px')
finally:
    kill_dosbox(p)
log('ROUND U6 DONE')
