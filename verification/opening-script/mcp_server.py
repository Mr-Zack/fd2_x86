#!/usr/bin/env python3
"""DOSBox-X Debugger MCP listener + memory-read client (S1 125).

Listens on 127.0.0.1:58991 for the DOSBox-X debug build's MCP TCP
connection (DOSBox-X is the TCP *client*; it connects to us). Sends
REQ commands and reads BEGIN/END responses, one command at a time
(serial, as the protocol requires).

Usage (started BEFORE the debug DOSBox-X):
    python3 mcp_server.py --port 58991 --dump /path/to/units.bin
Then the watcher (memread_watch.py) drives it via a control file, or
run interactively: it accepts commands on stdin once connected.

Protocol (DOSBox-X README.debugger, Debugger MCP control protocol):
    server -> REQ <id> PING | BREAK | EXEC <debugger cmd>
    dosbox -> BEGIN <id> OK | ERR
              <zero or more output lines>
              END <id>
Only one command may be pending at a time.

Memory read sequence (S1-T8-MEMREAD-PLAN.md §3.3):
    REQ 1 BREAK
    REQ 2 EXEC CPU            -> read DS selector from registers
    REQ 3 EXEC SELINFO <DS>   -> check DS base/limit (>= 0x4000)
    REQ 4 EXEC MEMDUMPBIN <DS>:0 4000 <dumpfile>   (new-style, colon form)
    REQ 5 EXEC RUN            -> resume emulation
"""
import argparse
import socket
import sys
import threading
import time


class MCPClient:
    def __init__(self, port):
        self.port = port
        self.sock = None
        self.conn = None
        self.f = None
        self.next_id = 1
        self.lock = threading.Lock()

    def listen(self, timeout=300):
        s = socket.socket()
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("127.0.0.1", self.port))
        s.listen(1)
        s.settimeout(timeout)
        print(f"[mcp] listening on 127.0.0.1:{self.port} ...", flush=True)
        self.conn, addr = s.accept()
        print(f"[mcp] DOSBox-X connected from {addr}", flush=True)
        self.conn.settimeout(60)
        self.f = self.conn.makefile("rw", buffering=1,
                                    encoding="ascii", errors="replace")
        s.close()

    def req(self, cmd):
        """Send one REQ command, return (ok, [output lines])."""
        with self.lock:
            i = self.next_id
            self.next_id += 1
            self.f.write(f"REQ {i} {cmd}\n")
            first = self.f.readline()
            if not first:
                raise IOError("MCP connection closed by DOSBox-X")
            ok = first.startswith(f"BEGIN {i} OK")
            if first.startswith(f"BEGIN {i} ERR"):
                ok = False
            lines = []
            while True:
                line = self.f.readline()
                if not line:
                    raise IOError("MCP connection closed mid-response")
                if line.startswith(f"END {i}"):
                    break
                lines.append(line.rstrip("\n"))
            return ok, lines


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=58991)
    ap.add_argument("--ctl", default="/tmp/mcp-ctl.txt",
                    help="control file: watcher appends one command per line; "
                         "this server executes them in order and appends "
                         "results to <ctl>.out")
    args = ap.parse_args()

    mcp = MCPClient(args.port)
    mcp.listen()
    print("[mcp] ready; watching control file", args.ctl, flush=True)
    out = open(args.ctl + ".out", "a", buffering=1)
    seen = 0
    while True:
        try:
            with open(args.ctl) as fh:
                cmds = [l.rstrip("\n") for l in fh if l.strip()]
        except FileNotFoundError:
            cmds = []
        for cmd in cmds[seen:]:
            seen += 1
            if cmd.strip().upper() == "QUIT":
                print("[mcp] QUIT received", flush=True)
                return 0
            t0 = time.time()
            try:
                ok, lines = mcp.req(cmd)
            except Exception as e:  # noqa: BLE001
                out.write(f"### {cmd}\nERROR {e!r}\n")
                print(f"[mcp] {cmd} -> ERROR {e!r}", flush=True)
                continue
            out.write(f"### {cmd}\n{'OK' if ok else 'ERR'}\n")
            for ln in lines:
                out.write(ln + "\n")
            out.write(f"--- ({time.time() - t0:.2f}s)\n")
            print(f"[mcp] {cmd} -> {'OK' if ok else 'ERR'} "
                  f"({len(lines)} lines, {time.time() - t0:.2f}s)", flush=True)
        time.sleep(0.2)


if __name__ == "__main__":
    sys.exit(main())
