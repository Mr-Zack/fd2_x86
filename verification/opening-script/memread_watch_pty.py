#!/usr/bin/env python3
"""S1 125 live memory read, PTY variant (plan §4, 2024.03.01 build).

The 2024.03.01 debug build has NO MCP protocol, so the debugger
(ncurses UI) runs on a terminal. The bot (s1_bot.py, S1_DOSBOX_PTY=1)
spawns the debug DOSBox-X on a PTY slave and a separate pty_bridge.py
helper that owns the PTY master and forwards debugger commands from a
Unix socket (dosbox-pty.sock in the battle output dir).

This watcher:
  1. Waits for enemy-phase-t11-01.png (T11 enemy phase started),
     then waits --wait-after-banner seconds for the wave to spawn/act.
  2. SIGSTOPs the bot (so it cannot send keys while frozen).
  3. xdotool Alt+Pause on the DOSBox window (enter the debugger).
  4. Via the Unix socket, sends debugger commands to the PTY:
       CPU            -> read the DS selector from the PTY log
       SELINFO <DS>   -> confirm the DS descriptor (flat, base 0)
       MEMDUMPBIN <DS> <SCAN_BASE:X> <SCAN_LEN:X>   (hex args; the
                         file lands in the DOSBox CWD as MEMDUMP.BIN)
       RUN            -> resume emulation
     The CPU/SELINFO output is read back from the PTY log
     (dosbox-pty.log); ANSI escape sequences are stripped before
     regexing. The success signal is MEMDUMP.BIN appearing -- the
     ncurses output is NOT parsed for the dump itself.
  5. SIGCONTs the bot, locates the unit table via the pointer recipe
     (S1-UNIT-TABLE-REA-125.md §5): search the dump for the WATCOM
     runtime string -> C, D = C + 0x40000 -> P = u32(D + 0x3a45),
     the heap table pointer; validate hook[0], P range and count,
     then decode the table from P. If the pointer recipe fails, log
     it and fall back to the old maxhp signature scan.

Unit table (S1-VICTORY-TRIGGER.md §1.3): DS-relative offsets
0x3a45 (table), 0x3beb (count), 0x50 bytes/unit. byte+0/+1 tile x/y;
byte+5 flags (bit0 disappeared, bit7 acted); byte+6 faction
(2 friendly, 1 enemy A, 0 enemy B); byte+7 class; byte+0x21 level;
word+0x40 HP; word+0x42 max HP. Stats 0x37/0x39/0x3e/0x42/0x46.

FLAT MODEL (S1-125-MEMREAD-FAIL-125.md): DS=0178 is a flat
selector (base 0, limit 0xFFFFFFFF), so MEMDUMPBIN DS 0 dumps
linear memory from 0 (IVT/DOS), NOT the game's data segment.
_DAT_00003a45 is an offset inside the program's data segment; at
runtime the unit table is at (load base + 0x3a45) in high linear
memory (code references linear 0x1EFA0C). The 0x100000-0x300000
scan (4th attempt) did NOT contain the table (S1-WAVE-MEMREAD-125.md),
so this watcher now dumps the WIDE range 0x0-0x400000 (4 MB) and
LOCATES the table by the pointer recipe (S1-UNIT-TABLE-REA-125.md
§5): _DAT_00003a45 holds a POINTER to the heap table (malloc
0x1e00), NOT the table itself, and the maxhp 42/48/50 signature is
deprecated (the party levels up: friend 48->65, whiteblue 50->58).
The DS-relative offsets above are still used, but relative to the
FOUND table base, not to the start of the dump file.

Safety: read-only (CPU/SELINFO/MEMDUMPBIN/RUN only). Freeze < 10 s
target (one 4 MB dump); the emulation is paused while frozen.
The DOSBox CWD is ~/workspace/fd2_x86 (the bot's Popen cwd), so
MEMDUMP.BIN is expected there.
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
# Pointer recipe (S1-UNIT-TABLE-REA-125.md §5, 2026-12-07): _DAT_00003a45
# is NOT the table itself -- it is a dword VARIABLE holding a POINTER
# to the heap-allocated table (malloc 0x1e00). Locate the data segment
# from the WATCOM runtime string, then read the pointer. C/D/P are
# recomputed on every dump; never hardcode the 0x1AC000/0x1EC000/
# 0x237A48 values from one run.
WATCOM_STR = b"WATCOM C/C++32 Run-Time system."
WATCOM_OFF = 0x2CCB6        # string offset from code base C
CODE_TO_DATA = 0x40000      # D = C + 0x40000 (data segment base)
HOOK_OFF = 0x1B19           # hook table offset from D
HOOK_EXPECT_OFF = 0x105B4   # hook[0] should equal C + 0x105b4
MAX_UNITS = 96
# Scan range (widened 2026-12-07, Zack): dump the wide range
# 0x0-0x400000 (4 MB) and locate the unit table by its signature.
# The 0x100000-0x300000 scan (4th attempt) did not contain the table
# (S1-WAVE-MEMREAD-125.md). MEMDUMPBIN parses its args as HEX, so
# send these with :X formatting (the old code f-stringed DUMP_LEN=0x4000
# as decimal "16384", which the debugger read as 0x16384 = 91,012 bytes).
SCAN_BASE = 0x0
SCAN_LEN = 0x400000
ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|\x1b\][^\x07]*\x07|\x1b[@-Z\\-_]|\x1b\[[0-9;]*[ -/]*[@-~]")


def log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def strip_ansi(text):
    return ANSI.sub("", text)


def find_bot_pid(battle_dir):
    out = subprocess.run(["pgrep", "-af", "s1_battle.py"],
                         capture_output=True, text=True).stdout
    for line in out.splitlines():
        if battle_dir in line:
            return int(line.split()[0])
    for line in out.splitlines():
        return int(line.split()[0])
    return None


def find_window(display=":99"):
    out = subprocess.run(
        ["xdotool", "search", "--name", "FD2"],
        capture_output=True, text=True,
        env=dict(os.environ, DISPLAY=display)).stdout
    for w in out.split():
        name = subprocess.run(
            ["xdotool", "getwindowname", w],
            capture_output=True, text=True,
            env=dict(os.environ, DISPLAY=display)).stdout
        if "FD2" in name and "Quit" not in name:
            return w
    return None


class PTYCmd:
    """Send debugger commands via the bridge's Unix socket."""

    def __init__(self, sock_path):
        self.sock_path = sock_path

    def send(self, cmd, timeout=10):
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(timeout)
        s.connect(self.sock_path)
        s.sendall((cmd + "\n").encode("ascii"))
        resp = s.recv(1024).decode("ascii", "replace").strip()
        s.close()
        return resp


def read_pty_log(log_path):
    try:
        with open(log_path, "rb") as fh:
            return strip_ansi(fh.read().decode("ascii", "replace"))
    except FileNotFoundError:
        return ""


def parse_ds(text):
    """Extract the DS selector from CPU register output in the PTY log.

    The debugger prints selectors as exactly 4 hex digits, and the
    next register's value is concatenated with no separator
    (e.g. "DS=00A000C0..."), so match exactly 4 digits after "DS="
    and do NOT require a trailing word boundary.
    """
    m = re.search(r"\bDS\s*[:=]\s*([0-9A-Fa-f]{4})", text)
    if m:
        return m.group(1).upper()
    raise ValueError("DS selector not found in PTY log")


def find_table(data):
    """Locate the unit table in a scan dump (FALLBACK ONLY).

    The table is 0x50-byte records; unit 0/1/2 are the party with
    max HP 42/48/50 (little-endian word at record +0x42) and
    faction 2 (byte at record +0x06). Returns the file offset of
    unit 0's record, or None if the signature is not found.
    DEPRECATED as the primary locator (S1-UNIT-TABLE-REA-125.md §4):
    the party levels up in battle (friend maxHP 48->65, whiteblue
    50->58), so the 42/48/50 triple does not exist at T11. Only
    used when the pointer recipe fails.
    """
    start = 0
    n = len(data)
    while True:
        i = data.find(b"\x2a\x00", start)  # maxhp 42 (LE word)
        if i < 0:
            return None
        o = i - 0x42
        if o >= 0 and o + 0xE4 <= n:
            if (data[o + 0x92] == 48 and data[o + 0x93] == 0 and
                    data[o + 0xE2] == 50 and data[o + 0xE3] == 0):
                ok = True
                for j, want in enumerate((42, 48, 50)):
                    u = data[o + j * REC: o + (j + 1) * REC]
                    if u[6] != 2:
                        ok = False
                        break
                    hp = int.from_bytes(u[0x40:0x42], "little")
                    if hp > want:
                        ok = False
                        break
                    if not (0 <= u[0] <= 23 and 0 <= u[1] <= 23):
                        ok = False
                        break
                if ok:
                    return o
        start = i + 1


def locate_table_pointer(data):
    """Locate the unit table via the pointer recipe (PRIMARY).

    S1-UNIT-TABLE-REA-125.md §5: search for the WATCOM runtime
    string (unique hit) -> C = string - 0x2ccb6, D = C + 0x40000;
    P = u32(D + 0x3a45) is the heap table pointer; count/turn/scene
    are u32/u16/u8 at D + 0x3beb / 0x3bef / 0x3c03. Validate hook[0]
    = u32(D + 0x1b19) == C + 0x105b4, P inside the dump, and count
    in 1..96. Returns ((P, count, turn, scene, ecc, D, C), None) on
    success, or (None, reason) on failure. C/D/P are recomputed per
    dump; never hardcoded.
    """
    idx = data.find(WATCOM_STR)
    if idx < 0:
        return None, "WATCOM string not found in dump"
    if data.find(WATCOM_STR, idx + 1) >= 0:
        return None, "WATCOM string is not unique in dump"
    c = idx - WATCOM_OFF
    d = c + CODE_TO_DATA
    if d + ECC_OFF >= len(data):
        return None, f"data segment {d:#x} out of dump range"
    p = int.from_bytes(data[d + TABLE:d + TABLE + 4], "little")
    count = int.from_bytes(data[d + COUNT_OFF:d + COUNT_OFF + 4],
                           "little")
    turn = int.from_bytes(data[d + TURN_OFF:d + TURN_OFF + 2], "little")
    scene = data[d + SCENE_OFF]
    ecc = data[d + ECC_OFF]
    hook0 = int.from_bytes(data[d + HOOK_OFF:d + HOOK_OFF + 4], "little")
    if hook0 != c + HOOK_EXPECT_OFF:
        return None, (f"hook[0] {hook0:#x} != C+0x105b4 "
                      f"{c + HOOK_EXPECT_OFF:#x} (C={c:#x}, D={d:#x})")
    if not (0 <= p < len(data)) or p + count * REC > len(data):
        return None, f"table pointer {p:#x} out of dump range"
    if not (1 <= count <= MAX_UNITS):
        return None, f"unit count {count} out of range 1..{MAX_UNITS}"
    return (p, count, turn, scene, ecc, d, c), None


def decode_units(data, base, count):
    """Decode `count` 0x50-byte unit records starting at `base`."""
    units = []
    for i in range(count):
        off = base + i * REC
        u = data[off:off + REC]
        x, y = u[0], u[1]
        flags, faction, cls = u[5], u[6], u[7]
        level = u[0x21]
        hp = int.from_bytes(u[0x40:0x42], "little")
        maxhp = int.from_bytes(u[0x42:0x44], "little")
        units.append(dict(i=i, x=x, y=y, flags=flags, faction=faction,
                          cls=cls, level=level, hp=hp, maxhp=maxhp,
                          s37=u[0x37], s39=u[0x39], s3e=u[0x3E],
                          s46=u[0x46]))
    return units


def decode_dump(path):
    """Decode the unit table from a MEMDUMPBIN dump.

    Primary: pointer recipe (locate_table_pointer). On failure, log
    the reason and fall back to the old maxhp signature scan
    (find_table). Returns (count, turn, scene, ecc, units, base,
    info) where base is the table's file offset and info is a dict
    with method ('pointer' or 'signature-fallback'), code_base,
    data_base and table_ptr.
    """
    data = open(path, "rb").read()
    log(f"dump size {len(data)} bytes")
    if len(data) < SCAN_LEN:
        log(f"WARNING: dump shorter than scan length "
            f"({len(data)} < {SCAN_LEN:#x})")
    loc, reason = locate_table_pointer(data)
    if loc is not None:
        base, count, turn, scene, ecc, d, c = loc
        log(f"pointer recipe: C={c:#x} D={d:#x} table P={base:#x} "
            f"count={count} turn={turn} scene={scene} ecc={ecc}")
        units = decode_units(data, base, count)
        info = {"method": "pointer", "code_base": c, "data_base": d,
                "table_ptr": base}
        return count, turn, scene, ecc, units, base, info
    log(f"pointer recipe failed ({reason}); falling back to the "
        f"maxhp signature scan")
    base = find_table(data)
    if base is None:
        raise ValueError("unit table not found: pointer recipe failed "
                         f"({reason}) and maxhp signature scan found "
                         "nothing")
    log(f"signature fallback: unit table at file offset {base:#x} "
        f"(linear {SCAN_BASE + base:#x})")
    # count/turn/scene/ecc are DS-relative offsets; relative to the
    # table base (DS:0x3a45) they sit at +0x1a6 / +0x1aa / +0x1be / +0x487.
    count = int.from_bytes(data[base + (COUNT_OFF - TABLE):
                                base + (COUNT_OFF - TABLE) + 4], "little")
    turn = int.from_bytes(data[base + (TURN_OFF - TABLE):
                               base + (TURN_OFF - TABLE) + 2], "little")
    scene = data[base + (SCENE_OFF - TABLE)]
    ecc = data[base + (ECC_OFF - TABLE)]
    log(f"unit_count={count} turn={turn} scene={scene} 3ecc={ecc}")
    units = decode_units(data, base, count)
    info = {"method": "signature-fallback", "code_base": None,
            "data_base": None, "table_ptr": None}
    return count, turn, scene, ecc, units, base, info


def validate(units):
    """Sanity-check the decoded party (units 0/1/2).

    No hardcoded max HP: the party levels up in battle (friend
    48->65, whiteblue 50->58), so maxhp is only checked for sanity
    (0 <= hp <= maxhp <= 200) and the tile for map range.
    """
    problems = []
    if len(units) < 3:
        problems.append("fewer than 3 units")
        return problems
    for i in range(3):
        u = units[i]
        if u["faction"] != 2:
            problems.append(f"unit {i} faction={u['faction']} (want 2)")
        if not (0 <= u["x"] <= 23 and 0 <= u["y"] <= 23):
            problems.append(f"unit {i} tile=({u['x']},{u['y']}) out of map")
        if not (0 <= u["hp"] <= u["maxhp"] <= 200):
            problems.append(f"unit {i} hp={u['hp']}/maxhp={u['maxhp']} "
                            "out of range")
        if not (1 <= u["level"] <= 99):
            problems.append(f"unit {i} level={u['level']} out of range")
    return problems


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--battle-dir", required=True,
                    help="bot output dir, e.g. s1-battle125 (relative to "
                         "verification/opening-script)")
    ap.add_argument("--display", default=":99")
    ap.add_argument("--dump", default="/home/hatch/workspace/fd2_x86/MEMDUMP.BIN",
                    help="where MEMDUMPBIN writes (DOSBox CWD)")
    ap.add_argument("--wait-after-banner", type=float, default=8,
                    help="seconds after enemy-phase-t11-01.png appears "
                         "before freezing (wave spawns at phase start)")
    ap.add_argument("--trigger", default="enemy-phase-t11-01.png")
    args = ap.parse_args()

    base = os.path.join(os.path.expanduser("~"), "workspace", "fd2_x86",
                        "verification", "opening-script")
    bdir = os.path.join(base, args.battle_dir)
    trigger = os.path.join(bdir, args.trigger)
    sock_path = os.path.join(bdir, "dosbox-pty.sock")
    pty_log = os.path.join(bdir, "dosbox-pty.log")
    log(f"watching {trigger}; sock {sock_path}")
    for p in (sock_path,):
        if not os.path.exists(p):
            log(f"NOTE: {p} not present yet (bot creates it at start)")

    while not os.path.exists(trigger):
        time.sleep(0.5)
    log(f"trigger seen: {args.trigger}")
    log(f"waiting {args.wait_after_banner}s for the wave to spawn/act ...")
    time.sleep(args.wait_after_banner)

    bot_pid = find_bot_pid(args.battle_dir)
    log(f"bot pid={bot_pid}")
    wid = find_window(args.display)
    log(f"DOSBox window={wid}")
    if not wid:
        log("ERROR: DOSBox window not found")
        return 1
    if not os.path.exists(sock_path):
        log(f"ERROR: PTY socket {sock_path} missing (is S1_DOSBOX_PTY=1?)")
        return 1
    cmd = PTYCmd(sock_path)
    t0 = time.time()
    dump_path = args.dump
    # Remove a stale dump from an earlier attempt so its appearance
    # is a fresh success signal.
    if os.path.exists(dump_path):
        os.remove(dump_path)
    try:
        if bot_pid:
            os.kill(bot_pid, signal.SIGSTOP)
            log("SIGSTOP bot")
        # Focus the window, then Alt+Pause into the debugger.
        subprocess.run(["xdotool", "windowactivate", "--sync", wid],
                       env=dict(os.environ, DISPLAY=args.display),
                       capture_output=True)
        subprocess.run(["xdotool", "key", "--window", wid, "alt+Pause"],
                       env=dict(os.environ, DISPLAY=args.display),
                       capture_output=True)
        log("sent alt+Pause")
        time.sleep(1.5)
        log(f"PTY bridge CPU -> {cmd.send('CPU')}")
        time.sleep(1.0)
        text = read_pty_log(pty_log)
        ds = parse_ds(text)
        log(f"DS selector = {ds}")
        log(f"PTY bridge SELINFO {ds} -> {cmd.send('SELINFO ' + ds)}")
        time.sleep(1.0)
        text = read_pty_log(pty_log)
        for ln in text.splitlines():
            if "limit" in ln.lower() or ds in ln:
                log(f"  selinfo: {ln.strip()[:120]}")
        log(f"PTY bridge MEMDUMPBIN {ds} {SCAN_BASE:X} {SCAN_LEN:X} -> "
            f"{cmd.send(f'MEMDUMPBIN {ds} {SCAN_BASE:X} {SCAN_LEN:X}')}")
        # Wait for the dump file to reach the full scan size (up to 30 s;
        # a 2 MB byte-by-byte dump is slower than the old 16 KB one).
        for _ in range(60):
            if os.path.exists(dump_path) and \
                    os.path.getsize(dump_path) >= SCAN_LEN:
                break
            time.sleep(0.5)
        log(f"PTY bridge RUN -> {cmd.send('RUN')}")
    finally:
        if bot_pid:
            os.kill(bot_pid, signal.SIGCONT)
            log("SIGCONT bot")
    log(f"frozen for {time.time() - t0:.1f}s")

    if not os.path.exists(dump_path):
        log(f"ERROR: dump file {dump_path} not created "
            "(MEMDUMPBIN may have failed or the debugger never opened)")
        return 1
    count, turn, scene, ecc, units, base, info = decode_dump(dump_path)
    problems = validate(units)
    if problems:
        log("VALIDATION PROBLEMS (table may be mislocated):")
        for p in problems:
            log(f"  !! {p}")
    else:
        log("validation OK (units 0/1/2 = party)")
    print("\n=== UNIT TABLE (found at linear "
          f"{SCAN_BASE + base:#x}, {count} units, turn={turn} "
          f"scene={scene} 3ecc={ecc}) ===")
    for u in units:
        print(f"unit {u['i']:2d}: tile=({u['x']:2d},{u['y']:2d}) "
              f"disappeared={bool(u['flags'] & 1)} acted={bool(u['flags'] & 0x80)} "
              f"faction={u['faction']} class={u['cls']} level={u['level']} "
              f"HP={u['hp']}/{u['maxhp']} "
              f"stats[0x37]={u['s37']} [0x39]={u['s39']} [0x3e]={u['s3e']} [0x46]={u['s46']}")
    import json
    with open(dump_path + ".json", "w") as fh:
        json.dump({"count": count, "turn": turn, "scene": scene, "ecc": ecc,
                   "method": info["method"],
                   "code_base": info["code_base"],
                   "data_base": info["data_base"],
                   "table_ptr": info["table_ptr"],
                   "table_file_offset": base,
                   "table_linear": SCAN_BASE + base,
                   "data_segment_load_base": info["data_base"],
                   "units": units, "validation_problems": problems}, fh, indent=1)
    log(f"wrote {dump_path}.json")
    return 0 if not problems else 2


if __name__ == "__main__":
    sys.exit(main())
