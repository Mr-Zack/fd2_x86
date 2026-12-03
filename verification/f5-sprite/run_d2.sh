#!/bin/bash
# D2 (2026-12-02): START new-game opening -- hero auto-walks up.
# Fast-burst capture (~18 s, xwd -root, ~0.09 s) after pressing
# Return on START. Identifies walk frames (expected hero icons 6-8,
# back view) and movement speed.
set -u
export DISPLAY=:99
cd ~/workspace/fd2_x86 || exit 1
LOG=logs/dosbox-f5-runD2.log
OUT=/tmp/f5-runD2.out
: > "$OUT"
TITLE=51c2b6490887e2b9ac75abaa72bd2c0f
shot() { DISPLAY=:99 import -window root "/tmp/f5-d2-$1.png" 2>/dev/null; md5sum "/tmp/f5-d2-$1.png" | cut -d' ' -f1; }
for p in $(pgrep -f 'dosbox-x -con[f]'); do kill -9 "$p" 2>/dev/null; done
sleep 1
for w in $(DISPLAY=:99 xdotool search --name "Quit DOSBox" 2>/dev/null); do DISPLAY=:99 xdotool windowkill "$w" 2>/dev/null; done
sleep 1
if [ ! -f /tmp/fd2-f5-copy/FD2.EXE ]; then rm -rf /tmp/fd2-f5-copy; cp -a ~/workspace/fd2 /tmp/fd2-f5-copy; fi
diff -r ~/workspace/fd2 /tmp/fd2-f5-copy >/dev/null && echo "D2: test copy clean" >>"$OUT"
V=verification/f5-sprite
/lib64/ld-linux-x86-64.so.2 /usr/bin/dosbox-x -conf "$V/dosbox-fd2-f5.conf" > "$LOG" 2>&1 &
DBPID=$!
echo "$DBPID" > /tmp/f5-dosbox.pid
sleep 3
WIN=$(DISPLAY=:99 xdotool search --name "DOSBox" 2>/dev/null | head -1)
echo "D2: dosbox pid=$DBPID window=$WIN count=$(DISPLAY=:99 xdotool search --name DOSBox 2>/dev/null | wc -l)" >>"$OUT"
for i in $(seq 1 40); do
  m=$(shot "poll-$i")
  echo "poll $i md5=$m $(date +%H:%M:%S)" >>"$OUT"
  if [ "$m" = "$TITLE" ]; then sleep 3; m2=$(shot "title-confirm"); echo "title-confirm md5=$m2" >>"$OUT"; [ "$m2" = "$TITLE" ] && break; fi
  DISPLAY=:99 xdotool key --window "$WIN" Return 2>/dev/null
  sleep 5
done
[ "$m" = "$TITLE" ] || { echo "D2: TITLE NEVER APPEARED" >>"$OUT"; kill -9 $DBPID; echo "D2-DONE-FAIL" >>"$OUT"; exit 1; }
# START = first menu item: single Return.
DISPLAY=:99 xdotool key --window "$WIN" Return 2>/dev/null
echo "D2: Return (START) sent $(date +%H:%M:%S)" >>"$OUT"
sleep 2
# Fast burst: 200 xwd -root shots, ~0.09 s apart (~18 s).
mkdir -p "$V/runD2-burst"
echo "$(date +%s.%N)" > "$V/runD2-burst-t0.txt"
for i in $(seq -w 0 199); do
  echo "$(date +%s.%N)" >> "$V/runD2-burst-times.txt"
  DISPLAY=:99 xwd -root -silent -out "$V/runD2-burst-$i.xwd" 2>/dev/null
done
echo "D2: burst done $(date +%H:%M:%S)" >>"$OUT"
DISPLAY=:99 import -window root "$V/runD2-end.png" 2>/dev/null
echo "D2: end shot md5=$(md5sum "$V/runD2-end.png" | cut -d' ' -f1)" >>"$OUT"
kill -9 $DBPID 2>/dev/null
echo "D2-DONE" >>"$OUT"
