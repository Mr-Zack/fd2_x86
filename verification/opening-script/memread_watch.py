#!/usr/bin/env python3
"""S1 125 live memory read: watch for the T11 enemy phase, freeze the
bot + DOSBox-X via the Debugger MCP TCP protocol, dump the DS segment,
decode the unit table (wave units), resume.

Usage:
    # 1. Start this FIRST (it listens on 127.0.0.1:58991 for DOSBox-X).
    # 2. Start the bot with the debug DOSBox-X (S1_DOSBOX_BIN=...,
    #    S1_MCP_PORT=58991) on Xvfb :99, output dir s1-battle125.
    # 3. This script watches for enemy-phase-t11-01.png, waits a few
    #    seconds for the wave to spawn/act, then reads memory.
    python3 memread_watch.py --battle-dir s1-battle125 --port 58991 \
        --dump /home/hatch/workspace/s1-t11-units.bin --wait-after-banner 8

Protocol (DOSBox-X README.debugger): server sends REQ <id> <cmd>;
DOSBox-X replies BEGIN <id> OK|ERR, output lines, END <id>.
One command pending at a time.

Read sequence (S1-T8-MEMREAD-PLAN.md §3.3):
    REQ n BREAK
    REQ n EXEC CPU            -> parse DS selector from register dump
    REQ n EXEC SELINFO <DS>   -> confirm DS limit >= 0x4000
    REQ n EXEC MEMDUMPBIN <DS>:0 4000 <dumpfile>   (new-style colon form)
    REQ n EXEC RUN            -> resume emulation

Unit table (S1-VICTORY-TRIGGER.md §1.3): base DS:0x3a45, count
DS:0x3beb, 0x50 bytes/unit. unit i at 0x3a45 + i*0x50.
    byte+0/+1: tile x/y; byte+5: flags (bit0 disappeared, bit7 acted);
    byte+6: faction (2 friendly, 1 enemy A, 0 enemy B); byte+7: class;
    byte+0x21: level; word+0x40: HP; word+0x42: max HP.
    The 5 level-up stats are at 0x37/0x39/0x3e/0x42/0x46 (0x42 = max HP).
DS-relative offsets only -- never a hard-coded flat address (the LE
binary loads at a different linear address every session).

Safety: read-only (MEMDUMPBIN/CPU/SELINFO/RUN only). Freeze < 10 s
(the bot's shortest timeout is wait_ring 6 s). SIGSTOP the bot first
so it cannot send keys while frozen, SIGCONT after RUN.
"""
import argparse
import os
import re
import signal
import socket
import subprocess
import sys
import time

TABLE = 0x3A45
COUNT_OFF = 0x3BEB
TURN_OFF = 0x3BEF
SCENE_OFF = 0x3C03
ECC_OFF = 0x3ECC
REC = 0x50
DUMP_LEN = 0x4000


def log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


class MCP:
    def __init__(self, port):
        self.port = port
        self.next_id = 1

    def listen(self, timeout=1800):
        s = socket.socket()
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("127.0.0.1", self.port))
        s.listen(1)
        s.settimeout(timeout)
        log(f"listening on 127.0.0.1:{self.port} (start DOSBox-X now)")
        self.conn, addr = s.accept()
        log(f"DOSBox-X connected from {addr}")
        self.conn.settimeout(60)
        self.f = self.conn.makefile("rw", buffering=1,
                                    encoding="ascii", errors="replace")
        s.close()

    def req(self, cmd):
        i = self.next_id
        self.next_id += 1
        self.f.write(f"REQ {i} {cmd}\n")
        first = self.f.readline()
        if not first:
            raise IOError("MCP connection closed by DOSBox-X")
        ok = first.startswith(f"BEGIN {i} OK")
        lines = []
        while True:
            line = self.f.readline()
            if not line:
                raise IOError("MCP connection closed mid-response")
            if line.startswith(f"END {i}"):
                break
            lines.append(line.rstrip("\n"))
        return ok, lines


def find_bot_pid(battle_dir):
    """Find the s1_battle.py python process for this battle dir."""
    out = subprocess.run(["pgrep", "-af", "s1_battle.py"],
                         capture_output=True, text=True).stdout
    for line in out.splitlines():
        if battle_dir in line:
            return int(line.split()[0])
    # fallback: any s1_battle.py
    for line in out.splitlines():
        return int(line.split()[0])
    return None


def parse_ds(cpu_lines):
    """Extract the DS selector from CPU register output."""
    text = "\n".join(cpu_lines)
    # Forms seen: "DS=00B7", "DS: 00B7", "DS 00B7", "DS=0x00B7"
    m = re.search(r"\bDS\s*[:=]?\s*0[xX]?([0-9A-Fa-f]{2,4})\b", text)
    if m:
        return m.group(1).upper()
    raise ValueError("DS selector not found in CPU output:\n" + text[:2000])


def decode_dump(path):
    data = open(path, "rb").read()
    log(f"dump size {len(data)} bytes")
    if len(data) < 0x3C75:
        raise ValueError(f"dump too short ({len(data)} < 0x3c75)")
    count = data[COUNT_OFF]
    turn = data[TURN_OFF]
    scene = data[SCENE_OFF]
    ecc = data[ECC_OFF]
    log(f"unit_count={count} turn={turn} scene={scene} 3ecc={ecc}")
    units = []
    for i in range(count):
        off = TABLE + i * REC
        u = data[off:off + REC]
        x, y = u[0], u[1]
        flags, faction, cls = u[5], u[6], u[7]
        level = u[0x21]
        hp = int.from_bytes(u[0x40:0x42], "little")
        maxhp = int.from_bytes(u[0x42:0x44], "little")
        # The 5 level-up stats (0x37/0x39/0x3e/0x42/0x46); 0x42 is max HP.
        s37 = u[0x37]
        s39 = u[0x39]
        s3e = u[0x3E]
        s46 = u[0x46]
        units.append(dict(i=i, x=x, y=y, flags=flags, faction=faction,
                          cls=cls, level=level, hp=hp, maxhp=maxhp,
                          s37=s37, s39=s39, s3e=s3e, s46=s46))
    return count, turn, scene, ecc, units


def validate(units):
    """Sanity-check the decoded table (S1-T8-MEMREAD-PLAN.md §2.3)."""
    problems = []
    if len(units) < 3:
        problems.append("fewer than 3 units")
        return problems
    # unit 0/1/2 should be the party (faction 2, max HP 42/48/50).
    for i, want_hp in ((0, 42), (1, 48), (2, 50)):
        u = units[i]
        if u["faction"] != 2:
            problems.append(f"unit {i} faction={u['faction']} (want 2)")
        if u["maxhp"] != want_hp:
            problems.append(f"unit {i} maxhp={u['maxhp']} (want {want_hp})")
        if not (0 <= u["x"] <= 23 and 0 <= u["y"] <= 23):
            problems.append(f"unit {i} tile=({u['x']},{u['y']}) out of map")
    return problems


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--battle-dir", required=True,
                    help="bot output dir, e.g. s1-battle125 (relative to "
                         "verification/opening-script)")
    ap.add_argument("--port", type=int, default=58991)
    ap.add_argument("--dump", default="/home/hatch/workspace/s1-t11-units.bin")
    ap.add_argument("--wait-after-banner", type=float, default=8,
                    help="seconds after enemy-phase-t11-01.png appears "
                         "before freezing (wave spawns at phase start)")
    ap.add_argument("--trigger", default="enemy-phase-t11-01.png")
    args = ap.parse_args()

    base = os.path.join(os.path.expanduser("~"), "workspace", "fd2_x86",
                        "verification", "opening-script")
    bdir = os.path.join(base, args.battle_dir)
    trigger = os.path.join(bdir, args.trigger)
    log(f"watching {trigger}")

    mcp = MCP(args.port)
    mcp.listen()

    # Wait for the T11 enemy phase to start.
    while not os.path.exists(trigger):
        time.sleep(0.5)
    log(f"trigger seen: {args.trigger}")
    log(f"waiting {args.wait_after_banner}s for the wave to spawn/act ...")
    time.sleep(args.wait_after_banner)

    bot_pid = find_bot_pid(args.battle_dir)
    log(f"bot pid={bot_pid}")
    t0 = time.time()
    try:
        if bot_pid:
            os.kill(bot_pid, signal.SIGSTOP)
            log("SIGSTOP bot")
        ok, _ = mcp.req("BREAK")
        log(f"BREAK -> {'OK' if ok else 'ERR'}")
        ok, cpu = mcp.req("EXEC CPU")
        log(f"EXEC CPU -> {'OK' if ok else 'ERR'} ({len(cpu)} lines)")
        ds = parse_ds(cpu)
        log(f"DS selector = {ds}")
        ok, sel = mcp.req(f"EXEC SELINFO {ds}")
        log(f"EXEC SELINFO {ds} -> {'OK' if ok else 'ERR'}")
        for ln in sel:
            log(f"  selinfo: {ln}")
        ok, dump_lines = mcp.req(
            f"EXEC MEMDUMPBIN {ds}:0 {DUMP_LEN} {args.dump}")
        log(f"EXEC MEMDUMPBIN -> {'OK' if ok else 'ERR'}")
        for ln in dump_lines:
            log(f"  memdump: {ln}")
        ok, _ = mcp.req("EXEC RUN")
        log(f"EXEC RUN -> {'OK' if ok else 'ERR'}")
    finally:
        if bot_pid:
            os.kill(bot_pid, signal.SIGCONT)
            log("SIGCONT bot")
    log(f"frozen for {time.time() - t0:.1f}s")

    if not os.path.exists(args.dump):
        log(f"ERROR: dump file {args.dump} not created")
        return 1
    count, turn, scene, ecc, units = decode_dump(args.dump)
    problems = validate(units)
    if problems:
        log("VALIDATION PROBLEMS (DS may be the wrong segment):")
        for p in problems:
            log(f"  !! {p}")
    else:
        log("validation OK (units 0/1/2 = party, max HP 42/48/50)")
    print("\n=== UNIT TABLE (DS:0x3a45, %d units, turn=%d scene=%d 3ecc=%d) ==="
          % (count, turn, scene, ecc))
    for u in units:
        print(f"unit {u['i']:2d}: tile=({u['x']:2d},{u['y']:2d}) "
              f"disappeared={bool(u['flags'] & 1)} acted={bool(u['flags'] & 0x80)} "
              f"faction={u['faction']} class={u['cls']} level={u['level']} "
              f"HP={u['hp']}/{u['maxhp']} "
              f"stats[0x37]={u['s37']} [0x39]={u['s39']} [0x3e]={u['s3e']} [0x46]={u['s46']}")
    # Save a machine-readable copy next to the dump.
    import json
    with open(args.dump + ".json", "w") as fh:
        json.dump({"count": count, "turn": turn, "scene": scene, "ecc": ecc,
                   "units": units, "validation_problems": problems}, fh, indent=1)
    log(f"wrote {args.dump}.json")
    return 0 if not problems else 2


if __name__ == "__main__":
    sys.exit(main())
