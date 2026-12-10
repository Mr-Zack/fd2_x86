"""Decode opening-battle combat stats from a MEMDUMP.BIN + .json pair.

Reads the unit-table location from MEMDUMP.BIN.json (table_file_offset,
written by memread_watch_pty.py) and prints the combat values
FUN_0002f7b6 reads: AP = u16 LE at record +0x48, DP = +0x4a,
HIT = +0x4c, EV = +0x4e -- for every unit in the table.

Also prints the +0x37/+0x39/+0x3e base values from the json for
comparison, and the port's current template values (from
src/battle.cpp kOpeningBattleUnits, transcribed here) so the diff is
visible in one place.

Usage:
  python3 t17_decode_combat_stats.py [dump.bin] [dump.bin.json]
Defaults: /home/hatch/workspace/fd2_x86/MEMDUMP.BIN[.json]
"""
import json
import sys
from pathlib import Path

REPO = Path("/home/hatch/workspace/fd2_x86")
DUMP = REPO / "MEMDUMP.BIN"
DUMP_JSON = Path(str(DUMP) + ".json")

# Port template values (src/battle.cpp kOpeningBattleUnits, 2026-12-09):
# (name, AP, DP) -- all UNVERIFIED placeholders except where noted.
PORT = {
    0: ("hero", 12, 10),       # hero AP 12 = status-window AP:012 (verified)
    1: ("friend", None, None),
    2: ("whiteblue", 11, 10),  # placeholder
    3: ("leader", None, None),  # boss: HP 35/cls 96/lv 3 all placeholder
    4: ("soldier", 12, 5),     # placeholder
    5: ("soldier", 12, 5),
    6: ("soldier", 12, 5),
}


def u16(data, off):
    return int.from_bytes(data[off:off + 2], "little")


def main():
    dump = Path(sys.argv[1]) if len(sys.argv) > 1 else DUMP
    js = Path(sys.argv[2]) if len(sys.argv) > 2 else DUMP_JSON
    info = json.loads(js.read_text())
    data = dump.read_bytes()
    base = info["table_file_offset"]
    rec = 0x50
    print(f"table_file_offset={base:#x} count={info['count']} "
          f"turn={info['turn']} scene={info['scene']} "
          f"method={info['method']}")
    print(f"{'unit':>4} {'tile':>9} {'fac':>3} {'cls':>3} {'lv':>2} "
          f"{'HP':>7} {'AP':>3} {'DP':>3} {'HIT':>3} {'EV':>3} "
          f"base37/39/3e  portAP/DP")
    out_units = []
    for u in info["units"]:
        o = base + u["i"] * rec
        ap, dp, hit, ev = (u16(data, o + 0x48), u16(data, o + 0x4a),
                           u16(data, o + 0x4c), u16(data, o + 0x4e))
        pname, pap, pdp = PORT.get(u["i"], ("?", None, None))
        print(f"{u['i']:>4} ({u['x']:2d},{u['y']:2d}) {u['faction']:>3} "
              f"{u['cls']:>3} {u['level']:>2} "
              f"{u['hp']:>3}/{u['maxhp']:<3} {ap:>3} {dp:>3} {hit:>3} {ev:>3} "
              f"{u['s37']:>3}/{u['s39']:<3}/{u['s3e']:<3} "
              f"{pap}/{pdp} {pname}")
        out_units.append({**u, "ap": ap, "dp": dp, "hit": hit, "ev": ev})
    out_path = js.with_name(js.stem + "-combat-stats.json")
    out_path.write_text(json.dumps(
        {"dump": str(dump), "table_file_offset": base,
         "count": info["count"], "turn": info["turn"],
         "scene": info["scene"], "units": out_units}, indent=1))
    print(f"wrote {out_path}")


if __name__ == "__main__":
    main()
