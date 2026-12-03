#!/usr/bin/env python3
"""Round U3a: submenu open (P1 path), then Up+Return INSIDE the submenu
(sword = attack candidate). Long waits to catch attack animation/damage."""
import sys, time
sys.path.insert(0, '/home/hatch/workspace/fd2_x86/tools/f7u')
from f7u_drive import *

p = launch('u3a')
try:
    to_map('u3a')
    key('Down', 1.0); shot('f7u-u3a-d1')
    key('Return', 1.5); shot('f7u-u3a-status')
    key('Up', 1.0); shot('f7u-u3a-up')
    key('Return', 1.5); shot('f7u-u3a-sub')
    # INSIDE submenu now: Up = sword
    key('Up', 1.0); shot('f7u-u3a-sub-up')
    key('Return', 1.5); shot('f7u-u3a-sub-up-ret')
    time.sleep(2); shot('f7u-u3a-sub-up-ret2')
    time.sleep(4); shot('f7u-u3a-sub-up-ret3')
    time.sleep(4); shot('f7u-u3a-sub-up-ret4')
    key('Escape', 1.0); shot('f7u-u3a-esc1')
    key('Escape', 1.0); shot('f7u-u3a-esc2')
    names = ['f7u-u3a-map', 'f7u-u3a-d1', 'f7u-u3a-status', 'f7u-u3a-up', 'f7u-u3a-sub',
             'f7u-u3a-sub-up', 'f7u-u3a-sub-up-ret', 'f7u-u3a-sub-up-ret2',
             'f7u-u3a-sub-up-ret3', 'f7u-u3a-sub-up-ret4', 'f7u-u3a-esc1', 'f7u-u3a-esc2']
    for a, b in zip(names, names[1:]):
        log(f'DIFF {a} -> {b} = {diff(a, b)} px')
finally:
    kill_dosbox(p)
log('ROUND U3A DONE')
