"""F9 L7: load consistency on the L6 copy (SAV already has cursor 13,17 saved).
CONTINUE -> verify cursor at (13,17) -> move cursor away -> menu A p2 Right (LOAD)
-> YES -> reload -> verify cursor back at (13,17). NO fresh copy."""
import sys, time, hashlib, shutil
sys.path.insert(0, '/home/hatch/workspace/fd2_x86/tools/f9')
import f9_drive as D
def h(p): return hashlib.sha256(open(p,'rb').read()).hexdigest()[:16]
def snap(tag):
    D.log(f'HASH {tag} SAV={h(D.COPY+"/FD2.SAV")} TMP={h(D.COPY+"/FD2.TMP")}')
D.log('=== F9 L7 load consistency (reuse L6 copy) ===')
shutil.copy(D.COPY+"/FD2.SAV", "/tmp/f9-sav-l6saved.bin")
snap('PRE')
p = D.launch('L7')
try:
    assert D.wait_title('L7')
    D.key('Down', 0.8); D.key('Down', 0.8); D.key('Return', 1.0)  # CONTINUE
    time.sleep(6)
    D.shot('f9-L7-map-saved-cursor')   # expect cursor (13,17)
    snap('AFTER-CONTINUE')
    D.key('Left', 0.8); D.key('Left', 0.8); D.key('Up', 0.8)  # cursor away -> (11,16)
    D.shot('f9-L7-moved-away')
    D.key('Return', 1.5)  # menu A p1
    D.key('Return', 1.5)  # p2
    D.key('Right', 1.0)   # load (action 2)
    D.key('Return', 1.5)  # dialog
    D.shot('f9-L7-load-dlg')
    snap('AFTER-LOAD-DLG')
    D.key('Left', 1.0)    # YES
    D.key('Return', 2.0)
    time.sleep(8)
    D.shot('f9-L7-reload-8s')
    time.sleep(6)
    D.shot('f9-L7-reload-14s')   # expect map, cursor back at (13,17)
    snap('AFTER-LOAD')
finally:
    D.kill_dosbox(p)
D.log('=== F9 L7 done ===')
