"""F9 L11: close the loop - load the PORT-written SAV in the original,
operate (move cursor Left,Up), save with the original, then the port reads
the re-saved file. Restore /tmp/f9-port-saved.SAV after launch."""
import sys, time, hashlib, shutil, subprocess
sys.path.insert(0, '/home/hatch/workspace/fd2_x86/tools/f9')
import f9_drive as D
def h(p): return hashlib.sha256(open(p,'rb').read()).hexdigest()[:16]
def snap(tag):
    D.log(f'HASH {tag} SAV={h(D.COPY+"/FD2.SAV")} TMP={h(D.COPY+"/FD2.TMP")}')
D.log('=== F9 L11 port file -> original operates -> original saves ===')
p = D.launch('L11')
shutil.copy("/tmp/f9-port-saved.SAV", D.COPY+"/FD2.SAV")
snap('PRE-RESTORED')
try:
    assert D.wait_title('L11')
    D.key('Down', 0.8); D.key('Down', 0.8); D.key('Return', 1.0)  # CONTINUE
    time.sleep(6)
    D.shot('f9-L11-map-port')     # cursor (13,17)
    D.key('Left', 0.8); D.key('Up', 0.8)  # cursor -> (12,16)
    D.shot('f9-L11-moved')
    D.key('Return', 1.5)  # menu A p1
    D.key('Return', 1.5)  # p2
    D.key('Left', 1.0)    # save
    D.key('Return', 1.5)  # dialog
    D.key('Left', 1.0)    # YES
    D.key('Return', 2.0)  # save!
    D.shot('f9-L11-save-done')
    snap('AFTER-RESAVE')
finally:
    D.kill_dosbox(p)
shutil.copy(D.COPY+"/FD2.SAV", "/tmp/f9-resaved-by-orig.SAV")
D.log('=== F9 L11 done ===')
