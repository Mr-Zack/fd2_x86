#!/usr/bin/env python3
"""PTY bridge for the debug DOSBox-X (S1 125, plan §4).

A separate process (NOT the bot) so that SIGSTOPping the bot does not
stop the control path. It owns the PTY master fd for the debug
DOSBox-X and forwards debugger commands from a Unix socket to it,
while draining the PTY output to a log file (ncurses escape sequences
are NOT parsed -- the success signal is MEMDUMP.BIN appearing).

Usage (spawned by s1_bot.py start() in PTY mode):
    python3 pty_bridge.py <master_fd> <socket_path> <pty_log_path>
The master fd is inherited from the parent (pass_fds).

Protocol on the socket (one line per command, newline-terminated):
    <debugger command, e.g. CPU, SELINFO B7, MEMDUMPBIN B7 0 4000, RUN>
The bridge writes the line + newline to the PTY master. It replies
"OK\\n" after writing. Send "QUIT\\n" to stop the bridge.
"""
import os
import socket
import sys
import threading


def main():
    master_fd = int(sys.argv[1])
    sock_path = sys.argv[2]
    log_path = sys.argv[3]
    # The PTY master must stay open; keep our copy.
    logf = open(log_path, "ab", buffering=0)

    stop = threading.Event()

    def drain():
        """Read the PTY master and append raw bytes to the log."""
        while not stop.is_set():
            try:
                data = os.read(master_fd, 65536)
            except OSError:
                break
            if not data:
                break
            try:
                logf.write(data)
            except OSError:
                break
        stop.set()

    t = threading.Thread(target=drain, daemon=True)
    t.start()

    # Remove a stale socket, then listen.
    try:
        os.unlink(sock_path)
    except FileNotFoundError:
        pass
    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    srv.bind(sock_path)
    srv.listen(1)
    srv.settimeout(0.5)
    print(f"[pty-bridge] listening on {sock_path}", flush=True)
    while not stop.is_set():
        try:
            conn, _ = srv.accept()
        except socket.timeout:
            continue
        except OSError:
            break
        with conn:
            f = conn.makefile("rb")
            for raw in f:
                line = raw.decode("ascii", "replace").rstrip("\r\n")
                if line.strip().upper() == "QUIT":
                    conn.sendall(b"OK\n")
                    stop.set()
                    break
                if not line.strip():
                    continue
                try:
                    os.write(master_fd, (line + "\n").encode("ascii"))
                    conn.sendall(b"OK\n")
                except OSError as e:
                    try:
                        conn.sendall(f"ERR {e}\n".encode("ascii"))
                    except OSError:
                        pass
                    break
        # One-shot per connection is fine; keep listening for the next.
    try:
        srv.close()
    except OSError:
        pass
    try:
        os.unlink(sock_path)
    except OSError:
        pass
    print("[pty-bridge] exiting", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
