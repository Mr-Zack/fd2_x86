#!/usr/bin/env python3
"""Round U3b: submenu exploration, one key at a time.
Q1: does Return ALONE flip the submenu page? Q2: what do Left/Right/Down+Return do?"""
import sys, time
sys.path.insert(0, '/home/hatch/workspace/fd2_x86/tools/f7u')
from f7u_drive import *

p = launch('u3b')
try:
    to_map('u3b')
    key('Down', 1.0)
    key('Return', 1.5); shot('f7u-u3b-status')
    key('Up', 1.0)
    key('Return', 1.5); shot('f7u-u3b-sub')      # submenu page 1
    key('Return', 1.5); shot('f7u-u3b-ret-alone')  # Q1: Return alone
    key('Escape', 1.0); shot('f7u-u3b-esc1')
    key('Left', 1.0); shot('f7u-u3b-left')
    key('Return', 1.5); shot('f7u-u3b-left-ret')
    time.sleep(2); shot('f7u-u3b-left-ret2')
    key('Escape', 1.0); shot('f7u-u3b-esc2')
    key('Escape', 1.0); shot('f7u-u3b-esc3')
    names = ['f7u-u3b-map', 'f7u-u3b-status', 'f7u-u3b-sub', 'f7u-u3b-ret-alone',
             'f7u-u3b-esc1', 'f7u-u3b-left', 'f7u-u3b-left-ret', 'f7u-u3b-left-ret2',
             'f7u-u3b-esc2', 'f7u-u3b-esc3']
    for a, b in zip(names, names[1:]):
        log(f'DIFF {a} -> {b} = {diff(a, b)} px')
finally:
    kill_dosbox(p)
log('ROUND U3B DONE')
