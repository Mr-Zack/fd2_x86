#!/usr/bin/env python3
"""Smoke test the debug DOSBox-X debugger (S1 125, plan §4).

Starts the debug DOSBox-X (bin/dosbox-x) on a PTY with the FD2
conf, waits for the FD2 window, sends Alt+Pause (enter debugger),
sends CPU via the bridge socket, and checks the PTY log for register
output (DS=...). Then sends RUN and quits. Does NOT run the battle.
"""
import fcntl
import os
import pty
import re
import socket
import subprocess
import sys
import termios
import time

# Reuse the watcher's scan/decode logic so the smoke test checks the
# same code path the real run uses (S1-125-MEMREAD-FAIL-125.md fix).
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from memread_watch_pty import SCAN_BASE, SCAN_LEN, find_table, decode_dump, validate

REPO = os.path.expanduser("~/workspace/fd2_x86")
BIN = os.path.expanduser("~/workspace/tools/dosbox-x-debug/bin/dosbox-x")
TMP = "/tmp/dbg-smoke"
os.makedirs(TMP, exist_ok=True)
sock = os.path.join(TMP, "sock")
plog = os.path.join(TMP, "pty.log")
for p in (sock, plog):
    try:
        os.unlink(p)
    except FileNotFoundError:
        pass
# Remove a stale MEMDUMP.BIN so its appearance is a fresh signal.
for p in (os.path.join(REPO, "MEMDUMP.BIN"),):
    try:
        os.unlink(p)
    except FileNotFoundError:
        pass

conf = os.path.join(TMP, "dosbox-fd2-smoke.conf")
copy_dir = os.path.join(TMP, "fd2-copy")
subprocess.run(["rm", "-rf", copy_dir], check=True)
subprocess.run(["cp", "-a", os.path.expanduser("~/workspace/fd2"), copy_dir],
               check=True)
open(conf, "w").write(
    "[sdl]\nfullscreen=false\nfulldouble=false\nfullresolution=original\n"
    "windowresolution=1024x768\noutput=surface\nautolock=false\n"
    "waitonerror=true\n\n[dosbox]\nmachine=svga_s3\nmemsize=16\n\n"
    "[cpu]\ncore=auto\ncycles=auto\n\n[mixer]\nnosound=false\nrate=44100\n\n"
    "[sblaster]\nsbtype=sb16\nsbbase=220\nirq=7\ndma=1\nhdma=5\n\n"
    "[autoexec]\nmount c %s\nc:\nFD2.EXE\n" % copy_dir)

master_fd, slave_fd = pty.openpty()
bridge = subprocess.Popen(
    [sys.executable, os.path.join(REPO, "verification", "opening-script",
                                  "pty_bridge.py"),
     str(master_fd), sock, plog],
    pass_fds=(master_fd,), close_fds=True,
    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _preexec():
    os.setsid()
    fcntl.ioctl(slave_fd, termios.TIOCSCTTY, 0)


dos = subprocess.Popen(
    ["/lib64/ld-linux-x86-64.so.2", BIN, "-conf", conf],
    stdin=slave_fd, stdout=slave_fd, stderr=slave_fd,
    preexec_fn=_preexec, close_fds=True,
    # ncurses debugger needs a real TERM (shell has TERM=dumb).
    env=dict(os.environ, DISPLAY=":99", TERM="xterm"), cwd=REPO)
os.close(slave_fd)
print(f"debug dosbox pid={dos.pid} bridge pid={bridge.pid}")

# Wait for the FD2 window.
wid = None
for _ in range(30):
    out = subprocess.run(["xdotool", "search", "--name", "FD2"],
                         capture_output=True, text=True,
                         env=dict(os.environ, DISPLAY=":99")).stdout
    for w in out.split():
        name = subprocess.run(["xdotool", "getwindowname", w],
                              capture_output=True, text=True,
                              env=dict(os.environ, DISPLAY=":99")).stdout
        if "FD2" in name and "Quit" not in name:
            wid = w
            break
    if wid:
        break
    time.sleep(1)
print("window:", wid)
assert wid, "FD2 window did not appear"
time.sleep(5)  # let the game boot to the title / first scene

# Wait for the bridge socket, enter the debugger, ask for CPU.
for _ in range(20):
    if os.path.exists(sock):
        break
    time.sleep(0.25)
assert os.path.exists(sock), "bridge socket never appeared"


def send(cmd):
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(10)
    s.connect(sock)
    s.sendall((cmd + "\n").encode("ascii"))
    resp = s.recv(1024).decode("ascii", "replace").strip()
    s.close()
    return resp


subprocess.run(["xdotool", "windowactivate", "--sync", wid],
               env=dict(os.environ, DISPLAY=":99"), capture_output=True)
subprocess.run(["xdotool", "key", "--window", wid, "alt+Pause"],
               env=dict(os.environ, DISPLAY=":99"), capture_output=True)
print("sent alt+Pause")
time.sleep(2.0)
print("CPU ->", send("CPU"))
time.sleep(1.5)
ansi = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|\x1b\][^\x07]*\x07|\x1b[@-Z\\-_]")
text = ansi.sub("", open(plog, "rb").read().decode("ascii", "replace"))
print("--- PTY log (last 1500 chars) ---")
print(text[-1500:])
m = re.search(r"\bDS\s*[:=]\s*([0-9A-Fa-f]{4})", text)
print("DS found:", m.group(1) if m else None)
if m:
    ds = m.group(1).upper()
    print("SELINFO ->", send(f"SELINFO {ds}"))
    time.sleep(1.0)
    # Scan dump (flat-model fix): high linear memory, hex length.
    print("MEMDUMPBIN ->",
          send(f"MEMDUMPBIN {ds} {SCAN_BASE:X} {SCAN_LEN:X}"))
    dump_path = os.path.join(REPO, "MEMDUMP.BIN")
    for _ in range(60):
        if os.path.exists(dump_path) and \
                os.path.getsize(dump_path) >= SCAN_LEN:
            print(f"MEMDUMP.BIN appeared: {os.path.getsize(dump_path)} bytes")
            break
        time.sleep(0.5)
    else:
        print("MEMDUMP.BIN did NOT appear / did not reach full size")
        dump_path = None
    if dump_path:
        # CONTENT CHECK (not just "file exists" -- that is how the
        # 125 5th-run dump failure slipped through): the dump must be
        # SCAN_LEN bytes. The scan range is now the WIDE 0x0-0x400000
        # (Zack 2026-12-07), so the dump intentionally starts at
        # linear 0 and the IVT/DOS strings at the start are EXPECTED
        # -- the old "not low memory" check no longer applies.
        # If the unit table happens to be populated, decode it and
        # assert count>=3 and max HP 42/48/50.
        data = open(dump_path, "rb").read()
        assert len(data) == SCAN_LEN, \
            f"dump size {len(data)} != scan length {SCAN_LEN} (hex bug?)"
        print(f"dump size OK: {len(data)} bytes == SCAN_LEN")
        base = find_table(data)
        if base is not None:
            count, turn, scene, ecc, units, _b, _info = decode_dump(dump_path)
            problems = validate(units)
            print(f"unit table found at file offset {base:#x} "
                  f"(linear {SCAN_BASE + base:#x}), count={count}")
            assert not problems, f"validation problems: {problems}"
            print("CONTENT CHECK PASSED (units 0/1/2 max HP 42/48/50)")
        else:
            # Title screen: the battle unit table is not populated
            # yet, so "not found" is expected. The widened dump
            # (0x0-0x400000) intentionally starts at linear 0, so
            # the IVT entry / COMMAND strings at the start are
            # expected -- instead assert the dump actually captured
            # real memory (substantial nonzero content), not an
            # empty/failed dump.
            nonzero = sum(1 for b in data if b != 0)
            assert nonzero > 100000, \
                f"dump is nearly empty ({nonzero} nonzero bytes)"
            print("table not found (expected at title screen); "
                  f"dump has {nonzero} nonzero bytes -- mechanism OK")
print("RUN ->", send("RUN"))
time.sleep(1.0)
# Quit the game (close the window) and clean up.
subprocess.run(["xdotool", "key", "--window", wid, "ctrl+F9"],
               env=dict(os.environ, DISPLAY=":99"), capture_output=True)
time.sleep(1.0)
try:
    dos.terminate()
    dos.wait(timeout=5)
except Exception:
    dos.kill()
try:
    send("QUIT")
except Exception:
    pass
try:
    bridge.wait(timeout=5)
except Exception:
    bridge.kill()
print("DEBUGGER SMOKE TEST DONE")
