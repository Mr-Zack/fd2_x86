#!/usr/bin/env python3
"""Smoke test for the PTY path (s1_bot.py S1_DOSBOX_PTY mode + pty_bridge.py).

Spawns /bin/cat on a PTY slave (same setsid + TIOCSCTTY preexec as
the bot), starts pty_bridge.py on the master, sends a command through
the Unix socket, and checks it reaches the PTY (cat echoes it into
the PTY log). Does NOT need DOSBox-X.
"""
import fcntl
import os
import pty
import socket
import subprocess
import sys
import termios
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TMP = "/tmp/pty-smoke"
os.makedirs(TMP, exist_ok=True)
sock = os.path.join(TMP, "sock")
plog = os.path.join(TMP, "pty.log")
for p in (sock, plog):
    try:
        os.unlink(p)
    except FileNotFoundError:
        pass

master_fd, slave_fd = pty.openpty()
bridge = subprocess.Popen(
    [sys.executable, os.path.join(HERE, "pty_bridge.py"),
     str(master_fd), sock, plog],
    pass_fds=(master_fd,), close_fds=True,
    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _preexec():
    os.setsid()
    fcntl.ioctl(slave_fd, termios.TIOCSCTTY, 0)


cat = subprocess.Popen(
    ["/bin/cat"], stdin=slave_fd, stdout=slave_fd, stderr=slave_fd,
    preexec_fn=_preexec, close_fds=True)
os.close(slave_fd)
print(f"bridge pid={bridge.pid} cat pid={cat.pid} sock={sock}")

# Wait for the socket, then send a command through it.
for _ in range(20):
    if os.path.exists(sock):
        break
    time.sleep(0.25)
assert os.path.exists(sock), "bridge socket never appeared"
s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
s.settimeout(5)
s.connect(sock)
s.sendall(b"PTY_SMOKE_TEST_123\n")
print("bridge reply:", s.recv(1024).decode().strip())
s.close()
time.sleep(1.0)
text = open(plog, "rb").read().decode("ascii", "replace")
print("pty log contains echo:", "PTY_SMOKE_TEST_123" in text)
assert "PTY_SMOKE_TEST_123" in text, "command did not reach the PTY"

# Stop the bridge and the cat.
s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
s.settimeout(5)
s.connect(sock)
s.sendall(b"QUIT\n")
print("bridge quit reply:", s.recv(1024).decode().strip())
s.close()
cat.terminate()
cat.wait(timeout=5)
bridge.wait(timeout=5)
print("PTY SMOKE TEST PASSED")
