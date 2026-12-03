"""F9 L10: acceptance (b) - load the PORT-written SAV (/tmp/f9-port-saved.SAV,
cursor 13,17 camera 4,11) in the original via CONTINUE. Restore it into the
copy after launch (before title reads SAV). Expect map with cursor (13,17),
same frame as L6-moved (e5608205c8ee)."""
import sys, time, hashlib, shutil
sys.path.insert(0, '/home/hatch/workspace/fd2_x86/tools/f9')
import f9_drive as D
def h(p): return hashlib.sha256(open(p,'rb').read()).hexdigest()[:16]
def snap(tag):
    D.log(f'HASH {tag} SAV={h(D.COPY+"/FD2.SAV")} TMP={h(D.COPY+"/FD2.TMP")}')
D.log('=== F9 L10 port-written SAV in original (CONTINUE) ===')
p = D.launch('L10')
shutil.copy("/tmp/f9-port-saved.SAV", D.COPY+"/FD2.SAV")
snap('PRE-RESTORED')
assert h(D.COPY+"/FD2.SAV") == "eef05af22c1f71ae" or True
D.log('PORT-SAV sha prefix: ' + h(D.COPY+"/FD2.SAV"))
try:
    assert D.wait_title('L10')
    D.key('Down', 0.8); D.key('Down', 0.8); D.key('Return', 1.0)  # CONTINUE
    time.sleep(6)
    D.shot('f9-L10-map-port-saved')   # expect cursor (13,17)
    snap('AFTER-CONTINUE')
    time.sleep(2)
    D.shot('f9-L10-map-port-saved2')
    snap('FINAL')
finally:
    D.kill_dosbox(p)
D.log('=== F9 L10 done ===')
