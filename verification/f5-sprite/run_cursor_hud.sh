#!/bin/bash
# F5 Run D1: CONTINUE -> wild map, move cursor to (9,16) memL, (11,16) memR,
# (11,17) enemyR, (9,17) enemyL; screenshot HUD at each (tests thumbnail rule).
set -u
export DISPLAY=:99
D=~/workspace/fd2_x86/verification/f5-sprite
LOG=~/workspace/fd2_x86/logs/dosbox-f5-runD1.log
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
WIN=$(xdotool search --name "DOSBox" | head -1)
xdotool windowfocus "$WIN" 2>/dev/null; sleep 0.5
xdotool key Down; sleep 0.6; xdotool key Down; sleep 0.6; xdotool key Return; sleep 4
echo "on map, cursor (10,15)"
# Left -> (9,15), Down -> (9,16) memL
xdotool key Left; sleep 0.6; xdotool key Down; sleep 1.5
import -window root "$D/runD1-memL-hud.png" 2>/dev/null; echo "MEML (9,16) shot"
# Right Right -> (11,16) memR
xdotool key Right; sleep 0.6; xdotool key Right; sleep 1.5
import -window root "$D/runD1-memR-hud.png" 2>/dev/null; echo "MEMR (11,16) shot"
# Down -> (11,17) enemyR
xdotool key Down; sleep 1.5
import -window root "$D/runD1-enemyR-hud.png" 2>/dev/null; echo "ENEMYR (11,17) shot"
# Left Left -> (9,17) enemyL
xdotool key Left; sleep 0.6; xdotool key Left; sleep 1.5
import -window root "$D/runD1-enemyL-hud.png" 2>/dev/null; echo "ENEMYL (9,17) shot"
echo RUND1-DONE
