#!/bin/bash
# HUD-side probe 2 (2026-12-02): test candidate rule
#   R iff vrow==6 AND vcol<=9 AND fcol<=3 (ox<=72).
# Cells to test (all row 6): Q2=(vcol1,fcol4), Q1=(vcol9,fcol4),
#   S5=(vcol5,fcol3), S9=(vcol9,fcol3).
# Candidate predicts: Q2->L, Q1->L, S5->R, S9->R.
# Path from CONTINUE start (10,15) ox=96:
#   Left x5 -> (5,15) [vcol1,fcol4]; Down -> Q2 (5,16); Up -> (5,15);
#   Right x8 -> (13,15) [vcol9,fcol4]; Down -> Q1 (13,16); Up -> (13,15);
#   Left x9 -> (4,15) [vcol1,fcol3 ox=72]; Right x4 -> (8,15) [vcol5,fcol3];
#   Down -> S5 (8,16); Up -> (8,15); Right x4 -> (12,15) [vcol9,fcol3];
#   Down -> S9 (12,16).
set -u
export DISPLAY=:99
cd ~/workspace/fd2_x86 || exit 1
LOG=logs/dosbox-f5-hudprobe2.log
OUT=/tmp/f5-hudprobe2.out
: > "$OUT"
TITLE=51c2b6490887e2b9ac75abaa72bd2c0f
shot() { DISPLAY=:99 import -window root "/tmp/f5-hp2-$1.png" 2>/dev/null; md5sum "/tmp/f5-hp2-$1.png" | cut -d' ' -f1; }
for p in $(pgrep -f 'dosbox-x -con[f]'); do kill -9 "$p" 2>/dev/null; done
sleep 1
for w in $(DISPLAY=:99 xdotool search --name "Quit DOSBox" 2>/dev/null); do DISPLAY=:99 xdotool windowkill "$w" 2>/dev/null; done
sleep 1
if [ ! -f /tmp/fd2-f5-copy/FD2.EXE ]; then rm -rf /tmp/fd2-f5-copy; cp -a ~/workspace/fd2 /tmp/fd2-f5-copy; fi
diff -r ~/workspace/fd2 /tmp/fd2-f5-copy >/dev/null && echo "probe2: test copy clean" >>"$OUT"
V=verification/f5-sprite
/lib64/ld-linux-x86-64.so.2 /usr/bin/dosbox-x -conf "$V/dosbox-fd2-f5.conf" > "$LOG" 2>&1 &
DBPID=$!
echo "$DBPID" > /tmp/f5-dosbox.pid
sleep 3
WIN=$(DISPLAY=:99 xdotool search --name "DOSBox" 2>/dev/null | head -1)
echo "probe2: dosbox pid=$DBPID window=$WIN count=$(DISPLAY=:99 xdotool search --name DOSBox 2>/dev/null | wc -l)" >>"$OUT"
for i in $(seq 1 40); do
  m=$(shot "poll-$i")
  echo "poll $i md5=$m $(date +%H:%M:%S)" >>"$OUT"
  if [ "$m" = "$TITLE" ]; then sleep 3; m2=$(shot "title-confirm"); echo "title-confirm md5=$m2" >>"$OUT"; [ "$m2" = "$TITLE" ] && break; fi
  DISPLAY=:99 xdotool key --window "$WIN" Return 2>/dev/null
  sleep 5
done
[ "$m" = "$TITLE" ] || { echo "probe2: TITLE NEVER APPEARED" >>"$OUT"; kill -9 $DBPID; echo "HP2-DONE-FAIL" >>"$OUT"; exit 1; }
for attempt in 1 2 3; do
  DISPLAY=:99 xdotool key --window "$WIN" Down 2>/dev/null; sleep 0.5
  DISPLAY=:99 xdotool key --window "$WIN" Down 2>/dev/null; sleep 0.5
  DISPLAY=:99 xdotool key --window "$WIN" Return 2>/dev/null; sleep 3
  m=$(shot "map-check-$attempt")
  echo "attempt $attempt map-check md5=$m" >>"$OUT"
  [ "$m" != "$TITLE" ] && { echo "ON MAP" >>"$OUT"; break; }
done
[ "$m" != "$TITLE" ] || { echo "probe2: MAP NEVER REACHED" >>"$OUT"; kill -9 $DBPID; echo "HP2-DONE-FAIL" >>"$OUT"; exit 1; }
key() { DISPLAY=:99 xdotool key --window "$WIN" "$1" 2>/dev/null; sleep 0.6; }
shot_hud() { sleep 1.5; DISPLAY=:99 import -window root "$V/runHP2-$1-hud.png" 2>/dev/null; echo "$1 shot md5=$(md5sum "$V/runHP2-$1-hud.png" | cut -d' ' -f1)" >>"$OUT"; }
for i in 1 2 3 4 5; do key Left; done        # (5,15) vcol1 fcol4
key Down; shot_hud Q2; key Up                # Q2 (5,16)
for i in 1 2 3 4 5 6 7 8; do key Right; done  # (13,15) vcol9 fcol4
key Down; shot_hud Q1; key Up                # Q1 (13,16)
for i in 1 2 3 4 5 6 7 8 9; do key Left; done # (4,15) vcol1 fcol3 ox=72
for i in 1 2 3 4; do key Right; done         # (8,15) vcol5 fcol3
key Down; shot_hud S5; key Up                # S5 (8,16)
for i in 1 2 3 4; do key Right; done         # (12,15) vcol9 fcol3
key Down; shot_hud S9                         # S9 (12,16)
kill -9 $DBPID 2>/dev/null
echo "HP2-DONE" >>"$OUT"
