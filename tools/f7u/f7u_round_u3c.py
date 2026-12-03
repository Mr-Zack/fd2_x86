#!/usr/bin/env python3
"""Round U3c: submenu p2 Return (untested), Space/number keys in p1,
mouse click on the sword box in p1."""
import sys, time
sys.path.insert(0, '/home/hatch/workspace/fd2_x86/tools/f7u')
import f7u_drive as D
from f7u_drive import *

p = launch('u3c')
try:
    to_map('u3c')
    key('Down', 1.0)
    key('Return', 1.5); shot('f7u-u3c-status')
    key('Up', 1.0)
    key('Return', 1.5); shot('f7u-u3c-sub')       # submenu p1
    key('Space', 1.0); shot('f7u-u3c-space')       # Space in p1
    key('Return', 1.5); shot('f7u-u3c-p2')         # p2
    key('Return', 1.5); shot('f7u-u3c-p2-ret')     # Return INSIDE p2 (key test)
    time.sleep(2); shot('f7u-u3c-p2-ret2')
    key('Escape', 1.0); shot('f7u-u3c-esc1')
    key('1', 1.0); shot('f7u-u3c-key1')
    # mouse click on sword box (top box centre, strict ~ (156,114))
    x0, y0, x1, y1 = D.GEOM
    click(x0 + 2 * 156, y0 + 2 * 114, 1.5); shot('f7u-u3c-click-sword')
    key('Escape', 1.0); shot('f7u-u3c-esc2')
    key('Escape', 1.0); shot('f7u-u3c-esc3')
    key('Escape', 1.0); shot('f7u-u3c-esc4')
    names = ['f7u-u3c-map', 'f7u-u3c-status', 'f7u-u3c-sub', 'f7u-u3c-space',
             'f7u-u3c-p2', 'f7u-u3c-p2-ret', 'f7u-u3c-p2-ret2', 'f7u-u3c-esc1',
             'f7u-u3c-key1', 'f7u-u3c-click-sword', 'f7u-u3c-esc2', 'f7u-u3c-esc3',
             'f7u-u3c-esc4']
    for a, b in zip(names, names[1:]):
        log(f'DIFF {a} -> {b} = {diff(a, b)} px')
finally:
    kill_dosbox(p)
log('ROUND U3C DONE')
