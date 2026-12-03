#!/bin/bash
# Send keys to the PORT window (0x200008) on :99, screenshotting after each.
# Usage: port_key_steps.sh <prefix> <key1> [key2 ...]
# Screenshots: verification/f3-title/<prefix>-step<N>-<key>.png
set -u
PREFIX="$1"; shift
OUTDIR="$HOME/workspace/fd2_x86/verification/f3-title"
export DISPLAY=:99
N=0
for KEY in "$@"; do
    N=$((N + 1))
    xdotool windowfocus 0x200008 2>/dev/null
    sleep 0.3
    xdotool key "$KEY"
    sleep 1.0
    SHOT="$OUTDIR/$PREFIX-step$N-$KEY.png"
    import -window root "$SHOT" 2>/dev/null
    MD5=$(md5sum "$SHOT" | cut -d' ' -f1)
    echo "step $N key=$KEY md5=$MD5 file=$SHOT"
done
