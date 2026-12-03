#!/bin/bash
# F5 Run B: CONTINUE -> wild map, FAST burst (xwd) for idle timing,
# then cursor Down to member tile (10,16) and enemy tile (10,17) for HUD portraits.
set -u
export DISPLAY=:99
D=~/workspace/fd2_x86/verification/f5-sprite
LOG=~/workspace/fd2_x86/logs/dosbox-f5-runB.log
TITLE_MD5="51c2b6490887e2b9ac75abaa72bd2c0f"
rm -f /tmp/f5-runB-title.png
(/lib64/ld-linux-x86-64.so.2 /usr/bin/dosbox-x -conf "$D/dosbox-fd2-f5.conf" > "$LOG" 2>&1 & echo $! > /tmp/f5-dosbox.pid)
sleep 2
for i in $(seq 1 80); do
  import -window root /tmp/f5-poll.png 2>/dev/null
  MD5=$(md5sum /tmp/f5-poll.png | cut -d' ' -f1)
  echo "poll $i md5=$MD5 $(date +%H:%M:%S)"
  if [ "$MD5" = "$TITLE_MD5" ]; then echo "TITLE-AT-$i"; break; fi
  if [ "$i" -ge 8 ]; then xdotool key Return; sleep 2; else sleep 5; fi
done
WIN=$(xdotool search --name "DOSBox" | head -1)
echo "DOSBox window: $WIN"
xdotool windowfocus "$WIN" 2>/dev/null; sleep 0.5
xdotool key Down; sleep 0.6; xdotool key Down; sleep 0.6; xdotool key Return; sleep 4
echo "CONTINUE pressed, fast burst..."
date +%s.%N > "$D/runB-burst-t0.txt"
: > "$D/runB-burst-times.txt"
for i in $(seq -w 0 149); do
  xwd -id "$WIN" -out "$D/runB-burst-$i.xwd" 2>/dev/null
  echo "shot $i $(date +%s.%N)" >> "$D/runB-burst-times.txt"
  sleep 0.05
done
echo BURST-DONE
# cursor Down -> member (10,16): HUD portrait
xdotool key Down; sleep 1.5
import -window root "$D/runB-member-hud.png" 2>/dev/null
echo "MEMBER-HUD shot $(date +%s.%N)"
# cursor Down -> enemy (10,17)
xdotool key Down; sleep 1.5
import -window root "$D/runB-enemy-hud.png" 2>/dev/null
echo "ENEMY-HUD shot $(date +%s.%N)"
# back Up Up -> hero
xdotool key Up; sleep 0.6; xdotool key Up; sleep 1.5
import -window root "$D/runB-hero-hud.png" 2>/dev/null
echo "HERO-HUD shot $(date +%s.%N)"
echo RUNB-DONE
