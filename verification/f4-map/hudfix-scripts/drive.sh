#!/bin/bash
# HUD-fix probe driver (2026-12-02): launches DOSBox-X on the test copy
# /tmp/fd2-hudfix-copy, waits for the title, enters CONTINUE, then
# executes a sequence file (lines "K <Key>" / "S <label>"), taking a
# root screenshot for every S line into $OUTDIR/<label>.png.
# Usage: drive.sh <seqfile> <outdir> <tag>
# Never touches ~/workspace/fd2 (read-only original). No mail.
set -u
export DISPLAY=:99
SEQ="$1"; OUTDIR="$2"; TAG="$3"
cd ~/workspace/fd2_x86 || exit 1
mkdir -p "$OUTDIR"
LOG="logs/dosbox-hudfix-$TAG.log"
OUT="/tmp/hudfix/$TAG.out"
: > "$OUT"
TITLE=51c2b6490887e2b9ac75abaa72bd2c0f
echo "drive $TAG: seq=$SEQ outdir=$OUTDIR $(date +%H:%M:%S)" >>"$OUT"
for p in $(pgrep -f 'dosbox-x -con[f]'); do kill -9 "$p" 2>/dev/null; done
sleep 1
for w in $(DISPLAY=:99 xdotool search --name "Quit DOSBox" 2>/dev/null); do DISPLAY=:99 xdotool windowkill "$w" 2>/dev/null; done
sleep 1
H=$(sha256sum /tmp/fd2-hudfix-copy/FD2.EXE | cut -d' ' -f1)
[ "$H" = "8f4fdf4a86826b9e6a45a9464d30f313c2506febc67162d4a349094d566cb96b" ] && echo "drive $TAG: copy FD2.EXE sha ok" >>"$OUT" || { echo "drive $TAG: COPY EXE HASH BAD - ABORT" >>"$OUT"; exit 1; }
# NOTE: FD2.TMP inside the copy is rewritten by the game (expected); only
# the EXE hash is checked here. The original ~/workspace/fd2 is never written.
/lib64/ld-linux-x86-64.so.2 /usr/bin/dosbox-x -conf /tmp/hudfix/dosbox-fd2-hudfix.conf > "$LOG" 2>&1 &
DBPID=$!
echo "$DBPID" > /tmp/f5-dosbox.pid
sleep 3
WIN=$(DISPLAY=:99 xdotool search --name "DOSBox" 2>/dev/null | head -1)
echo "drive $TAG: dosbox pid=$DBPID window=$WIN count=$(DISPLAY=:99 xdotool search --name DOSBox 2>/dev/null | wc -l)" >>"$OUT"
[ -n "$WIN" ] || { echo "drive $TAG: NO WINDOW" >>"$OUT"; kill -9 $DBPID; exit 1; }
m=""
for i in $(seq 1 40); do
  DISPLAY=:99 import -window root "/tmp/hudfix/$TAG-poll-$i.png" 2>/dev/null
  m=$(md5sum "/tmp/hudfix/$TAG-poll-$i.png" | cut -d' ' -f1)
  echo "poll $i md5=$m $(date +%H:%M:%S)" >>"$OUT"
  if [ "$m" = "$TITLE" ]; then sleep 2; m2=$(md5sum "/tmp/hudfix/$TAG-poll-$i.png" | cut -d' ' -f1); [ "$m2" = "$TITLE" ] && break; fi
  DISPLAY=:99 xdotool key --window "$WIN" Return 2>/dev/null
  sleep 5
done
[ "$m" = "$TITLE" ] || { echo "drive $TAG: TITLE NEVER APPEARED" >>"$OUT"; kill -9 $DBPID; exit 1; }
echo "drive $TAG: TITLE at poll $i" >>"$OUT"
# CONTINUE: Down,Down,Return
for attempt in 1 2 3; do
  DISPLAY=:99 xdotool key --window "$WIN" Down 2>/dev/null; sleep 0.5
  DISPLAY=:99 xdotool key --window "$WIN" Down 2>/dev/null; sleep 0.5
  DISPLAY=:99 xdotool key --window "$WIN" Return 2>/dev/null; sleep 3
  DISPLAY=:99 import -window root "/tmp/hudfix/$TAG-mapcheck-$attempt.png" 2>/dev/null
  m=$(md5sum "/tmp/hudfix/$TAG-mapcheck-$attempt.png" | cut -d' ' -f1)
  echo "attempt $attempt map-check md5=$m" >>"$OUT"
  [ "$m" != "$TITLE" ] && { echo "ON MAP" >>"$OUT"; break; }
done
[ "$m" != "$TITLE" ] || { echo "drive $TAG: MAP NEVER REACHED" >>"$OUT"; kill -9 $DBPID; exit 1; }
sleep 8  # TURN-001 banner (~2s) gone, stable map frame
n=0
while read -r kind arg; do
  if [ "$kind" = "K" ]; then
    DISPLAY=:99 xdotool key --window "$WIN" "$arg" 2>/dev/null
    sleep 0.6
  elif [ "$kind" = "S" ]; then
    DISPLAY=:99 import -window root "$OUTDIR/$arg.png" 2>/dev/null
    n=$((n+1))
    if [ $((n % 50)) -eq 0 ]; then echo "drive $TAG: $n shots $(date +%H:%M:%S)" >>"$OUT"; fi
  fi
done < "$SEQ"
echo "drive $TAG: done, $n shots $(date +%H:%M:%S)" >>"$OUT"
kill -9 $DBPID 2>/dev/null
echo "DRIVE-$TAG-DONE" >>"$OUT"
