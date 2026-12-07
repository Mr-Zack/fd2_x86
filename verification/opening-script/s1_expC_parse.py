"""Parse an Exp-C run dir's events.log into a per-turn table.

Usage: python3 s1_expC_parse.py <run_dir>
Prints: per-turn leader pos / soldier count / friendlies alive,
each friendly's last-seen turn, farthest turn, outcome.
Read-only: never touches the run dir.
"""
import re, sys
from pathlib import Path

d = Path(sys.argv[1])
log = (d / "events.log").read_text(errors="replace").splitlines()

turn_obs = {}   # turn -> (leader, soldiers, friendlies_alive)
last_seen = {}  # friendly -> last turn seen non-None
outcome = "UNKNOWN"
for line in log:
    m = re.search(r"EXP-C turn (\d+): leader=(\S+) soldiers=(\d+) "
                  r"friendlies_alive=(\d+)", line)
    if m:
        turn_obs[int(m.group(1))] = (m.group(2), int(m.group(3)),
                                      int(m.group(4)))
    m = re.search(r"turn (\d+) start: cam=\(.+?\) units (\{.*\})", line)
    if m:
        t = int(m.group(1))
        try:
            u = eval(m.group(2))
        except Exception:
            u = {}
        for k in ("hero", "friend", "whiteblue"):
            if u.get(k) is not None:
                last_seen[k] = t
    if "VICTORY" in line and "confirmed 3x" in line:
        outcome = "VICTORY (confirmed)"
    elif "POST-BATTLE SUSPECT" in line:
        outcome = "VICTORY-SUSPECT (0 post-battle pages)"
    elif "victory claim rejected" in line:
        outcome = "VICTORY-CLAIM-REJECTED (rescan found units)"
    elif "DEFEAT" in line:
        outcome = "DEFEAT (party wiped)"
    elif "FAIL: exceeded max turns" in line:
        outcome = "FAIL max-turns"
    elif re.search(r"FAIL: enemy phase did not resolve", line):
        outcome = "FAIL enemy-phase"
    elif re.search(r"FAIL: no .* readable", line):
        outcome = "FAIL unreadable"

print("run: %s" % d.name)
print("outcome: %s" % outcome)
print("farthest turn: %s" % (max(turn_obs) if turn_obs else "?"))
print("last seen turn per friendly: %s" % last_seen)
print("turn | leader | soldiers | friendlies_alive")
for t in sorted(turn_obs):
    ld, n, f = turn_obs[t]
    print("%4d | %-9s | %8d | %d" % (t, ld, n, f))
# leader disappearance: last turn leader seen vs first turn not seen
seen = [t for t, (ld, _, _) in sorted(turn_obs.items()) if ld != "None"]
gone = [t for t, (ld, _, _) in sorted(turn_obs.items()) if ld == "None"]
if seen and gone:
    print("leader last seen turn %d, first missing turn %d"
          % (max(seen), min(gone)))
