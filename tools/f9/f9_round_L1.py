"""F9 L1: LOAD menu baseline. Fresh copy, title, Down->LOAD, Return -> slot list."""
import sys, time, subprocess, hashlib, os
sys.path.insert(0, '/home/hatch/workspace/fd2_x86/tools/f9')
import f9_drive as D

def h(p):
    return hashlib.sha256(open(p,'rb').read()).hexdigest()[:16]
D.log('=== F9 L1 LOAD menu baseline ===')
D.fresh_copy()
D.log(f'PRE SAV sha={h(D.COPY+"/FD2.SAV")} size={os.path.getsize(D.COPY+"/FD2.SAV")} TMP sha={h(D.COPY+"/FD2.TMP")} size={os.path.getsize(D.COPY+"/FD2.TMP")}')
p = D.launch('L1')
try:
    ok = D.wait_title('L1')
    D.log(f'title ok={ok}')
    if not ok: raise RuntimeError('no title')
    D.key('Down', 0.8)
    D.shot('f9-L1-loadsel')
    D.key('Return', 1.0)
    time.sleep(2)
    D.shot('f9-L1-slotlist')
    time.sleep(6)
    D.shot('f9-L1-slotlist-8s')
    D.log(f'POST SAV sha={h(D.COPY+"/FD2.SAV")} TMP sha={h(D.COPY+"/FD2.TMP")}')
finally:
    D.kill_dosbox(p)
D.log('=== F9 L1 done ===')
