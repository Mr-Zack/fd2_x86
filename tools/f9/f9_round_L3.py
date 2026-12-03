"""F9 L3: title LOAD -> select slot 2 (Down x0? slot list starts at 1), Return, record map."""
import sys, time, subprocess, hashlib, os
sys.path.insert(0, '/home/hatch/workspace/fd2_x86/tools/f9')
import f9_drive as D
def h(p): return hashlib.sha256(open(p,'rb').read()).hexdigest()[:16]
D.log('=== F9 L3 LOAD slot 2 ===')
D.fresh_copy()
D.log(f'PRE SAV sha={h(D.COPY+"/FD2.SAV")} TMP sha={h(D.COPY+"/FD2.TMP")}')
p = D.launch('L3')
try:
    assert D.wait_title('L3')
    D.key('Down', 0.8)   # START -> LOAD
    D.key('Return', 1.0)
    time.sleep(2)
    D.shot('f9-L3-slotlist')
    D.key('Down', 0.8)   # slot 1 -> slot 2
    D.shot('f9-L3-slot2sel')
    D.key('Return', 1.0)  # select slot 2
    time.sleep(3)
    D.shot('f9-L3-after-ret')
    time.sleep(6)
    D.shot('f9-L3-after-ret-9s')
    D.log(f'POST SAV sha={h(D.COPY+"/FD2.SAV")} TMP sha={h(D.COPY+"/FD2.TMP")}')
finally:
    D.kill_dosbox(p)
D.log('=== F9 L3 done ===')
