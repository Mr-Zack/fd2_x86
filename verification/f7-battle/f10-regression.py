import subprocess, sys, os, hashlib
import numpy as np
from PIL import Image
BIN='/home/hatch/workspace/fd2_x86/build-final/fd2x86'
F7='/home/hatch/workspace/fd2_x86/verification/f7-battle'
OUT='/tmp/f10/f7'; SOUT='/tmp/f10/f7-strict'
os.makedirs(OUT,exist_ok=True); os.makedirs(SOUT,exist_ok=True)
def load(p):
    if p.endswith('.ppm'):
        with open(p,'rb') as f:
            assert f.readline().strip()==b'P6'
            w,h=map(int,f.readline().split()); assert int(f.readline().strip())==255
            return np.frombuffer(f.read(),dtype=np.uint8).reshape(h,w,3).astype(int)
    return np.asarray(Image.open(p).convert('RGB')).astype(int)
def strict_frame(src):
    """Re-extract 320x200 strict frame from a saved 1024x768 original
    screenshot. Geometry established empirically in F10: the F5 native
    crop (game rows 201:601, cols 192:832, stride-2) reproduces the
    lost /tmp *-strict.png frames exactly (march-menu step-01 vs
    f7C-ret-hero.png = 0 diff); per-file content-box detection gives a
    624x393 rect and is wrong here (map frames have black borders)."""
    dst=os.path.join(SOUT, os.path.basename(src).replace('.png','-strict.png'))
    if not os.path.exists(dst):
        im=np.asarray(Image.open(src).convert('RGB')).astype(int)
        im2=im[201:601,192:832][::2,::2]
        assert im2.shape==(200,320,3), im2.shape
        Image.fromarray(im2.astype(np.uint8)).save(dst)
        print(f'  strict-extract {os.path.basename(src)}: F5 native crop md5={hashlib.md5(open(dst,"rb").read()).hexdigest()[:12]}')
    return dst
def run_seq(name, seq, phase, step, refpng, expect):
    d=os.path.join(OUT,name)
    r=subprocess.run([BIN,'--map','3','--sprites','--battle','--battle-sequence',seq,
                      '--sprite-phase',str(phase),'--dump-steps',d,'--no-window'],
                     capture_output=True,text=True)
    assert r.returncode==0, r.stderr
    pf=load(os.path.join(d,f'step-{step:02d}.ppm'))
    rf=load(strict_frame(os.path.join(F7,refpng)))
    assert pf.shape==rf.shape, (pf.shape, rf.shape)
    diff=int(np.any(pf!=rf,axis=2).sum())
    verdict='PASS' if diff==expect else ('PASS*' if diff<expect else 'MISMATCH')
    print(f'{name}: seq={seq} phase={phase} step={step} vs {refpng}: {64000-diff}/64000, {diff} differ (F7记录 {expect}) -> {verdict}')
    return diff, expect
cases=[
 ('march-menu','Return',0,1,'f7C-ret-hero.png',0),
 ('march-confirm','Return,Left,Return',1,3,'f7C-menuA-left-ret.png',60),
 ('march-map','Return,Left,Return,Return',1,4,'f7B-m4-wait-04.png',0),
 ('end-confirm','Return,Down,Return',0,3,'f7C-menuA2-down-ret.png',0),
 ('turn2-map','Return,Down,Return,Return,Return,Return',0,6,'f7D-now.png',0),
 ('war-report','Return,Down,Return,Return,Return,Return,Space,Return',0,8,'f7E-menu-space-ret.png',178),
 ('enemy-status','Down,Down,Return',0,3,'f7C-ret-enemy.png',1329),
]
bad=0
for c in cases:
    d,e=run_seq(*c)
    if d>e: bad+=1
print('F7 UI REGRESSION:', 'ALL WITHIN F7-RECORDED TOLERANCES' if bad==0 else f'{bad} CASE(S) WORSE THAN F7 RECORD')
sys.exit(0 if bad==0 else 1)
