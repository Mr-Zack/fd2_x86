#!/usr/bin/env python3
"""Round X1 (f7x): CLEAN RECHECK of V1a (member L, p1 Left test).

Exact V1a key sequence, but with a +2s repeat shot after every key so
sprite-animation phase can be separated from a real cursor move, and
with the map/status/p1 frames kept for visual state identification.
Shots prefixed f7x-x1-. Log: logs/2026-12-03-f7-complete.log.
Display :98, copy /tmp/fd2-f7x-copy, own-pid kill only. No email.
"""
import sys, time
sys.path.insert(0, '/home/hatch/workspace/fd2_x86/tools/f7u')
from f7x_drive98 import *

log('=== ROUND X1 START: V1a clean recheck (L, p1 Left) ===')
log('X1 plan: CONTINUE -> Left,Down,Down (cursor to L (9,17) S) -> Return status -> Up -> Return -> Left x3 with repeat shots -> Return -> Esc x3')

p = launch('x1')
try:
    to_map('x1')  # f7x-x1-map
    time.sleep(2); shot('f7x-x1-map2')
    key('Left', 1.0); shot('f7x-x1-l1')
    time.sleep(2); shot('f7x-x1-l1b')
    key('Down', 1.0); shot('f7x-x1-d1')
    time.sleep(2); shot('f7x-x1-d1b')
    key('Down', 1.0); shot('f7x-x1-d2')
    time.sleep(2); shot('f7x-x1-d2b')
    key('Return', 1.5); shot('f7x-x1-status')
    time.sleep(2); shot('f7x-x1-status2')
    key('Up', 1.0); shot('f7x-x1-up1')
    time.sleep(2); shot('f7x-x1-up1b')
    key('Return', 1.5); shot('f7x-x1-r1')
    time.sleep(2); shot('f7x-x1-r1b')
    for i in range(1, 4):
        key('Left', 1.0); shot(f'f7x-x1-L{i}')
        time.sleep(2); shot(f'f7x-x1-L{i}b')
    key('Return', 1.0); shot('f7x-x1-conf1')
    time.sleep(2); shot('f7x-x1-conf1b')
    time.sleep(3); shot('f7x-x1-conf2')
    key('Escape', 1.0); shot('f7x-x1-e1')
    key('Escape', 1.0); shot('f7x-x1-e2')
    key('Escape', 1.0); shot('f7x-x1-e3')
    names = ['f7x-x1-map', 'f7x-x1-map2', 'f7x-x1-l1', 'f7x-x1-l1b',
             'f7x-x1-d1', 'f7x-x1-d1b', 'f7x-x1-d2', 'f7x-x1-d2b',
             'f7x-x1-status', 'f7x-x1-status2', 'f7x-x1-up1', 'f7x-x1-up1b',
             'f7x-x1-r1', 'f7x-x1-r1b', 'f7x-x1-L1', 'f7x-x1-L1b',
             'f7x-x1-L2', 'f7x-x1-L2b', 'f7x-x1-L3', 'f7x-x1-L3b',
             'f7x-x1-conf1', 'f7x-x1-conf1b', 'f7x-x1-conf2',
             'f7x-x1-e1', 'f7x-x1-e2', 'f7x-x1-e3']
    for a, b in zip(names, names[1:]):
        log(f'DIFF {a} -> {b} = {diff(a, b)} px')
        diffbox(a, b)
finally:
    kill_dosbox(p)
log('ROUND X1 DONE')
