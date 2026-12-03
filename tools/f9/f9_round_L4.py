"""F9 L4: load slot 2, then probe the camp scene keys: Right, Left, Down, Return, Esc."""
import sys, time, hashlib, os
sys.path.insert(0, '/home/hatch/workspace/fd2_x86/tools/f9')
import f9_drive as D
def h(p): return hashlib.sha256(open(p,'rb').read()).hexdigest()[:16]
D.log('=== F9 L4 camp scene probe (slot 2) ===')
D.fresh_copy()
p = D.launch('L4')
try:
    assert D.wait_title('L4')
    D.key('Down', 0.8); D.key('Return', 1.0); time.sleep(2)
    D.key('Down', 0.8); D.key('Return', 1.0); time.sleep(3)
    D.shot('f9-L4-camp')
    for k in ['Right','Right','Left','Down','Up']:
        D.key(k, 1.2); D.shot(f'f9-L4-{k.lower()}')
    D.key('Return', 1.0); time.sleep(2); D.shot('f9-L4-ret')
    time.sleep(3); D.shot('f9-L4-ret2')
    D.key('Escape', 1.0); time.sleep(2); D.shot('f9-L4-esc')
    D.log(f'POST SAV sha={h(D.COPY+"/FD2.SAV")} TMP sha={h(D.COPY+"/FD2.TMP")}')
finally:
    D.kill_dosbox(p)
D.log('=== F9 L4 done ===')
