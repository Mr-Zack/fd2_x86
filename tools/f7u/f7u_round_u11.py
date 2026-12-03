#!/usr/bin/env python3
"""Round U11: menu A page-2 SWORD test. Path (proven in U10): map -> Return
(menu A p1) -> Up -> Return (menu A p2, sword at top) -> Up (select sword) ->
Return (confirm sword) -> target select? -> Down -> Return -> combat?"""
import sys, time
sys.path.insert(0, '/home/hatch/workspace/fd2_x86/tools/f7u')
from f7u_drive import *

p = launch('u11')
try:
    to_map('u11')
    key('Return', 1.5); shot('f7u-u11-menua')
    key('Up', 1.0); shot('f7u-u11-up1')
    key('Return', 1.5); shot('f7u-u11-menua2')
    key('Up', 1.0); shot('f7u-u11-up2')
    key('Return', 1.5); shot('f7u-u11-ret')
    time.sleep(2); shot('f7u-u11-ret2')
    key('Down', 1.0); shot('f7u-u11-tgt1')
    key('Return', 1.5); shot('f7u-u11-tgtret')
    time.sleep(3); shot('f7u-u11-c1')
    time.sleep(4); shot('f7u-u11-c2')
    time.sleep(5); shot('f7u-u11-c3')
    key('Escape', 1.0); shot('f7u-u11-e1')
    key('Escape', 1.0); shot('f7u-u11-e2')
    key('Escape', 1.0); shot('f7u-u11-e3')
    names = ['f7u-u11-map', 'f7u-u11-menua', 'f7u-u11-up1', 'f7u-u11-menua2', 'f7u-u11-up2',
             'f7u-u11-ret', 'f7u-u11-ret2', 'f7u-u11-tgt1', 'f7u-u11-tgtret', 'f7u-u11-c1',
             'f7u-u11-c2', 'f7u-u11-c3', 'f7u-u11-e1', 'f7u-u11-e2', 'f7u-u11-e3']
    for a, b in zip(names, names[1:]):
        log(f'DIFF {a} -> {b} = {diff(a, b)} px')
finally:
    kill_dosbox(p)
log('ROUND U11 DONE')
