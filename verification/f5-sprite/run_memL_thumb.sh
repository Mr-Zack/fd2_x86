#!/bin/bash
# Re-capture memL thumbnail cleanly (2026-12-02): cursor to (9,17),
# 3 screenshots 1s apart (to dodge a torn frame). Also re-capture
# the other three unit thumbnails for redundancy.
set -u
export DISPLAY=:99
cd ~/workspace/fd2_x86 || exit 1
LOG=logs/dosbox-f5-memL.log
OUT=/tmp/f5-memL.out
: > "$OUT"
TITLE=51c2b6490887e2b9ac75abaa72bd2c0f
shot() { DISPLAY=:99 import -window root "/tmp/f5-ml-$1.png" 2>/dev/null; md5sum "/tmp/f5-ml-$1.png" | cut -d' ' -f1; }
for p in $(pgrep -f 'dosbox-x -con[f]'); do kill -9 "$p" 2>/dev/null; done
sleep 1
for w in $(DISPLAY=:99 xdotool search --name "Quit DOSBox" 2>/dev/null); do DISPLAY=:99 xdotool windowkill "$w" 2>/dev/null; done
sleep 1
if [ ! -f /tmp/fd2-f5-copy/FD2.EXE ]; then rm -rf /tmp/fd2-f5-copy; cp -a ~/workspace/fd2 /tmp/fd2-f5-copy; fi
diff -r ~/workspace/fd2 /tmp/fd2-f5-copy >/dev/null && echo "memL: test copy clean" >>"$OUT"
V=verification/f5-sprite
/lib64/ld-linux-x86-64.so.2 /usr/bin/dosbox-x -conf "$V/dosbox-fd2-f5.conf" > "$LOG" 2>&1 &
DBPID=$!
echo "$DBPID" > /tmp/f5-dosbox.pid
sleep 3
WIN=$(DISPLAY=:99 xdotool search --name "DOSBox" 2>/dev/null | head -1)
echo "memL: dosbox pid=$DBPID window=$WIN count=$(DISPLAY=:99 xdotool search --name DOSBox 2>/dev/null | wc -l)" >>"$OUT"
for i in $(seq 1 40); do
  m=$(shot "poll-$i")
  echo "poll $i md5=$m $(date +%H:%M:%S)" >>"$OUT"
  if [ "$m" = "$TITLE" ]; then sleep 3; m2=$(shot "title-confirm"); echo "title-confirm md5=$m2" >>"$OUT"; [ "$m2" = "$TITLE" ] && break; fi
  DISPLAY=:99 xdotool key --window "$WIN" Return 2>/dev/null
  sleep 5
done
[ "$m" = "$TITLE" ] || { echo "memL: TITLE NEVER APPEARED" >>"$OUT"; kill -9 $DBPID; echo "ML-DONE-FAIL" >>"$OUT"; exit 1; }
for attempt in 1 2 3; do
  DISPLAY=:99 xdotool key --window "$WIN" Down 2>/dev/null; sleep 0.5
  DISPLAY=:99 xdotool key --window "$WIN" Down 2>/dev/null; sleep 0.5
  DISPLAY=:99 xdotool key --window "$WIN" Return 2>/dev/null; sleep 3
  m=$(shot "map-check-$attempt")
  echo "attempt $attempt map-check md5=$m" >>"$OUT"
  [ "$m" != "$TITLE" ] && { echo "ON MAP" >>"$OUT"; break; }
done
[ "$m" != "$TITLE" ] || { echo "memL: MAP NEVER REACHED" >>"$OUT"; kill -9 $DBPID; echo "ML-DONE-FAIL" >>"$OUT"; exit 1; }
key() { DISPLAY=:99 xdotool key --window "$WIN" "$1" 2>/dev/null; sleep 0.6; }
shot_hud() { sleep 1.5; DISPLAY=:99 import -window root "$V/runML-$1-hud.png" 2>/dev/null; echo "$1 shot md5=$(md5sum "$V/runML-$1-hud.png" | cut -d' ' -f1)" >>"$OUT"; }
# cursor (10,15) -> Left,Down,Down = (9,17) enemyL (memL portrait)
key Left; key Down; key Down
shot_hud memL-a; sleep 1; shot_hud memL-b; sleep 1; shot_hud memL-c
kill -9 $DBPID 2>/dev/null
echo "ML-DONE" >>"$OUT"
