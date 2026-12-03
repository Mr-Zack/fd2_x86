#!/usr/bin/env python3
"""V2: march redeploy, then attack-probe units in the new formation.
March (Run B proven): map Return (menu A) -> Left -> Return (march confirm)
-> Return (default YES). Panorama ~15-25s. New formation (F7-ANALYSIS s4):
hero (10,14) adj enemy L (10,15); member L (9,14) adj enemy C (9,15);
member C (10,13) adj enemy R (11,13). After march, probe up to 3 units via
map-Esc cycling; per unit: Return (status) -> Up -> Return (p1) -> Return (p2)
-> Up -> Return (attack? equipment if disabled) + timed shots, Esc x3.
If any p2ret is NOT the equipment screen (diff pattern differs), that is
the attack breakthrough: timed shots will catch combat.
Shots: f7v-v2-* (+ -strict)."""
import sys, time
sys.path.insert(0, '/home/hatch/workspace/fd2_x86/tools/f7u')
from f7v_drive import *

def probe(tag):
    key('Return', 1.5); shot(f'f7v-v2-{tag}-status')
    key('Up', 1.0); shot(f'f7v-v2-{tag}-up1')
    key('Return', 1.5); shot(f'f7v-v2-{tag}-p1')
    key('Return', 1.5); shot(f'f7v-v2-{tag}-p2')
    key('Up', 1.0); shot(f'f7v-v2-{tag}-p2up')
    key('Return', 1.5); shot(f'f7v-v2-{tag}-p2ret')
    time.sleep(2); shot(f'f7v-v2-{tag}-p2ret2')
    time.sleep(3); shot(f'f7v-v2-{tag}-p2ret3')
    key('Escape', 1.0); shot(f'f7v-v2-{tag}-e1')
    key('Escape', 1.0); shot(f'f7v-v2-{tag}-e2')
    key('Escape', 1.0); shot(f'f7v-v2-{tag}-e3')

p = launch('v2')
try:
    to_map('v2')
    key('Return', 1.5); shot('f7v-v2-menua')
    key('Left', 1.0); shot('f7v-v2-mleft')
    key('Return', 1.5); shot('f7v-v2-mdlg')
    key('Return', 1.5); shot('f7v-v2-myes')
    time.sleep(7); shot('f7v-v2-march1')
    time.sleep(8); shot('f7v-v2-march2')
    time.sleep(8); shot('f7v-v2-march3')
    time.sleep(7); shot('f7v-v2-postmarch')
    time.sleep(3); shot('f7v-v2-postmarch2')
    probe('u1')
    key('Escape', 1.0); shot('f7v-v2-cyc2')
    probe('u2')
    key('Escape', 1.0); shot('f7v-v2-cyc3')
    probe('u3')
    names = ['f7v-v2-map', 'f7v-v2-menua', 'f7v-v2-mleft', 'f7v-v2-mdlg',
             'f7v-v2-myes', 'f7v-v2-march1', 'f7v-v2-march2', 'f7v-v2-march3',
             'f7v-v2-postmarch', 'f7v-v2-postmarch2',
             'f7v-v2-u1-status', 'f7v-v2-u1-up1', 'f7v-v2-u1-p1', 'f7v-v2-u1-p2',
             'f7v-v2-u1-p2up', 'f7v-v2-u1-p2ret', 'f7v-v2-u1-p2ret2', 'f7v-v2-u1-p2ret3',
             'f7v-v2-u1-e1', 'f7v-v2-u1-e2', 'f7v-v2-u1-e3', 'f7v-v2-cyc2',
             'f7v-v2-u2-status', 'f7v-v2-u2-up1', 'f7v-v2-u2-p1', 'f7v-v2-u2-p2',
             'f7v-v2-u2-p2up', 'f7v-v2-u2-p2ret', 'f7v-v2-u2-p2ret2', 'f7v-v2-u2-p2ret3',
             'f7v-v2-u2-e1', 'f7v-v2-u2-e2', 'f7v-v2-u2-e3', 'f7v-v2-cyc3',
             'f7v-v2-u3-status', 'f7v-v2-u3-up1', 'f7v-v2-u3-p1', 'f7v-v2-u3-p2',
             'f7v-v2-u3-p2up', 'f7v-v2-u3-p2ret', 'f7v-v2-u3-p2ret2', 'f7v-v2-u3-p2ret3',
             'f7v-v2-u3-e1', 'f7v-v2-u3-e2', 'f7v-v2-u3-e3']
    for a, b in zip(names, names[1:]):
        log(f'DIFF {a} -> {b} = {diff(a, b)} px')
        diffbox(a, b)
finally:
    kill_dosbox(p)
log('ROUND V2 DONE')
