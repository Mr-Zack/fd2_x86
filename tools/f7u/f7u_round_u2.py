#!/usr/bin/env python3
"""Round U2: reach member C (Down,Down from map), open its submenu, then
Up+Return INSIDE the submenu (sword = attack candidate). Fresh launch."""
import sys, time
sys.path.insert(0, '/home/hatch/workspace/fd2_x86/tools/f7u')
from f7u_drive import *

p = launch('u2')
try:
    to_map('u2')
    key('Down', 1.0); shot('f7u-u2-d1')
    key('Down', 1.0); shot('f7u-u2-d2')
    key('Return', 1.5); shot('f7u-u2-ret')
    key('Up', 1.0); shot('f7u-u2-up')
    key('Return', 1.5); shot('f7u-u2-ret2')
    # now (hopefully) in member submenu: Up = sword, Return = confirm
    key('Up', 1.0); shot('f7u-u2-sub-up')
    key('Return', 1.5); shot('f7u-u2-sub-up-ret')
    time.sleep(2); shot('f7u-u2-sub-up-ret2')
    time.sleep(3); shot('f7u-u2-sub-up-ret3')
    key('Escape', 1.0); shot('f7u-u2-esc1')
    key('Escape', 1.0); shot('f7u-u2-esc2')
    key('Escape', 1.0); shot('f7u-u2-esc3')
    names = ['f7u-u2-map', 'f7u-u2-d1', 'f7u-u2-d2', 'f7u-u2-ret', 'f7u-u2-up',
             'f7u-u2-ret2', 'f7u-u2-sub-up', 'f7u-u2-sub-up-ret', 'f7u-u2-sub-up-ret2',
             'f7u-u2-sub-up-ret3', 'f7u-u2-esc1', 'f7u-u2-esc2', 'f7u-u2-esc3']
    for a, b in zip(names, names[1:]):
        log(f'DIFF {a} -> {b} = {diff(a, b)} px')
finally:
    kill_dosbox(p)
log('ROUND U2 DONE')
