#!/bin/bash
# Run D1c (2026-12-02 ~16:05): HUD thumbnail rule test, corrected.
# Fix vs D1/D1b: SIGKILL ALL stale DOSBox processes first (DOSBox-X
# launched via ld-linux has comm "ld-linux-x86-64.so.2", so
# pkill/pgrep -x dosbox-x never matched; SIGTERM pops a quit-confirm
# dialog and leaves a stale window that intercepts keys/screenshots).
# Also destroys leftover Quit-dialog windows before launching.
set -u
export DISPLAY=:99
cd ~/workspace/fd2_x86 || exit 1
LOG=logs/dosbox-f5-runD1c.log
OUT=/tmp/f5-runD1c.out
: > "$OUT"
TITLE=51c2b6490887e2b9ac75abaa72bd2c0f
shot() { DISPLAY=:99 import -window root "/tmp/f5-d1c-$1.png" 2>/dev/null; md5sum "/tmp/f5-d1c-$1.png" | cut -d' ' -f1; }

echo "D1c: killing stale dosbox" | tee -a "$OUT"
for p in $(pgrep -f 'dosbox-x -con[f]'); do kill -9 "$p" 2>/dev/null; echo "killed $p" >>"$OUT"; done
sleep 1
for w in $(DISPLAY=:99 xdotool search --name "Quit DOSBox" 2>/dev/null); do DISPLAY=:99 xdotool windowkill "$w" 2>/dev/null; done
sleep 1
echo "D1c: stale windows left: $(DISPLAY=:99 xdotool search --name DOSBox 2>/dev/null | wc -l)" >>"$OUT"

cp -a ~/workspace/fd2 /tmp/fd2-f5-copy 2>/dev/null || true
# test copy: ensure it exists and is clean
if [ ! -f /tmp/fd2-f5-copy/FD2.EXE ]; then rm -rf /tmp/fd2-f5-copy; cp -a ~/workspace/fd2 /tmp/fd2-f5-copy; fi
diff -r ~/workspace/fd2 /tmp/fd2-f5-copy >/dev/null && echo "D1c: test copy clean" >>"$OUT"

V=verification/f5-sprite
/lib64/ld-linux-x86-64.so.2 /usr/bin/dosbox-x -conf "$V/dosbox-fd2-f5.conf" > "$LOG" 2>&1 &
DBPID=$!
echo "$DBPID" > /tmp/f5-dosbox.pid
sleep 3
WIN=$(DISPLAY=:99 xdotool search --name "DOSBox" 2>/dev/null | head -1)
echo "D1c: dosbox pid=$DBPID window=$WIN count=$(DISPLAY=:99 xdotool search --name DOSBox 2>/dev/null | wc -l)" >>"$OUT"

# poll for the title; press Return each poll (skips the intro)
for i in $(seq 1 40); do
  m=$(shot "poll-$i")
  echo "poll $i md5=$m $(date +%H:%M:%S)" >>"$OUT"
  if [ "$m" = "$TITLE" ]; then
    echo "TITLE-FOUND poll $i" >>"$OUT"
    sleep 3
    m2=$(shot "title-confirm")
    echo "title-confirm md5=$m2" >>"$OUT"
    if [ "$m2" = "$TITLE" ]; then break; fi
  fi
  DISPLAY=:99 xdotool key --window "$WIN" Return 2>/dev/null
  sleep 5
done
[ "$m" = "$TITLE" ] || { echo "D1c: TITLE NEVER APPEARED" >>"$OUT"; kill -9 $DBPID; echo "D1C-DONE-FAIL" >>"$OUT"; exit 1; }

# CONTINUE: Down,Down,Return (menu: START/LOAD/CONTINUE)
for attempt in 1 2 3; do
  DISPLAY=:99 xdotool key --window "$WIN" Down 2>/dev/null; sleep 0.5
  DISPLAY=:99 xdotool key --window "$WIN" Down 2>/dev/null; sleep 0.5
  DISPLAY=:99 xdotool key --window "$WIN" Return 2>/dev/null; sleep 3
  m=$(shot "map-check-$attempt")
  echo "attempt $attempt map-check md5=$m" >>"$OUT"
  if [ "$m" != "$TITLE" ]; then echo "ON MAP" >>"$OUT"; break; fi
  echo "still title, retrying..." >>"$OUT"
done
[ "$m" != "$TITLE" ] || { echo "D1c: MAP NEVER REACHED" >>"$OUT"; kill -9 $DBPID; echo "D1C-DONE-FAIL" >>"$OUT"; exit 1; }

# cursor starts at hero (10,15). Move to each target tile and screenshot.
# Targets: (9,16) member L, (11,16) member R, (11,17) enemy R, (9,17) enemy L.
# From (10,15): Left,Down -> (9,16); Right,Right -> (11,16); Down -> (11,17); Left,Left -> (9,17).
move() { # $1 = key, $2 = label
  DISPLAY=:99 xdotool key --window "$WIN" "$1" 2>/dev/null; sleep 0.4
}
shot_hud() { # $1 = name
  sleep 1.5
  DISPLAY=:99 import -window root "$V/runD1c-$1-hud.png" 2>/dev/null
  echo "$1 shot md5=$(md5sum "$V/runD1c-$1-hud.png" | cut -d' ' -f1)" >>"$OUT"
}
move Left x; move Down x; shot_hud memL
move Right x; move Right x; shot_hud memR
move Down x; shot_hud enemyR
move Left x; move Left x; shot_hud enemyL
kill -9 $DBPID 2>/dev/null
echo "D1C-DONE" >>"$OUT"
