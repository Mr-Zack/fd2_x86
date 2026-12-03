#!/bin/bash
# F5 baseline: CONTINUE -> wild map, burst screenshots for idle animation timing.
set -u
export DISPLAY=:99
D=~/workspace/fd2_x86/verification/f5-sprite
LOG=~/workspace/fd2_x86/logs/dosbox-f5-runA.log
TITLE_MD5="51c2b6490887e2b9ac75abaa72bd2c0f"
rm -f /tmp/f5-runA-title.png
(/lib64/ld-linux-x86-64.so.2 /usr/bin/dosbox-x -conf "$D/dosbox-fd2-f5.conf" > "$LOG" 2>&1 & echo $! > /tmp/f5-dosbox.pid)
sleep 2
# wait for title (max ~400s, poll every 5s; press Return after 8 polls like F4)
for i in $(seq 1 80); do
  import -window root /tmp/f5-poll.png 2>/dev/null
  MD5=$(md5sum /tmp/f5-poll.png | cut -d' ' -f1)
  echo "poll $i md5=$MD5 $(date +%H:%M:%S)"
  if [ "$MD5" = "$TITLE_MD5" ]; then echo "TITLE-AT-$i"; break; fi
  if [ "$i" -ge 8 ]; then xdotool key Return; sleep 2; else sleep 5; fi
done
xdotool windowfocus 0x20000b 2>/dev/null; sleep 0.5
xdotool key Down; sleep 0.6; xdotool key Down; sleep 0.6; xdotool key Return; sleep 4
echo "CONTINUE pressed, now bursting..."
date +%s.%N > "$D/runA-burst-t0.txt"
for i in $(seq -w 0 47); do
  import -window root "$D/runA-burst-$i.png" 2>/dev/null
  echo "shot $i $(date +%s.%N)" >> "$D/runA-burst-times.txt"
  sleep 0.25
done
echo BURST-DONE
