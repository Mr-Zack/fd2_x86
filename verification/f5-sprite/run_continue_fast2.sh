#!/bin/bash
# F5 Run C: CONTINUE -> wild map, FAST burst (xwd -root) for idle timing,
# then cursor Down to member tile (10,16) and enemy tile (10,17) for HUD portraits.
# Fix vs Run B: after first title sighting, wait 3s and RE-VERIFY title MD5
# before sending menu keys; verify map reached after CONTINUE.
set -u
export DISPLAY=:99
D=~/workspace/fd2_x86/verification/f5-sprite
LOG=~/workspace/fd2_x86/logs/dosbox-f5-runC.log
TITLE_MD5="51c2b6490887e2b9ac75abaa72bd2c0f"
(/lib64/ld-linux-x86-64.so.2 /usr/bin/dosbox-x -conf "$D/dosbox-fd2-f5.conf" > "$LOG" 2>&1 & echo $! > /tmp/f5-dosbox.pid)
sleep 2
for i in $(seq 1 80); do
  import -window root /tmp/f5-poll.png 2>/dev/null
  MD5=$(md5sum /tmp/f5-poll.png | cut -d' ' -f1)
  echo "poll $i md5=$MD5 $(date +%H:%M:%S)"
  if [ "$MD5" = "$TITLE_MD5" ]; then
    echo "TITLE-FIRST-SEEN-AT-$i, re-verifying in 3s..."
    sleep 3
    import -window root /tmp/f5-poll2.png 2>/dev/null
    MD5b=$(md5sum /tmp/f5-poll2.png | cut -d' ' -f1)
    echo "re-verify md5=$MD5b"
    if [ "$MD5b" = "$TITLE_MD5" ]; then echo "TITLE-CONFIRMED"; break; fi
  fi
  if [ "$i" -ge 8 ]; then xdotool key Return; sleep 2; else sleep 5; fi
done
WIN=$(xdotool search --name "DOSBox" | head -1)
echo "DOSBox window: $WIN"
xdotool windowfocus "$WIN" 2>/dev/null; sleep 0.5
xdotool key Down; sleep 0.6; xdotool key Down; sleep 0.6; xdotool key Return; sleep 4
import -window root "$D/runC-map-check.png" 2>/dev/null
echo "MAP-CHECK md5=$(md5sum $D/runC-map-check.png | cut -d' ' -f1)"
echo "CONTINUE pressed, fast burst (xwd -root)..."
date +%s.%N > "$D/runC-burst-t0.txt"
: > "$D/runC-burst-times.txt"
for i in $(seq -w 0 149); do
  xwd -root -out "$D/runC-burst-$i.xwd" 2>/dev/null
  echo "shot $i $(date +%s.%N)" >> "$D/runC-burst-times.txt"
  sleep 0.05
done
echo BURST-DONE
# cursor Down -> member (10,16): HUD portrait
xdotool key Down; sleep 1.5
import -window root "$D/runC-member-hud.png" 2>/dev/null
echo "MEMBER-HUD shot $(date +%s.%N) md5=$(md5sum $D/runC-member-hud.png | cut -d' ' -f1)"
# cursor Down -> enemy (10,17)
xdotool key Down; sleep 1.5
import -window root "$D/runC-enemy-hud.png" 2>/dev/null
echo "ENEMY-HUD shot $(date +%s.%N) md5=$(md5sum $D/runC-enemy-hud.png | cut -d' ' -f1)"
# back Up Up -> hero
xdotool key Up; sleep 0.6; xdotool key Up; sleep 1.5
import -window root "$D/runC-hero-hud.png" 2>/dev/null
echo "HERO-HUD shot $(date +%s.%N) md5=$(md5sum $D/runC-hero-hud.png | cut -d' ' -f1)"
echo RUNC-DONE
