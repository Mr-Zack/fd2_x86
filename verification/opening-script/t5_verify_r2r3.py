"""R2/R3 live verification (port, :99): drive the PORT (build/fd2x86)
through the full START flow and measure:
  R3: HUD appearance time after the battle cut-in (audit method: HUD
      region rows 161:195, cols 5:74 vs step-140 same region, >0.90,
      0.2 s sampling; original 1.89 s, port was 4.98 s).
  R2: after a march, the time until the ENEMY PHASE banner appears
      automatically (port log line + frames); original ~10 s.
      Then advance through the enemy/player banners and verify the
      manual END path still enters the enemy phase immediately.
Frames + result JSON in verification/opening-script/t5-r2r3/.
Run from the repo root. Uses FD2X86_TYPE_MS=5.
"""
import json, os, subprocess, sys, time
from pathlib import Path
import numpy as np
from PIL import Image

REPO = Path("/home/hatch/workspace/fd2_x86")
OUT = REPO / "verification" / "opening-script" / "t5-r2r3"
REF140 = REPO / "verification" / "opening-script" / "run2" / "native" / "step-140-native.png"

def sh(cmd, **kw):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True, **kw)

def shot(path):
    sh(f"DISPLAY=:99 import -window root {OUT / 'live-root.png'}")
    root = np.asarray(Image.open(OUT / "live-root.png").convert("RGB"))
    game = root[184:584, 192:832]
    assert game.shape == (400, 640, 3), game.shape
    Image.fromarray(game[::2, ::2]).save(path)
    return path

def key(k, wait=0.0):
    # Find the port window by ID (avoids paren-escaping in the
    # xdotool --name regex); :99 runs only the port during a probe.
    wids = sh("DISPLAY=:99 xdotool search --onlyvisible --name 'FD2'").stdout.split()
    for w in wids:
        name = sh(f"DISPLAY=:99 xdotool getwindowname {w}").stdout.strip()
        if "native port" in name:
            sh(f"DISPLAY=:99 xdotool key --window {w} {k}")
            break
    if wait:
        time.sleep(wait)

def hud_match(p):
    a = np.asarray(Image.open(p).convert("RGB")).astype(int)[161:195, 5:74]
    b = np.asarray(Image.open(REF140).convert("RGB")).astype(int)[161:195, 5:74]
    return float(np.mean(np.all(a == b, axis=2)))

def log_text():
    return (OUT / "live.log").read_text(errors="ignore")

def wait_log(pat, timeout):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if pat in log_text():
            return time.time()
        time.sleep(0.2)
    return None

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    result = {}
    env = dict(os.environ, DISPLAY=":99", FD2X86_TYPE_MS="5")
    logf = open(OUT / "live.log", "w")
    proc = subprocess.Popen(
        ["stdbuf", "-oL", "-eL", "./build/fd2x86", "--quit-after-ms", "400000"],
        stdout=logf, stderr=subprocess.STDOUT, env=env, cwd=str(REPO))
    try:
        assert wait_log("window 640x400 open", 15), "no title window"
        print("title window open", flush=True)
        time.sleep(1)
        key("Return")  # START
        assert wait_log("opening walk complete", 20), "no walk"
        print("walk complete", flush=True)
        assert wait_log("dialogue entry 33 sub 0 block 1/6", 30), "no dialogue"
        print("dialogue started", flush=True)
        for i in range(300):
            if "opening dialogue complete" in log_text():
                break
            key("Return")
            time.sleep(0.6)
        assert wait_log("opening dialogue complete", 20), "dialogue did not complete"
        print("dialogue complete (battle trigger)", flush=True)
        t_load = wait_log("opening battle loaded", 20)
        assert t_load, "battle never loaded"
        result["battle_loaded_t"] = t_load
        print("battle loaded", flush=True)
        # R3: sample the HUD region every 0.2 s.
        t_hud = None
        for i in range(60):
            time.sleep(0.2)
            shot(OUT / "hud-sample.png")
            m = hud_match(OUT / "hud-sample.png")
            if m > 0.90:
                t_hud = time.time()
                result["hud_delay_s"] = round(t_hud - t_load, 2)
                result["hud_match"] = round(m, 4)
                print(f"HUD detected: delay={result['hud_delay_s']}s match={m:.4f}", flush=True)
                break
        assert t_hud, "HUD never appeared"
        shot(OUT / "hud-frame.png")
        # March: Down to (7,15), Return (MenuA), Left (march),
        # Return (confirm), Return (YES).
        for k, w in [("Down", 0.8), ("Return", 1.0), ("Left", 0.8),
                     ("Return", 1.0), ("Return", 1.5)]:
            key(k, w)
        t_march = wait_log("march YES", 10)
        assert t_march, "march YES not in log"
        result["march_t"] = t_march
        print("march executed", flush=True)
        # R2: sample frames every 0.5 s for 15 s; the port log prints
        # "battle auto enemy phase" when it fires.
        banner_t = None
        for i in range(30):
            time.sleep(0.5)
            shot(OUT / f"march-post-{i:02d}.png")
            if "battle auto enemy phase" in log_text():
                banner_t = time.time()
                result["auto_enemy_phase_delay_s"] = round(banner_t - t_march, 2)
                print(f"auto enemy phase fired: {result['auto_enemy_phase_delay_s']}s after march", flush=True)
                break
        assert banner_t, "auto enemy phase never fired in 15 s"
        shot(OUT / "enemy-phase-banner.png")
        time.sleep(1.0)
        # Advance through the banners: key -> enemy AI runs ->
        # PLAYER PHASE banner; key -> new turn -> Map.
        key("Return", 1.5)
        shot(OUT / "player-phase-banner.png")
        key("Return", 1.5)
        shot(OUT / "turn2-map.png")
        print("advanced to turn 2 map", flush=True)
        # Manual END still works: the hero opens the status window
        # on Return (opening battle), so move to the empty tile
        # (7,15) first, then MenuA -> Down (END) -> Return ->
        # Return (YES) should enter the enemy phase immediately.
        t_end0 = time.time()
        for k, w in [("Down", 0.8), ("Return", 1.0), ("Down", 0.8),
                     ("Return", 1.0), ("Return", 1.5)]:
            key(k, w)
        t_end = wait_log("END YES -> enemy phase", 10)
        assert t_end, "manual END did not enter enemy phase"
        result["manual_end_delay_s"] = round(t_end - t_end0, 2)
        print(f"manual END entered enemy phase in {result['manual_end_delay_s']}s", flush=True)
        shot(OUT / "manual-end-banner.png")
        result["ok"] = True
    finally:
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
        logf.close()
    (OUT / "result.json").write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2), flush=True)
    return 0 if result.get("ok") else 1

if __name__ == "__main__":
    sys.exit(main())
