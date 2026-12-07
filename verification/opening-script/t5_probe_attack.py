"""T5 attack probe (original): drive to the battle, have the hero attack
the bandit leader once (Return->status, Up->p1, move to (9,15), Return,
Up->attack, Return, Return), then screenshot + log the trace.
Frames in verification/opening-script/t5-probe5/.
"""
import hashlib, os, subprocess, sys, time
from pathlib import Path
import numpy as np
from PIL import Image

REPO = Path("/home/hatch/workspace/fd2_x86")
OUT = REPO / "verification" / "opening-script" / "t5-probe5"
ORIG = Path("/home/hatch/workspace/fd2")
COPY = Path("/tmp/fd2-t5-probe5")
CONF = REPO / "verification" / "opening-script" / "dosbox-fd2-t1.conf"
EXE_SHA = "8f4fdf4a86826b9e6a45a9464d30f313c2506febc67162d4a349094d566cb96b"
SAV_SHA = "1ed49d725b5efb667fb0a4c869b0a05b7a01aebca0f0b15ea61006550fe662af"
REF138 = REPO / "verification" / "opening-script" / "run2" / "native" / "step-138-native.png"
REF140 = REPO / "verification" / "opening-script" / "run2" / "native" / "step-140-native.png"

def sh(cmd, **kw):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True, **kw)

def sha256(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def find_window():
    for _ in range(10):
        r = sh("DISPLAY=:99 xdotool search --name 'DOSBox'")
        for w in r.stdout.split():
            n = sh(f"DISPLAY=:99 xdotool getwindowname {w}").stdout
            if "FD2" in n and "Quit" not in n:
                return w
        time.sleep(1)
    return None

def grab_native(path):
    raw = OUT / "probe-root.png"
    sh(f"DISPLAY=:99 import -window root {raw}")
    root = np.asarray(Image.open(raw).convert("RGB"))
    game = root[201:601, 192:832]
    Image.fromarray(game[::2, ::2]).save(path)
    return path

def key(wid, k):
    sh(f"DISPLAY=:99 xdotool key --window {wid} {k}")

def frame_match(p, ref):
    a = np.asarray(Image.open(p).convert("RGB")).astype(int)
    b = np.asarray(Image.open(ref).convert("RGB")).astype(int)
    return float(np.mean(np.all(a == b, axis=2)))

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    sh(f"rm -rf {COPY}")
    sh(f"cp -a {ORIG} {COPY}")
    assert sha256(COPY / "FD2.EXE") == EXE_SHA
    assert sha256(COPY / "FD2.SAV") == SAV_SHA
    CONF.write_text(
        "[sdl]\nfullscreen=false\nfulldouble=false\nfullresolution=original\n"
        "windowresolution=1024x768\noutput=surface\nautolock=false\nwaitonerror=true\n\n"
        "[dosbox]\nmachine=svga_s3\nmemsize=16\n\n[cpu]\ncore=auto\ncycles=auto\n\n"
        "[mixer]\nnosound=false\nrate=44100\n\n[sblaster]\nsbtype=sb16\nsbbase=220\nirq=7\ndma=1\nhdma=5\n\n"
        "[autoexec]\nmount c %s\nc:\nFD2.EXE\n" % COPY)
    logf = open(OUT / "probe-dosbox.log", "w")
    proc = subprocess.Popen(
        ["/lib64/ld-linux-x86-64.so.2", "/usr/bin/dosbox-x", "-conf", str(CONF)],
        stdout=logf, stderr=subprocess.STDOUT,
        env=dict(os.environ, DISPLAY=":99"), cwd=str(REPO))
    try:
        wid = find_window()
        assert wid, "DOSBox window did not appear"
        print("DOSBox window:", wid, flush=True)
        time.sleep(3)
        for _ in range(6):
            key(wid, "Return"); time.sleep(1.5)
        deadline = time.time() + 900
        cut_path = OUT / "probe-cut-in.png"
        found = False
        while time.time() < deadline:
            key(wid, "Return"); time.sleep(0.8)
            grab_native(cut_path)
            if frame_match(cut_path, REF138) > 0.90:
                print("battle cut-in detected", flush=True); found = True; break
        if not found:
            print("FAIL: no battle cut-in", flush=True); return 1
        hud_path = OUT / "probe-hud.png"
        for i in range(40):
            time.sleep(0.5)
            grab_native(hud_path)
            if frame_match(hud_path, REF140) > 0.90:
                print("HUD up", flush=True); break
        # Hero attacks the leader: status, p1, move to (9,15), attack.
        # Cursor starts on hero (7,14).
        key(wid, "Return"); time.sleep(1.0)
        grab_native(OUT / "atk-status.png")
        key(wid, "Up"); time.sleep(1.0)
        grab_native(OUT / "atk-p1.png")
        # p1 cursor (7,14) -> (9,15): Right, Right, Down
        for k in ["Right", "Right", "Down"]:
            key(wid, k); time.sleep(0.6)
        grab_native(OUT / "atk-p1-moved.png")
        key(wid, "Return"); time.sleep(1.5)  # walk -> p2
        grab_native(OUT / "atk-p2.png")
        key(wid, "Up"); time.sleep(0.8)      # select attack
        key(wid, "Return"); time.sleep(1.0)  # target select
        grab_native(OUT / "atk-target.png")
        key(wid, "Return"); time.sleep(2.5)  # confirm -> combat
        grab_native(OUT / "atk-after.png")
        print("attack sequence done, frames saved", flush=True)
        return 0
    finally:
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
        logf.close()
        print("original FD2.EXE SHA still:", sha256(ORIG / "FD2.EXE") == EXE_SHA, flush=True)

if __name__ == "__main__":
    sys.exit(main())
