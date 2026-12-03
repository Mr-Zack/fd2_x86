#!/bin/bash
# HUD-side probe (2026-12-02): decisive test for the HUD left/right rule.
# F4 rule (row==6 and vcol<=9 -> R) fits F4's 70 steps, but D1c/Run C show
# HUD=L at (row 6, ox=96, vcol 5-7). Two models fit all data so far:
#   (O) ox-model: R iff row==6 and vcol<=9 and ox==0.
#   (H) hysteresis: flips R when ENTERING row 6 at a small vcol, flips L
#       at vcol>=10, sticky otherwise.
# Probes: P1=(4,16) ox=72 (entered row 6 at vcol 1, ox>0): H->R, O->L.
#         P4=(9,16) ox=0  (entered row 6 at vcol 9, ox==0): H->L, O->R.
# Path from CONTINUE start (10,15) ox=96:
#   Left x6 -> (4,15) ox=72; Down -> P1 (4,16); Up -> (4,15);
#   Left x3 -> (1,15) ox=0; Right x8 -> (9,15) ox=0; Down -> P4 (9,16).
set -u
export DISPLAY=:99
cd ~/workspace/fd2_x86 || exit 1
LOG=logs/dosbox-f5-hudprobe.log
OUT=/tmp/f5-hudprobe.out
: > "$OUT"
TITLE=51c2b6490887e2b9ac75abaa72bd2c0f
shot() { DISPLAY=:99 import -window root "/tmp/f5-hp-$1.png" 2>/dev/null; md5sum "/tmp/f5-hp-$1.png" | cut -d' ' -f1; }
for p in $(pgrep -f 'dosbox-x -con[f]'); do kill -9 "$p" 2>/dev/null; done
sleep 1
for w in $(DISPLAY=:99 xdotool search --name "Quit DOSBox" 2>/dev/null); do DISPLAY=:99 xdotool windowkill "$w" 2>/dev/null; done
sleep 1
if [ ! -f /tmp/fd2-f5-copy/FD2.EXE ]; then rm -rf /tmp/fd2-f5-copy; cp -a ~/workspace/fd2 /tmp/fd2-f5-copy; fi
diff -r ~/workspace/fd2 /tmp/fd2-f5-copy >/dev/null && echo "probe: test copy clean" >>"$OUT"
V=verification/f5-sprite
/lib64/ld-linux-x86-64.so.2 /usr/bin/dosbox-x -conf "$V/dosbox-fd2-f5.conf" > "$LOG" 2>&1 &
DBPID=$!
echo "$DBPID" > /tmp/f5-dosbox.pid
sleep 3
WIN=$(DISPLAY=:99 xdotool search --name "DOSBox" 2>/dev/null | head -1)
echo "probe: dosbox pid=$DBPID window=$WIN count=$(DISPLAY=:99 xdotool search --name DOSBox 2>/dev/null | wc -l)" >>"$OUT"
for i in $(seq 1 40); do
  m=$(shot "poll-$i")
  echo "poll $i md5=$m $(date +%H:%M:%S)" >>"$OUT"
  if [ "$m" = "$TITLE" ]; then sleep 3; m2=$(shot "title-confirm"); echo "title-confirm md5=$m2" >>"$OUT"; [ "$m2" = "$TITLE" ] && break; fi
  DISPLAY=:99 xdotool key --window "$WIN" Return 2>/dev/null
  sleep 5
done
[ "$m" = "$TITLE" ] || { echo "probe: TITLE NEVER APPEARED" >>"$OUT"; kill -9 $DBPID; echo "HP-DONE-FAIL" >>"$OUT"; exit 1; }
for attempt in 1 2 3; do
  DISPLAY=:99 xdotool key --window "$WIN" Down 2>/dev/null; sleep 0.5
  DISPLAY=:99 xdotool key --window "$WIN" Down 2>/dev/null; sleep 0.5
  DISPLAY=:99 xdotool key --window "$WIN" Return 2>/dev/null; sleep 3
  m=$(shot "map-check-$attempt")
  echo "attempt $attempt map-check md5=$m" >>"$OUT"
  [ "$m" != "$TITLE" ] && { echo "ON MAP" >>"$OUT"; break; }
done
[ "$m" != "$TITLE" ] || { echo "probe: MAP NEVER REACHED" >>"$OUT"; kill -9 $DBPID; echo "HP-DONE-FAIL" >>"$OUT"; exit 1; }
key() { DISPLAY=:99 xdotool key --window "$WIN" "$1" 2>/dev/null; sleep 0.6; }
shot_hud() { sleep 1.5; DISPLAY=:99 import -window root "$V/runHP-$1-hud.png" 2>/dev/null; echo "$1 shot md5=$(md5sum "$V/runHP-$1-hud.png" | cut -d' ' -f1)" >>"$OUT"; }
shot_hud start
key Left; key Left; key Left; key Left; key Left; key Left   # (4,15) ox=72
key Down                                                      # P1 (4,16)
shot_hud P1
key Up                                                        # (4,15)
key Left; key Left; key Left                                  # (1,15) ox=0
for i in 1 2 3 4 5 6 7 8; do key Right; done                   # (9,15) ox=0
key Down                                                      # P4 (9,16)
shot_hud P4
kill -9 $DBPID 2>/dev/null
echo "HP-DONE" >>"$OUT"
