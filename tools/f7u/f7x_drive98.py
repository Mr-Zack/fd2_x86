#!/usr/bin/env python3
"""F7W driver: isolated copy of f7u_drive for display :98.

Why: the parallel debugger round runs its own DOSBox-X on :99; sharing
:99 made root screenshots see the debugger's window (its config menu
was on top) and title polling never matched. This driver runs on a
separate Xvfb :98, mounts its own copy /tmp/fd2-f7x-copy, and NEVER
pkills other dosbox-x processes (kill_dosbox kills only our own pid).
Fresh-copy flow otherwise identical: cp -a + diff -r + EXE SHA check.
Log: logs/2026-12-03-f7-complete.log.
"""
import subprocess, time, sys, os, hashlib
os.environ['DISPLAY'] = ':98'
HOME = os.path.expanduser('~')
V = f'{HOME}/workspace/fd2_x86/verification/f7-battle'
LOGF = f'{HOME}/workspace/fd2_x86/logs/2026-12-03-f7-complete.log'
CONF = f'{HOME}/workspace/fd2_x86/baseline/dosbox-fd2-f7x.conf'
ORIG = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'data')
COPY = '/tmp/fd2-f7x-copy'

def log(msg):
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    print(line, flush=True)
    with open(LOGF, 'a') as f:
        f.write(line + '\n')

def fresh_copy():
    # NOTE: no pkill here -- another agent's DOSBox-X shares this VM.
    subprocess.run(['rm', '-rf', COPY], check=True)
    subprocess.run(['cp', '-a', ORIG, COPY], check=True)
    r = subprocess.run(['diff', '-r', ORIG, COPY], capture_output=True)
    assert r.returncode == 0, 'copy diff failed'
    h = subprocess.run(['sha256sum', COPY + '/FD2.EXE'], capture_output=True, text=True).stdout.split()[0]
    assert h == '8f4fdf4a86826b9e6a45a9464d30f313c2506febc67162d4a349094d566cb96b', h
    log('FRESH COPY OK sha256=8f4fdf4a... (display :98, copy /tmp/fd2-f7x-copy)')

GEOM = None

def detect_geom(root_path):
    import numpy as np
    from PIL import Image
    im = np.asarray(Image.open(root_path).convert('RGB')).astype(int)
    grey = (np.abs(im - np.array([63, 63, 63])).sum(axis=2) == 0)
    counts = grey.sum(axis=1)
    menubar = np.where(counts > 400)[0]
    assert len(menubar), 'menu bar not found'
    mb = int(menubar.max())
    sub = im[mb + 1:, :, :]
    nonblack = (sub.sum(axis=2) > 10)
    rows = np.where(nonblack.sum(axis=1) > 100)[0]
    cols = np.where(nonblack.sum(axis=0) > 100)[0]
    y0, y1 = int(rows.min()) + mb + 1, int(rows.max()) + mb + 1
    x0, x1 = int(cols.min()), int(cols.max())
    log(f'GEOM menu_bottom={mb} game=({x0},{y0})-({x1},{y1}) size={x1 - x0 + 1}x{y1 - y0 + 1}')
    return (x0, y0, x1, y1)

def strict(src, dst):
    import numpy as np
    from PIL import Image
    global GEOM
    im = np.asarray(Image.open(src).convert('RGB'))
    if GEOM is None:
        GEOM = detect_geom(src)
    x0, y0, x1, y1 = GEOM
    crop = im[y0:y1 + 1, x0:x1 + 1]
    if crop.shape[0] == 400 and crop.shape[1] == 640:
        im2 = crop[::2, ::2]
    else:
        im2 = np.asarray(Image.fromarray(crop).resize((320, 200), Image.NEAREST))
    Image.fromarray(im2).save(dst)
    return dst

def shot(name):
    root = os.path.join(V, name + '.png')
    subprocess.run(['import', '-window', 'root', root], check=True)
    s = strict(root, os.path.join(V, name + '-strict.png'))
    md5 = hashlib.md5(open(s, 'rb').read()).hexdigest()[:12]
    log(f'SHOT {name} strict-md5={md5}')
    return md5

def diff(a, b):
    import numpy as np
    from PIL import Image
    pa = os.path.join(V, a + '-strict.png'); pb = os.path.join(V, b + '-strict.png')
    if not (os.path.exists(pa) and os.path.exists(pb)):
        return None
    x = np.asarray(Image.open(pa).convert('RGB')).astype(int)
    y = np.asarray(Image.open(pb).convert('RGB')).astype(int)
    return int((np.abs(x - y).sum(axis=2) > 0).sum())

def diffbox(a, b):
    """Bounding box of changed pixels between two strict frames; logs it."""
    import numpy as np
    from PIL import Image
    pa = os.path.join(V, a + '-strict.png'); pb = os.path.join(V, b + '-strict.png')
    if not (os.path.exists(pa) and os.path.exists(pb)):
        return None
    x = np.asarray(Image.open(pa).convert('RGB')).astype(int)
    y = np.asarray(Image.open(pb).convert('RGB')).astype(int)
    d = (np.abs(x - y).sum(axis=2) > 0)
    ys, xs = np.where(d)
    if len(xs) == 0:
        log(f'DIFFBOX {a} -> {b} = 0 px (identical)')
        return 0
    log(f'DIFFBOX {a} -> {b} = {len(xs)} px x[{xs.min()},{xs.max()}] y[{ys.min()},{ys.max()}]')
    return int(len(xs))

WID = None
def find_window():
    global WID
    for _ in range(30):
        r = subprocess.run(['xdotool', 'search', '--name', 'DOSBox'], capture_output=True, text=True)
        ids = [l for l in r.stdout.splitlines() if l.strip()]
        if ids:
            WID = ids[0]
            log(f'dosbox window id={WID} (display :98)')
            return WID
        time.sleep(1)
    raise RuntimeError('no DOSBox window found')

def key(k, wait=1.0):
    subprocess.run(['xdotool', 'key', '--window', WID, k], check=True)
    log(f'KEY {k}')
    time.sleep(wait)

def launch(roundtag):
    global GEOM
    GEOM = None
    fresh_copy()
    logf = open(f'{HOME}/workspace/fd2_x86/logs/dosbox-f7x-{roundtag}.log', 'w')
    p = subprocess.Popen(['/lib64/ld-linux-x86-64.so.2', '/usr/bin/dosbox-x',
                          '-conf', CONF], stdout=logf, stderr=subprocess.STDOUT)
    log(f'LAUNCH dosbox pid={p.pid} round={roundtag} display :98')
    find_window()
    return p

def kill_dosbox(p):
    try:
        p.kill()
    except Exception:
        pass
    try:
        p.wait(timeout=5)
    except Exception:
        pass
    time.sleep(1)
    log('DOSBOX KILLED (own pid only; other agents untouched)')

def wait_title(roundtag, timeout=300):
    import numpy as np
    from PIL import Image
    ref = np.asarray(Image.open('/tmp/f7u-title-ref-strict.png').convert('RGB')).astype(int)
    t0 = time.time()
    n = 0
    while time.time() - t0 < timeout:
        root = os.path.join(V, f'f7x-{roundtag}-poll{n}.png')
        subprocess.run(['import', '-window', 'root', root], check=True)
        try:
            g = detect_geom(root)
        except Exception as e:
            log(f'TITLE POLL {n} geom fail: {e}')
            os.remove(root); n += 1; time.sleep(5); continue
        global GEOM
        GEOM = g
        sp = os.path.join(V, f'f7x-{roundtag}-poll{n}-strict.png')
        strict(root, sp)
        cur = np.asarray(Image.open(sp).convert('RGB')).astype(int)
        d = int((np.abs(cur - ref).sum(axis=2) > 0).sum())
        log(f'TITLE POLL {n} t={time.time() - t0:.0f}s strict-diff_vs_ref={d} geom={g}')
        if d < 3000:
            log('TITLE REACHED')
            os.rename(root, os.path.join(V, f'f7x-{roundtag}-title.png'))
            os.rename(sp, os.path.join(V, f'f7x-{roundtag}-title-strict.png'))
            return True
        os.remove(root); os.remove(sp)
        n += 1
        time.sleep(5)
    log('TITLE POLL TIMEOUT')
    return False

def to_map(roundtag):
    if not wait_title(roundtag):
        raise RuntimeError('title not reached')
    key('Down', 0.8); key('Down', 0.8); key('Return', 1.0)
    time.sleep(6)  # TURN banner ~4s
    shot(f'f7x-{roundtag}-map')

if __name__ == '__main__':
    pass
