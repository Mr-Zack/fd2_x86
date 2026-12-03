"""F9 L6: CONTINUE -> move cursor Right x3 Down x2 -> menu A p2 Left -> save YES.
Diff FD2.SAV vs pre-save copy to prove the save writes."""
import sys, time, hashlib, os, shutil, subprocess
sys.path.insert(0, '/home/hatch/workspace/fd2_x86/tools/f9')
import f9_drive as D
def h(p): return hashlib.sha256(open(p,'rb').read()).hexdigest()[:16]
def snap(tag):
    D.log(f'HASH {tag} SAV={h(D.COPY+"/FD2.SAV")} TMP={h(D.COPY+"/FD2.TMP")}')
D.log('=== F9 L6 save with moved cursor ===')
D.fresh_copy()
shutil.copy(D.COPY+"/FD2.SAV", "/tmp/f9-sav-before.bin")
snap('PRE')
p = D.launch('L6')
try:
    assert D.wait_title('L6')
    D.key('Down', 0.8); D.key('Down', 0.8); D.key('Return', 1.0)  # CONTINUE
    time.sleep(6)
    D.shot('f9-L6-map')
    D.key('Right', 0.8); D.key('Right', 0.8); D.key('Right', 0.8)
    D.key('Down', 0.8); D.key('Down', 0.8)
    D.shot('f9-L6-moved')
    D.key('Return', 1.5)  # menu A p1
    D.key('Return', 1.5)  # p2
    D.key('Left', 1.0)    # save
    D.key('Return', 1.5)  # dialog
    D.shot('f9-L6-save-dlg')
    D.key('Left', 1.0)    # YES
    D.key('Return', 2.0)  # save!
    D.shot('f9-L6-save-done')
    time.sleep(1)
    snap('AFTER-SAVE')
    D.key('Escape', 1.0); time.sleep(1); D.shot('f9-L6-esc1')
finally:
    D.kill_dosbox(p)
D.log('=== F9 L6 done ===')
# diff outside dosbox
r = subprocess.run(['python3','-c', '''
import hashlib
a=open("/tmp/f9-sav-before.bin","rb").read()
b=open("/tmp/fd2-f9-copy/FD2.SAV","rb").read()
print("sizes:", len(a), len(b), "identical:", a==b)
print("sha before:", hashlib.sha256(a).hexdigest()[:16], "after:", hashlib.sha256(b).hexdigest()[:16])
diff=[i for i in range(min(len(a),len(b))) if a[i]!=b[i]]
print("diff byte count:", len(diff))
if diff:
    print("diff offsets:", [hex(i) for i in diff[:64]])
'''], capture_output=True, text=True)
print(r.stdout); print(r.stderr)
D.log('DIFF-RESULT ' + r.stdout.replace('\n',' | '))
