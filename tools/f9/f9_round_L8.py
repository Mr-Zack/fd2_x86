"""F9 L8: slot save. Title LOAD slot 2 -> camp (deploy menu, option 0) -> Return
-> system menu 29300 -> Right (option 1 = save) -> Return -> slot UI -> Down x2
(slot 3) -> Return -> save. Diff FD2.SAV afterwards."""
import sys, time, hashlib, shutil, subprocess
sys.path.insert(0, '/home/hatch/workspace/fd2_x86/tools/f9')
import f9_drive as D
def h(p): return hashlib.sha256(open(p,'rb').read()).hexdigest()[:16]
def snap(tag):
    D.log(f'HASH {tag} SAV={h(D.COPY+"/FD2.SAV")} TMP={h(D.COPY+"/FD2.TMP")}')
D.log('=== F9 L8 slot save to slot 3 ===')
D.fresh_copy()
shutil.copy(D.COPY+"/FD2.SAV", "/tmp/f9-sav-before.bin")
snap('PRE')
p = D.launch('L8')
try:
    assert D.wait_title('L8')
    D.key('Down', 0.8); D.key('Return', 1.0)  # LOAD
    time.sleep(4)
    D.shot('f9-L8-slotlist')
    D.key('Down', 0.8)  # slot 2
    D.shot('f9-L8-slot2sel')
    D.key('Return', 1.0)
    time.sleep(5)
    D.shot('f9-L8-camp')          # deploy menu, option 0
    D.key('Return', 1.5)          # 2670e(0) -> 29300 system menu
    D.shot('f9-L8-sysmenu')
    D.key('Right', 1.0)           # option 1 = save-to-slot
    D.shot('f9-L8-sysmenu-save')
    D.key('Return', 1.5)          # 2968d(1) slot UI
    D.shot('f9-L8-slotui')
    D.key('Down', 0.8); D.key('Down', 0.8)  # slot 3
    D.shot('f9-L8-slot3sel')
    D.key('Return', 2.0)          # save to slot 3
    D.shot('f9-L8-slot-saved')
    time.sleep(2)
    D.shot('f9-L8-slot-saved2')
    snap('AFTER-SLOT-SAVE')
finally:
    D.kill_dosbox(p)
D.log('=== F9 L8 done ===')
r = subprocess.run(['python3','-c', '''
import hashlib
a=open("/tmp/f9-sav-before.bin","rb").read()
b=open("/tmp/fd2-f9-copy/FD2.SAV","rb").read()
print("sizes:", len(a), len(b), "identical:", a==b)
print("sha before:", hashlib.sha256(a).hexdigest()[:16], "after:", hashlib.sha256(b).hexdigest()[:16])
diff=[i for i in range(min(len(a),len(b))) if a[i]!=b[i]]
print("diff byte count:", len(diff))
if diff:
    print("diff range:", hex(min(diff)), "-", hex(max(diff)))
    # group into ranges
    ranges=[]; s=diff[0]; prev=diff[0]
    for i in diff[1:]:
        if i==prev+1: prev=i
        else: ranges.append((s,prev)); s=i; prev=i
    ranges.append((s,prev))
    print("ranges:", [(hex(x),hex(y),y-x+1) for x,y in ranges])
'''], capture_output=True, text=True)
print(r.stdout); print(r.stderr)
D.log('DIFF-RESULT ' + r.stdout.replace('\n',' | '))
