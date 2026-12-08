#!/usr/bin/env python3
"""fd2-4 task 11 verification: play each e1 sub 3..11 via --play-sub and
check (a) the process exits 0 with no 'no portrait' error, (b) the b0
portrait region matches the original frame's portrait region.

Usage: python3 t11_drive_port_sub.py
Outputs: t11-port-sub/port-s{S}-b0.png + port-sub-run.log
"""
import os, subprocess, sys, time
from pathlib import Path
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "t11-port-sub"
OUT.mkdir(exist_ok=True)
LOG = OUT / "port-sub-run.log"
BIN = Path.home() / "workspace/fd2_x86/build/fd2x86"
XDOTOOL = "/home/hatch/workspace/tools/xdotool/xdotool"
IMPORT = "/home/hatch/workspace/tools/imagemagick/bin/import"

# sub -> (original frame for b0, box side)
ORIG = {
    3: ("s1-battle11/dlg-127-dialogue_top.png", "top"),
    4: ("s1-battle125-6th-t13postbattle/dlg-141-dialogue_top.png", "top"),
    5: ("s1-battle49/dlg-154-dialogue_top.png", "top"),
    6: ("s1-battle55/dlg-171-dialogue_top.png", "top"),
    7: ("s1-battle125-6th-t13postbattle/dlg-191-dialogue_top.png", "top"),
    8: ("s1-battle125-6th-t13postbattle/dlg-195-dialogue_top.png", "top"),
    9: ("s1-battle125-6th-t13postbattle/dlg-196-dialogue_bottom.png", "bottom"),
    11: ("s1-battle11/dlg-126-dialogue_top.png", "top"),
}
# native-frame portrait regions: top box forward at (232,5) 80x80;
# bottom box mirrored, x8-87 y115-194 (from main.cpp comments).
REGIONS = {"top": (232, 5, 312, 85), "bottom": (8, 115, 88, 195)}

def log(msg):
    line = f"[{time.time():.1f}] {msg}"
    print(line, flush=True)
    with open(LOG, "a") as f:
        f.write(line + "\n")

def sh(cmd, **kw):
    return subprocess.run(cmd, shell=True, capture_output=True,
                          text=True, timeout=kw.get("timeout", 60))

def grab_native(path):
    sh(f"DISPLAY=:99 {IMPORT} -window root {path}")
    root = np.asarray(Image.open(path).convert("RGB"))
    nat = root[184:584, 192:832][::2, ::2]
    Image.fromarray(nat.astype("uint8")).save(path)
    return nat

def main():
    LOG.write_text("")
    env = dict(os.environ)
    env["DISPLAY"] = ":99"
    env["FD2X86_TYPE_MS"] = "5"
    env["PATH"] = ("/home/hatch/workspace/tools/xdotool:"
                   "/home/hatch/workspace/tools/imagemagick/bin:"
                   "/home/hatch/workspace/tools/uv/python/"
                   "cpython-3.12-linux-x86_64-gnu/bin:" + env["PATH"])
    results = {}
    for sub, (orig_rel, side) in ORIG.items():
        sh("pkill -9 -x fd2x86; sleep 1")
        logfile = OUT / f"port-s{sub}.log"
        with open(logfile, "w") as lf:
            proc = subprocess.Popen(
                ["stdbuf", "-oL", "-eL", str(BIN), "--play-sub", "1",
                 str(sub)],
                stdout=lf, stderr=subprocess.STDOUT, env=env,
                cwd=str(ROOT.parent))
        # wait for the window
        wid = None
        for _ in range(30):
            r = sh(f"DISPLAY=:99 {XDOTOOL} search --name "
                   "'FD2 \\(native port\\) - title'")
            if r.stdout.strip():
                wid = r.stdout.strip().splitlines()[0]
                break
            time.sleep(0.5)
        if not wid:
            log(f"s{sub}: NO WINDOW")
            results[sub] = "NO WINDOW"
            proc.kill()
            continue
        # let b0 type out (5 ms/glyph; longest b0 ~44 glyphs)
        time.sleep(1.2)
        fr = grab_native(OUT / f"port-s{sub}-b0.png")
        log(f"s{sub}: shot b0")
        # press Return until the process exits (blocks + 0xFFFD pauses)
        done = False
        for i in range(60):
            if proc.poll() is not None:
                done = True
                break
            sh(f"DISPLAY=:99 {XDOTOOL} key --window {wid} Return")
            time.sleep(0.35)
            if proc.poll() is not None:
                done = True
                break
        rc = proc.poll()
        if rc is None:
            proc.kill()
            rc = "TIMEOUT"
        logtext = logfile.read_text(errors="replace")
        noport = "no portrait in the table" in logtext
        nblocks = [l for l in logtext.splitlines()
                   if "dialogue entry 1 sub" in l]
        log(f"s{sub}: exit={rc} done={done} noportrait={noport} "
            f"blocks={nblocks}")
        # portrait comparison vs the original frame
        x0, y0, x1, y1 = REGIONS[side]
        port_crop = fr[y0:y1, x0:x1].astype(int)
        orig = np.asarray(Image.open(ROOT / orig_rel).convert("RGB"))
        if orig.shape[1] == 1024:  # root screenshot: crop native
            orig = orig[184:584, 192:832][::2, ::2]
        orig_crop = orig[y0:y1, x0:x1].astype(int)
        eq = float((port_crop == orig_crop).all(axis=2).mean())
        log(f"s{sub}: portrait region match vs orig {orig_rel} = {eq:.3f}")
        results[sub] = (rc, noport, eq)
        time.sleep(0.5)
    log(f"RESULTS: {results}")
    ok = all(isinstance(v, tuple) and v[0] == 0 and not v[1] and v[2] > 0.9
             for v in results.values())
    log("ALL PASS" if ok else "FAILURES PRESENT")
    return 0 if ok else 1

if __name__ == "__main__":
    sys.exit(main())
