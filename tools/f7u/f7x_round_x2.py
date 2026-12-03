#!/usr/bin/env python3
"""Round X2 (f7x): L walk verify, turn 1 + END + pause for plan.

Phase A (scripted, fresh launch :98):
  CONTINUE -> Left,Down,Down (cursor L (9,17) S) -> Return status -> Up (p1)
  -> p1 cursor test: Left x1 (shot each step) -> Up x5 to (8,12), shot each
  -> Return (confirm walk, Case C expected) -> walk shots +1/+3/+6s
  -> p2 shot (read attack icon color) -> Up (attack select attempt) -> shot
  -> Down (standby) + Return (submit) -> map shot
  -> END: Down (empty (8,13)) -> Return MenuA -> Down -> Return (dlg)
     -> Left (YES) -> Return -> enemy-phase watch +7/+15/+23/+30/+33s
     -> turn-2 map shot
  Then WAIT for plan file /tmp/f7x-x2-plan.txt (poll 5s, timeout 1500s).
Phase B (from plan file, lines: KEY <key> <wait> | SHOT <name> | SLEEP <s>):
  executes the turn-2 plan (written after inspecting phase-A shots),
  logs DIFFs for consecutive phase-B shots, kills dosbox.
Log: logs/2026-12-03-f7-complete.log. No email. Own-pid kill only.
"""
import sys, time, os
sys.path.insert(0, '/home/hatch/workspace/fd2_x86/tools/f7u')
from f7x_drive98 import *

PLANF = '/tmp/f7x-x2-plan.txt'
log('=== ROUND X2 START: L walk turn 1 (9,17)->(8,12) + END, then pause for plan ===')
log('X2 phase A: p1 Left x1 bracket test, Up x5 to (8,12) (BFS cost 7=MV, via col 8 grass/tree), Return=walk, p2 icon check, standby submit, END, enemy watch')

p = launch('x2')
phaseB_shots = []
try:
    to_map('x2')  # f7x-x2-map
    time.sleep(2); shot('f7x-x2-map2')
    key('Left', 1.0); shot('f7x-x2-l1')
    key('Down', 1.0); shot('f7x-x2-d1')
    key('Down', 1.0); shot('f7x-x2-d2')
    key('Return', 1.5); shot('f7x-x2-status')
    key('Up', 1.0); shot('f7x-x2-p1')
    time.sleep(2); shot('f7x-x2-p1b')
    # p1 cursor test + walk north: Left x1 -> (8,17), Up x5 -> (8,12)
    key('Left', 1.0); shot('f7x-x2-p1L1')
    time.sleep(2); shot('f7x-x2-p1L1b')
    for i in range(1, 6):
        key('Up', 1.0); shot(f'f7x-x2-p1U{i}')
    key('Return', 1.0); shot('f7x-x2-walk1')
    time.sleep(2); shot('f7x-x2-walk2')
    time.sleep(3); shot('f7x-x2-walk3')
    time.sleep(4); shot('f7x-x2-p2')
    key('Up', 1.0); shot('f7x-x2-p2up')
    key('Down', 1.0); shot('f7x-x2-p2down')
    key('Return', 1.5); shot('f7x-x2-submitted')
    time.sleep(2); shot('f7x-x2-submitted2')
    # END turn: cursor should be at (8,12) L acted; Down to empty (8,13) -> MenuA
    key('Down', 1.0); shot('f7x-x2-endprep')
    key('Return', 1.5); shot('f7x-x2-menua')
    key('Down', 1.0); shot('f7x-x2-end')
    key('Return', 1.5); shot('f7x-x2-dlg')
    key('Left', 1.0); shot('f7x-x2-yes')
    key('Return', 2.0); shot('f7x-x2-go')
    time.sleep(7); shot('f7x-x2-e1')
    time.sleep(8); shot('f7x-x2-e2')
    time.sleep(8); shot('f7x-x2-e3')
    time.sleep(7); shot('f7x-x2-e4')
    time.sleep(3); shot('f7x-x2-e5')
    time.sleep(6); shot('f7x-x2-t2map')
    names = ['f7x-x2-map', 'f7x-x2-map2', 'f7x-x2-l1', 'f7x-x2-d1', 'f7x-x2-d2',
             'f7x-x2-status', 'f7x-x2-p1', 'f7x-x2-p1b', 'f7x-x2-p1L1', 'f7x-x2-p1L1b',
             'f7x-x2-p1U1', 'f7x-x2-p1U2', 'f7x-x2-p1U3', 'f7x-x2-p1U4', 'f7x-x2-p1U5',
             'f7x-x2-walk1', 'f7x-x2-walk2', 'f7x-x2-walk3', 'f7x-x2-p2', 'f7x-x2-p2up',
             'f7x-x2-p2down', 'f7x-x2-submitted', 'f7x-x2-submitted2',
             'f7x-x2-endprep', 'f7x-x2-menua', 'f7x-x2-end', 'f7x-x2-dlg',
             'f7x-x2-yes', 'f7x-x2-go', 'f7x-x2-e1', 'f7x-x2-e2', 'f7x-x2-e3',
             'f7x-x2-e4', 'f7x-x2-e5', 'f7x-x2-t2map']
    for a, b in zip(names, names[1:]):
        log(f'DIFF {a} -> {b} = {diff(a, b)} px')
        diffbox(a, b)
    # ---- pause for turn-2 plan ----
    log('X2 PHASE A DONE -- WAITING FOR PLAN FILE /tmp/f7x-x2-plan.txt (timeout 1500s)')
    t0 = time.time()
    while time.time() - t0 < 1500:
        if os.path.exists(PLANF):
            log('X2 PLAN FILE FOUND -- executing phase B')
            break
        time.sleep(5)
    else:
        log('X2 PLAN WAIT TIMEOUT -- ending round without phase B')
        raise SystemExit(0)
    # ---- phase B ----
    lines = [l.strip() for l in open(PLANF) if l.strip() and not l.strip().startswith('#')]
    for ln in lines:
        parts = ln.split()
        if parts[0] == 'KEY':
            k = parts[1]; w = float(parts[2]) if len(parts) > 2 else 1.0
            key(k, w)
        elif parts[0] == 'SHOT':
            shot(parts[1]); phaseB_shots.append(parts[1])
        elif parts[0] == 'SLEEP':
            s = float(parts[1]); log(f'SLEEP {s}s'); time.sleep(s)
        else:
            log(f'PLAN SKIP unknown line: {ln}')
    for a, b in zip(phaseB_shots, phaseB_shots[1:]):
        log(f'DIFF {a} -> {b} = {diff(a, b)} px')
        diffbox(a, b)
    log('X2 PHASE B DONE')
finally:
    kill_dosbox(p)
log('ROUND X2 DONE')
