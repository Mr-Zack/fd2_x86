#!/bin/bash
# Wait for the FD2 title screen in the DOSBox-X window (0x20000b) on :99.
# Polls a root screenshot every ~10s and compares MD5 with the known
# deterministic title screenshot (START selected):
#   51c2b6490887e2b9ac75abaa72bd2c0f
# If the title has not appeared after KEY_AFTER polls, presses Return
# (advances one intro scene per baseline run 2) before the next poll.
# Usage: wait_title.sh <prefix> [max_iter=40] [key_after=8]
# On success prints TITLE-AT-iter-N and leaves the title screenshot at
#   verification/f3-title/<prefix>-title.png
# Exit 0 on title, 1 on timeout.
set -u
PREFIX="$1"
MAX_ITER="${2:-40}"
KEY_AFTER="${3:-8}"
TITLE_MD5="51c2b6490887e2b9ac75abaa72bd2c0f"
OUTDIR="$HOME/workspace/fd2_x86/verification/f3-title"
export DISPLAY=:99
xdotool windowfocus 0x20000b 2>/dev/null
for i in $(seq 1 "$MAX_ITER"); do
    SHOT="/tmp/f3-wait-$PREFIX-$i.png"
    import -window root "$SHOT" 2>/dev/null
    MD5=$(md5sum "$SHOT" | cut -d' ' -f1)
    echo "poll $i: md5=$MD5"
    if [ "$MD5" = "$TITLE_MD5" ]; then
        cp "$SHOT" "$OUTDIR/$PREFIX-title.png"
        echo "TITLE-AT-iter-$i (md5 match)"
        exit 0
    fi
    if [ "$i" -ge "$KEY_AFTER" ]; then
        echo "poll $i: not title yet, pressing Return to advance intro"
        xdotool key Return
        sleep 2
    else
        sleep 10
    fi
done
echo "TIMEOUT after $MAX_ITER polls"
exit 1
