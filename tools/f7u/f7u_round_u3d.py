#!/usr/bin/env python3
"""Round U3d: reach submenu p2, then probe each arrow key (highlight move?)
with a screenshot after each. NO Return in p2 this round."""
import sys, time
sys.path.insert(0, '/home/hatch/workspace/fd2_x86/tools/f7u')
from f7u_drive import *

p = launch('u3d')
try:
    to_map('u3d')
    key('Down', 1.0)
    key('Return', 1.5); shot('f7u-u3d-status')
    key('Up', 1.0)
    key('Return', 1.5); shot('f7u-u3d-p1')
    key('Return', 1.5); shot('f7u-u3d-p2')
    key('Up', 1.0); shot('f7u-u3d-p2-up')
    key('Down', 1.0); shot('f7u-u3d-p2-down')
    key('Left', 1.0); shot('f7u-u3d-p2-left')
    key('Right', 1.0); shot('f7u-u3d-p2-right')
    key('Down', 1.0); shot('f7u-u3d-p2-down2')
    names = ['f7u-u3d-map', 'f7u-u3d-status', 'f7u-u3d-p1', 'f7u-u3d-p2',
             'f7u-u3d-p2-up', 'f7u-u3d-p2-down', 'f7u-u3d-p2-left',
             'f7u-u3d-p2-right', 'f7u-u3d-p2-down2']
    for a, b in zip(names, names[1:]):
        log(f'DIFF {a} -> {b} = {diff(a, b)} px')
finally:
    kill_dosbox(p)
log('ROUND U3D DONE')
