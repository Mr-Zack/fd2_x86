"""Regenerate /tmp/f7u-title-ref-strict.png (wiped by VM replacement).
Launch DOSBox on a fresh copy, wait for the title (~45s), capture root +
strict frame, save the strict frame as the reference wait_title() needs."""
import sys, time, os
sys.path.insert(0, '/home/hatch/workspace/fd2_x86/tools/f9')
import f9_drive as D
D.log('=== regen title ref ===')
D.fresh_copy()
p = D.launch('REFGEN')
try:
    time.sleep(48)
    root = os.path.join(D.V, 'f9-title-refgen.png')
    import subprocess
    subprocess.run(['import', '-window', 'root', root], check=True)
    strict = D.strict(root, '/tmp/f7u-title-ref-strict.png')
    import hashlib
    print('ref strict md5:', hashlib.md5(open(strict,'rb').read()).hexdigest())
    D.log('title ref regenerated')
finally:
    D.kill_dosbox(p)
