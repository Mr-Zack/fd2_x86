"""F9 L9: load the L8-saved slot 3. Restore /tmp/f9-sav-slot3.bin into the copy
after launch (before title reads SAV). Title LOAD -> slot list (slot 3 should
now show chapter 4) -> Down x2 -> Return -> camp."""
import sys, time, hashlib, shutil
sys.path.insert(0, '/home/hatch/workspace/fd2_x86/tools/f9')
import f9_drive as D
def h(p): return hashlib.sha256(open(p,'rb').read()).hexdigest()[:16]
def snap(tag):
    D.log(f'HASH {tag} SAV={h(D.COPY+"/FD2.SAV")} TMP={h(D.COPY+"/FD2.TMP")}')
D.log('=== F9 L9 load slot 3 (saved by L8) ===')
p = D.launch('L9')
shutil.copy("/tmp/f9-sav-slot3.bin", D.COPY+"/FD2.SAV")
snap('PRE-RESTORED')
assert h(D.COPY+"/FD2.SAV") == "0314c17f2328eda4", "restore failed"
try:
    assert D.wait_title('L9')
    D.key('Down', 0.8); D.key('Return', 1.0)  # LOAD
    time.sleep(4)
    D.shot('f9-L9-slotlist')      # slot 3 should show chapter 4
    D.key('Down', 0.8); D.key('Down', 0.8)  # slot 3
    D.shot('f9-L9-slot3sel')
    D.key('Return', 1.0)
    time.sleep(5)
    D.shot('f9-L9-camp')          # camp, chapter 4
    snap('AFTER-LOAD-SLOT3')
finally:
    D.kill_dosbox(p)
D.log('=== F9 L9 done ===')
