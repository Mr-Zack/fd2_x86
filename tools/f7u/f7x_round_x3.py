#!/usr/bin/env python3
"""Round X3 (f7x): L walk verify, turns 1-3 -> (9,7) p2 Up attack test.

Story B CONFIRMED by X2 phase B (sprite-difference proof: hero_top - L_top
= 96px = 4 rows, hero (10,16) -> L (8,12)). p1 status-Up double-read is
real (p1 starts 1 tile north of the unit). Cost-7 walk to (8,12) accepted;
cost-9 (8,11) rejected -> reachable iff BFS cost <= MV.

Phase A (scripted, fresh launch :98) - turn 1 CLEAN redo:
  CONTINUE -> Left,Down,Down -> Return status (L) -> Up (p1 (9,16))
  -> Left (8,16) -> Up x4 (8,12) -> Return walk -> p2 -> Down+Return standby
  -> END (Down,Return MenuA,Down,Return dlg,Left YES,Return) -> enemy watch
  -> t2map -> PAUSE for /tmp/f7x-x3-plan1.txt
Phase B (plan1) - turn 2: hero(10,16) -> Left x2,Up x4 -> L (8,12) -> Return
  status -> Up (p1 (8,11)) -> Up (8,10) -> Return walk -> p2 standby -> END
  -> enemy watch -> t3map -> PAUSE for /tmp/f7x-x3-plan2.txt
Phase C (plan2) - turn 3: hero -> Left x2,Up x6 -> L (8,10) -> Return status
  -> Up (p1 (8,9)) -> Up,Up (8,7) -> Right (9,7) -> Return walk -> p2
  -> Up (ATTACK TEST) -> p2up shot -> PAUSE for /tmp/f7x-x3-plan3.txt
Phase D (plan3) - attack if Up enabled (Return -> target select -> attack
  enemy (9,5), combat shots) else standby+END fallback. Then kill dosbox.
Log: logs/2026-12-03-f7-complete.log. No email. Own-pid kill only.
"""
import sys, time, os
sys.path.insert(0, '/home/hatch/workspace/fd2_x86/tools/f7u')
from f7x_drive98 import *

def run_plan(planf, tag, timeout=1500):
    """Wait for plan file, execute KEY/SHOT/SLEEP lines, log DIFFs. Returns shots."""
    shots = []
    log(f'X3 {tag} -- WAITING FOR PLAN FILE {planf} (timeout {timeout}s)')
    t0 = time.time()
    while time.time() - t0 < timeout:
        if os.path.exists(planf):
            log(f'X3 {tag} PLAN FILE FOUND -- executing')
            break
        time.sleep(5)
    else:
        log(f'X3 {tag} WAIT TIMEOUT -- ending round')
        raise SystemExit(0)
    lines = [l.strip() for l in open(planf) if l.strip() and not l.strip().startswith('#')]
    for ln in lines:
        parts = ln.split()
        if parts[0] == 'KEY':
            k = parts[1]; w = float(parts[2]) if len(parts) > 2 else 1.0
            key(k, w)
        elif parts[0] == 'SHOT':
            shot(parts[1]); shots.append(parts[1])
        elif parts[0] == 'SLEEP':
            s = float(parts[1]); log(f'SLEEP {s}s'); time.sleep(s)
        else:
            log(f'PLAN SKIP unknown line: {ln}')
    for a, b in zip(shots, shots[1:]):
        log(f'DIFF {a} -> {b} = {diff(a, b)} px')
        diffbox(a, b)
    log(f'X3 {tag} DONE')
    return shots

log('=== ROUND X3 START: L walk turns 1-3 -> (9,7), p2 Up attack test ===')
log('X3 phase A: turn 1 clean redo L (9,17)->(8,12) cost 7, standby, END, enemy watch, pause plan1')

p = launch('x3')
try:
    to_map('x3')  # f7x-x3-map
    time.sleep(2); shot('f7x-x3-map2')
    key('Left', 1.0); shot('f7x-x3-l1')
    key('Down', 1.0); shot('f7x-x3-d1')
    key('Down', 1.0); shot('f7x-x3-d2')
    key('Return', 1.5); shot('f7x-x3-status')
    key('Up', 1.0); shot('f7x-x3-p1')          # p1 cursor (9,16) via double-read
    key('Left', 1.0); shot('f7x-x3-p1L1')      # (8,16)
    for i in range(1, 5):
        key('Up', 1.0); shot(f'f7x-x3-p1U{i}')  # (8,15)..(8,12)
    key('Return', 1.0); shot('f7x-x3-walk1')
    time.sleep(2); shot('f7x-x3-walk2')
    time.sleep(3); shot('f7x-x3-walk3')
    time.sleep(4); shot('f7x-x3-p2')
    key('Down', 1.0); shot('f7x-x3-p2down')     # standby select
    key('Return', 1.5); shot('f7x-x3-submitted')
    time.sleep(2); shot('f7x-x3-submitted2')
    # END turn: cursor on L (8,12) acted; Down to empty (8,13) -> MenuA
    key('Down', 1.0); shot('f7x-x3-endprep')
    key('Return', 1.5); shot('f7x-x3-menua')
    key('Down', 1.0); shot('f7x-x3-end')
    key('Return', 1.5); shot('f7x-x3-dlg')
    key('Left', 1.0); shot('f7x-x3-yes')
    key('Return', 2.0); shot('f7x-x3-go')
    time.sleep(7); shot('f7x-x3-e1')
    time.sleep(8); shot('f7x-x3-e2')
    time.sleep(8); shot('f7x-x3-e3')
    time.sleep(7); shot('f7x-x3-e4')
    time.sleep(3); shot('f7x-x3-e5')
    time.sleep(6); shot('f7x-x3-t2map')
    names = ['f7x-x3-map', 'f7x-x3-map2', 'f7x-x3-l1', 'f7x-x3-d1', 'f7x-x3-d2',
             'f7x-x3-status', 'f7x-x3-p1', 'f7x-x3-p1L1',
             'f7x-x3-p1U1', 'f7x-x3-p1U2', 'f7x-x3-p1U3', 'f7x-x3-p1U4',
             'f7x-x3-walk1', 'f7x-x3-walk2', 'f7x-x3-walk3', 'f7x-x3-p2',
             'f7x-x3-p2down', 'f7x-x3-submitted', 'f7x-x3-submitted2',
             'f7x-x3-endprep', 'f7x-x3-menua', 'f7x-x3-end', 'f7x-x3-dlg',
             'f7x-x3-yes', 'f7x-x3-go', 'f7x-x3-e1', 'f7x-x3-e2', 'f7x-x3-e3',
             'f7x-x3-e4', 'f7x-x3-e5', 'f7x-x3-t2map']
    for a, b in zip(names, names[1:]):
        log(f'DIFF {a} -> {b} = {diff(a, b)} px')
        diffbox(a, b)
    log('X3 PHASE A DONE')
    # ---- phase B: turn 2 (plan1) ----
    run_plan('/tmp/f7x-x3-plan1.txt', 'PHASE B (turn 2)')
    # ---- phase C: turn 3 (plan2) ----
    run_plan('/tmp/f7x-x3-plan2.txt', 'PHASE C (turn 3)')
    # ---- phase D: attack / fallback (plan3) ----
    run_plan('/tmp/f7x-x3-plan3.txt', 'PHASE D (attack/fallback)')
finally:
    kill_dosbox(p)
log('ROUND X3 DONE')
