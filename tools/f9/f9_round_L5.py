"""F9 L5: CONTINUE -> battle map -> menu A p1 -> p2 -> Left (save) -> confirm YES.
Records FD2.SAV hash/diff at each step."""
import sys, time, hashlib, os, shutil
sys.path.insert(0, '/home/hatch/workspace/fd2_x86/tools/f9')
import f9_drive as D
def h(p): return hashlib.sha256(open(p,'rb').read()).hexdigest()[:16]
def snap(tag):
    s=h(D.COPY+"/FD2.SAV"); t=h(D.COPY+"/FD2.TMP")
    D.log(f'HASH {tag} SAV={s} TMP={t}')
    return s
D.log('=== F9 L5 save-entry hunt (menu A p2 Left) ===')
D.fresh_copy()
shutil.copy(D.COPY+"/FD2.SAV", "/tmp/f9-sav-before.bin")
shutil.copy(D.COPY+"/FD2.TMP", "/tmp/f9-tmp-before.bin")
snap('PRE')
p = D.launch('L5')
try:
    assert D.wait_title('L5')
    D.key('Down', 0.8); D.key('Down', 0.8); D.key('Return', 1.0)  # CONTINUE
    time.sleep(6)
    D.shot('f9-L5-map')
    snap('AFTER-CONTINUE')
    D.key('Return', 1.5)  # menu A p1 (cursor on empty tile)
    D.shot('f9-L5-menua-p1')
    D.key('Return', 1.5)  # default action 0 -> p2 (19df7)
    D.shot('f9-L5-menua-p2')
    D.key('Left', 1.0)    # p2 action 1 = save (包)
    D.shot('f9-L5-p2-left')
    D.key('Return', 1.5)  # confirm dialog?
    D.shot('f9-L5-save-dlg')
    snap('AFTER-SAVE-DLG')
    D.key('Left', 1.0)    # YES (default NO)
    D.shot('f9-L5-save-yes')
    D.key('Return', 2.0)
    D.shot('f9-L5-save-done')
    time.sleep(2)
    D.shot('f9-L5-save-done2')
    snap('AFTER-SAVE')
    D.key('Escape', 1.0); time.sleep(1); D.shot('f9-L5-esc1')
    D.key('Escape', 1.0); time.sleep(1); D.shot('f9-L5-esc2')
    snap('FINAL')
finally:
    D.kill_dosbox(p)
D.log('=== F9 L5 done ===')
