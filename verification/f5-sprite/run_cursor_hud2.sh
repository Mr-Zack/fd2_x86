#!/bin/bash
# F5 Run D1 (retry): CONTINUE -> wild map, cursor to (9,16)/(11,16)/(11,17)/(9,17).
# Robust vs Run D1: explicit --window for keys, map-reached verification + retry.
set -u
export DISPLAY=:99
D=~/workspace/fd2_x86/verification/f5-sprite
LOG=~/workspace/fd2_x86/logs/dosbox-f5-runD1b.log
TITLE_MD5="51c2b6490887e2b9ac75abaa72bd2c0f"
(/lib64/ld-linux-x86-64.so.2 /usr/bin/dosbox-x -conf "$D/dosbox-fd2-f5.conf" > "$LOG" 2>&1 & echo $! > /tmp/f5-dosbox.pid)
sleep 2
for i in $(seq 1 80); do
  import -window root /tmp/f5-poll.png 2>/dev/null
  MD5=$(md5sum /tmp/f5-poll.png | cut -d' ' -f1)
  echo "poll $i md5=$MD5 $(date +%H:%M:%S)"
  if [ "$MD5" = "$TITLE_MD5" ]; then
    sleep 3
    import -window root /tmp/f5-poll2.png 2>/dev/null
    MD5b=$(md5sum /tmp/f5-poll2.png | cut -d' ' -f1)
    echo "re-verify md5=$MD5b"
    if [ "$MD5b" = "$TITLE_MD5" ]; then echo "TITLE-CONFIRMED"; break; fi
  fi
  if [ "$i" -ge 8 ]; then xdotool key Return; sleep 2; else sleep 5; fi
done
WIN=""
for t in 1 2 3 4 5; do
  WIN=$(xdotool search --name "DOSBox" | head -1)
  [ -n "$WIN" ] && break
  sleep 1
done
echo "DOSBox window: $WIN"
xdotool windowfocus "$WIN" 2>/dev/null; sleep 0.5
# CONTINUE with verification + retry (up to 3 attempts)
for attempt in 1 2 3; do
  xdotool key --window "$WIN" Down; sleep 0.6
  xdotool key --window "$WIN" Down; sleep 0.6
  xdotool key --window "$WIN" Return; sleep 4
  import -window root /tmp/f5-mapcheck.png 2>/dev/null
  M=$(md5sum /tmp/f5-mapcheck.png | cut -d' ' -f1)
  echo "attempt $attempt map-check md5=$M"
  if [ "$M" != "$TITLE_MD5" ]; then echo "ON-MAP"; break; fi
  echo "still title, retrying..."
  sleep 1
done
echo "on map, cursor (10,15)"
key() { xdotool key --window "$WIN" "$1"; sleep "${2:-0.6}"; }
key Left; key Down 1.5
import -window root "$D/runD1-memL-hud.png" 2>/dev/null; echo "MEML (9,16) shot md5=$(md5sum $D/runD1-memL-hud.png | cut -d' ' -f1)"
key Right; key Right 1.5
import -window root "$D/runD1-memR-hud.png" 2>/dev/null; echo "MEMR (11,16) shot md5=$(md5sum $D/runD1-memR-hud.png | cut -d' ' -f1)"
key Down 1.5
import -window root "$D/runD1-enemyR-hud.png" 2>/dev/null; echo "ENEMYR (11,17) shot md5=$(md5sum $D/runD1-enemyR-hud.png | cut -d' ' -f1)"
key Left; key Left 1.5
import -window root "$D/runD1-enemyL-hud.png" 2>/dev/null; echo "ENEMYL (9,17) shot md5=$(md5sum $D/runD1-enemyL-hud.png | cut -d' ' -f1)"
echo RUND1B-DONE
