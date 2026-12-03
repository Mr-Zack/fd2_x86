"""F9 L7b: load consistency, corrected. launch() fresh-copies, so restore the
L6-saved SAV (cursor 13,17) into the copy immediately after launch, before the
title menu reads FD2.SAV (~40s intro). Then CONTINUE -> move away -> LOAD -> YES
-> reload -> verify cursor back at (13,17)."""
import sys, time, hashlib, shutil
sys.path.insert(0, '/home/hatch/workspace/fd2_x86/tools/f9')
import f9_drive as D
def h(p): return hashlib.sha256(open(p,'rb').read()).hexdigest()[:16]
def snap(tag):
    D.log(f'HASH {tag} SAV={h(D.COPY+"/FD2.SAV")} TMP={h(D.COPY+"/FD2.TMP")}')
D.log('=== F9 L7b load consistency (L6-saved SAV restored after launch) ===')
p = D.launch('L7b')
shutil.copy("/tmp/f9-sav-l6saved.bin", D.COPY+"/FD2.SAV")
snap('PRE-RESTORED')
assert h(D.COPY+"/FD2.SAV") == "eef05af22c1f71ae", "restore failed"
try:
    assert D.wait_title('L7b')
    D.key('Down', 0.8); D.key('Down', 0.8); D.key('Return', 1.0)  # CONTINUE
    time.sleep(6)
    D.shot('f9-L7b-map-saved-cursor')   # expect cursor (13,17)
    snap('AFTER-CONTINUE')
    D.key('Left', 0.8); D.key('Left', 0.8); D.key('Up', 0.8)  # cursor away -> (11,16)
    D.shot('f9-L7b-moved-away')
    D.key('Return', 1.5)  # menu A p1
    D.key('Return', 1.5)  # p2
    D.key('Right', 1.0)   # load (action 2)
    D.key('Return', 1.5)  # dialog
    D.shot('f9-L7b-load-dlg')
    snap('AFTER-LOAD-DLG')
    D.key('Left', 1.0)    # YES
    D.key('Return', 2.0)
    time.sleep(8)
    D.shot('f9-L7b-reload-8s')
    time.sleep(6)
    D.shot('f9-L7b-reload-14s')   # expect map, cursor back at (13,17)
    snap('AFTER-LOAD')
finally:
    D.kill_dosbox(p)
D.log('=== F9 L7b done ===')
