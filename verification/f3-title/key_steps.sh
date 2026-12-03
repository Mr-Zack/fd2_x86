#!/bin/bash
# Send a sequence of keys to the DOSBox-X window, screenshotting after each.
# Usage: key_steps.sh <prefix> <key1> [key2 ...]
# Screenshots: verification/f3-title/<prefix>-step<N>-<key>.png (N from 1),
# one line per step: "step N key=<key> md5=<md5>".
set -u
PREFIX="$1"; shift
OUTDIR="$HOME/workspace/fd2_x86/verification/f3-title"
export DISPLAY=:99
N=0
for KEY in "$@"; do
    N=$((N + 1))
    xdotool windowfocus 0x20000b 2>/dev/null
    sleep 0.3
    xdotool key "$KEY"
    sleep 1.5
    SHOT="$OUTDIR/$PREFIX-step$N-$KEY.png"
    import -window root "$SHOT" 2>/dev/null
    MD5=$(md5sum "$SHOT" | cut -d' ' -f1)
    echo "step $N key=$KEY md5=$MD5 file=$SHOT"
done
