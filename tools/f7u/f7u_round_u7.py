#!/usr/bin/env python3
"""Round U7: member L attack attempt v3. p1 cursor starts at (10,15) (hero tile,
per up1 zoom). Move to (9,18) [Left,Down,Down,Down], confirm -> hopefully Case C
walk to (9,18), adjacent to enemy L (9,17). Then p2 Up+Return, target Up, Return."""
import sys, time
sys.path.insert(0, '/home/hatch/workspace/fd2_x86/tools/f7u')
from f7u_drive import *

p = launch('u7')
try:
    to_map('u7')
    key('Left', 1.0); shot('f7u-u7-l1')
    key('Down', 1.0); shot('f7u-u7-d1')
    key('Down', 1.0); shot('f7u-u7-d2')
    key('Return', 1.5); shot('f7u-u7-status')
    key('Up', 1.0); shot('f7u-u7-up1')
    key('Return', 1.5); shot('f7u-u7-p1')
    key('Left', 1.0); shot('f7u-u7-p1l')
    key('Down', 1.0); shot('f7u-u7-p1d1')
    key('Down', 1.0); shot('f7u-u7-p1d2')
    key('Down', 1.0); shot('f7u-u7-p1d3')
    key('Return', 2.0); shot('f7u-u7-p2')
    time.sleep(2); shot('f7u-u7-p2b')
    key('Up', 1.0); shot('f7u-u7-p2up')
    key('Return', 1.5); shot('f7u-u7-p2ret')
    time.sleep(2); shot('f7u-u7-p2ret2')
    key('Up', 1.0); shot('f7u-u7-tgt1')
    key('Return', 1.5); shot('f7u-u7-tgtret')
    time.sleep(3); shot('f7u-u7-c1')
    time.sleep(4); shot('f7u-u7-c2')
    time.sleep(5); shot('f7u-u7-c3')
    key('Escape', 1.0); shot('f7u-u7-e1')
    key('Escape', 1.0); shot('f7u-u7-e2')
    key('Escape', 1.0); shot('f7u-u7-e3')
    names = ['f7u-u7-map', 'f7u-u7-l1', 'f7u-u7-d1', 'f7u-u7-d2', 'f7u-u7-status',
             'f7u-u7-up1', 'f7u-u7-p1', 'f7u-u7-p1l', 'f7u-u7-p1d1', 'f7u-u7-p1d2',
             'f7u-u7-p1d3', 'f7u-u7-p2', 'f7u-u7-p2b', 'f7u-u7-p2up', 'f7u-u7-p2ret',
             'f7u-u7-p2ret2', 'f7u-u7-tgt1', 'f7u-u7-tgtret', 'f7u-u7-c1', 'f7u-u7-c2',
             'f7u-u7-c3', 'f7u-u7-e1', 'f7u-u7-e2', 'f7u-u7-e3']
    for a, b in zip(names, names[1:]):
        log(f'DIFF {a} -> {b} = {diff(a, b)} px')
finally:
    kill_dosbox(p)
log('ROUND U7 DONE')
