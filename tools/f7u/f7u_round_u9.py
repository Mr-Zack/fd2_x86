#!/usr/bin/env python3
"""Round U9: multi-turn END test (enemy attack watch) + member C p2 probe.
END flow: Return (menu A) -> Down (END) -> Return (confirm dialogue) ->
Left (YES) -> Return. Enemy phase ~15-20s. Watch HUD HP + map each turn."""
import sys, time
sys.path.insert(0, '/home/hatch/workspace/fd2_x86/tools/f7u')
from f7u_drive import *

def end_turn(tag):
    key('Return', 1.5); shot(f'f7u-u9-{tag}-menua')
    key('Down', 1.0); shot(f'f7u-u9-{tag}-end')
    key('Return', 1.5); shot(f'f7u-u9-{tag}-dlg')
    key('Left', 1.0); shot(f'f7u-u9-{tag}-yes')
    key('Return', 2.0); shot(f'f7u-u9-{tag}-go')
    time.sleep(6); shot(f'f7u-u9-{tag}-e1')
    time.sleep(8); shot(f'f7u-u9-{tag}-e2')
    time.sleep(8); shot(f'f7u-u9-{tag}-e3')
    time.sleep(6); shot(f'f7u-u9-{tag}-p1')

p = launch('u9')
try:
    to_map('u9')
    end_turn('t1')
    end_turn('t2')
    end_turn('t3')
    # member C p2 probe: cursor at (10,14) -> Down,Down to (10,16)
    key('Down', 1.0); shot('f7u-u9-c-d1')
    key('Down', 1.0); shot('f7u-u9-c-d2')
    key('Return', 1.5); shot('f7u-u9-c-status')
    key('Up', 1.0); shot('f7u-u9-c-up1')
    key('Return', 1.5); shot('f7u-u9-c-p1')
    key('Return', 1.5); shot('f7u-u9-c-p2')
    key('Up', 1.0); shot('f7u-u9-c-p2up')
    key('Return', 1.5); shot('f7u-u9-c-p2ret')
    names = ['f7u-u9-map', 'f7u-u9-t1-menua', 'f7u-u9-t1-end', 'f7u-u9-t1-dlg', 'f7u-u9-t1-yes',
             'f7u-u9-t1-go', 'f7u-u9-t1-e1', 'f7u-u9-t1-e2', 'f7u-u9-t1-e3', 'f7u-u9-t1-p1',
             'f7u-u9-t2-menua', 'f7u-u9-t2-end', 'f7u-u9-t2-dlg', 'f7u-u9-t2-yes', 'f7u-u9-t2-go',
             'f7u-u9-t2-e1', 'f7u-u9-t2-e2', 'f7u-u9-t2-e3', 'f7u-u9-t2-p1',
             'f7u-u9-t3-menua', 'f7u-u9-t3-end', 'f7u-u9-t3-dlg', 'f7u-u9-t3-yes', 'f7u-u9-t3-go',
             'f7u-u9-t3-e1', 'f7u-u9-t3-e2', 'f7u-u9-t3-e3', 'f7u-u9-t3-p1',
             'f7u-u9-c-d1', 'f7u-u9-c-d2', 'f7u-u9-c-status', 'f7u-u9-c-up1', 'f7u-u9-c-p1',
             'f7u-u9-c-p2', 'f7u-u9-c-p2up', 'f7u-u9-c-p2ret']
    for a, b in zip(names, names[1:]):
        log(f'DIFF {a} -> {b} = {diff(a, b)} px')
finally:
    kill_dosbox(p)
log('ROUND U9 DONE')
