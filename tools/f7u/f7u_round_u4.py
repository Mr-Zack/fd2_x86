#!/usr/bin/env python3
"""Round U4: ATTACK TEST with member L (9,16), adjacent to enemy L (9,17).
Path: map -> member L -> status -> Up -> Return (p1) -> Down (cursor back
onto member L tile) -> Return (confirm tile -> p2) -> Up (arm attack) ->
Return (confirm -> target select) -> Down (enemy L) -> Return (COMBAT?)"""
import sys, time
sys.path.insert(0, '/home/hatch/workspace/fd2_x86/tools/f7u')
from f7u_drive import *

p = launch('u4')
try:
    to_map('u4')
    key('Left', 1.0); shot('f7u-u4-l1')
    key('Down', 1.0); shot('f7u-u4-d1')
    key('Down', 1.0); shot('f7u-u4-d2')
    key('Return', 1.5); shot('f7u-u4-status')
    key('Up', 1.0); shot('f7u-u4-up1')
    key('Return', 1.5); shot('f7u-u4-ret1')
    key('Down', 1.0); shot('f7u-u4-dn1')
    key('Return', 1.5); shot('f7u-u4-ret2')
    key('Up', 1.0); shot('f7u-u4-p2up')
    key('Return', 1.5); shot('f7u-u4-p2ret')
    key('Down', 1.0); shot('f7u-u4-tgt1')
    key('Return', 1.5); shot('f7u-u4-tgtret')
    time.sleep(3); shot('f7u-u4-c1')
    time.sleep(4); shot('f7u-u4-c2')
    time.sleep(5); shot('f7u-u4-c3')
    key('Escape', 1.0); shot('f7u-u4-e1')
    key('Escape', 1.0); shot('f7u-u4-e2')
    key('Escape', 1.0); shot('f7u-u4-e3')
    names = ['f7u-u4-map', 'f7u-u4-l1', 'f7u-u4-d1', 'f7u-u4-d2', 'f7u-u4-status',
             'f7u-u4-up1', 'f7u-u4-ret1', 'f7u-u4-dn1', 'f7u-u4-ret2', 'f7u-u4-p2up',
             'f7u-u4-p2ret', 'f7u-u4-tgt1', 'f7u-u4-tgtret', 'f7u-u4-c1', 'f7u-u4-c2',
             'f7u-u4-c3', 'f7u-u4-e1', 'f7u-u4-e2', 'f7u-u4-e3']
    for a, b in zip(names, names[1:]):
        log(f'DIFF {a} -> {b} = {diff(a, b)} px')
finally:
    kill_dosbox(p)
log('ROUND U4 DONE')
