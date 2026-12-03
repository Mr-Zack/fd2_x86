#!/bin/bash
# Record a demo video of the native fd2x86 port on Xvfb :99.
# Scenes: title menu -> map 3 with sprites -> battle (x3-turn3 kill replay).
# Output: ~/workspace/fd2_x86/fd2x86-demo.mp4 (1024x768, 10 fps, silent).
set -u
cd ~/workspace/fd2_x86
export DISPLAY=:99
OUT=~/workspace/fd2_x86/fd2x86-demo.mp4
LOG=~/workspace/fd2_x86/logs/2026-12-03-demo-record.log
mkdir -p logs
: > "$LOG"

key() { # key <window-name-substring> <keys...>
  local win="$1"; shift
  DISPLAY=:99 xdotool search --onlyvisible --name "$win" windowactivate --sync key "$@" 2>>"$LOG" || true
}

# Clean slate on :99
pkill -f "build-final/fd2x86" 2>/dev/null; sleep 1

ffmpeg -f x11grab -video_size 1024x768 -framerate 10 -i :99 \
  -c:v libx264 -preset veryfast -crf 23 -pix_fmt yuv420p -y "$OUT" >>"$LOG" 2>&1 &
FFPID=$!
sleep 2

# Scene 1: title, menu navigation (Down, Down, Up; no confirm, it would exit)
echo "[scene1 title]" >>"$LOG"
DISPLAY=:99 ./build-final/fd2x86 --no-audio --quit-after-ms 8000 >>"$LOG" 2>&1 &
GPID=$!
sleep 2; key "FD2 (native port) - title" Down
sleep 1.5; key "FD2 (native port) - title" Down
sleep 1.5; key "FD2 (native port) - title" Up
wait $GPID

# Scene 2: map 3 with animated sprites, cursor walk
echo "[scene2 map]" >>"$LOG"
DISPLAY=:99 ./build-final/fd2x86 --map 3 --sprites --animate --no-audio --quit-after-ms 12000 >>"$LOG" 2>&1 &
GPID=$!
sleep 2; key "FD2 (native port) - map" Right
sleep 1; key "FD2 (native port) - map" Down
sleep 1; key "FD2 (native port) - map" Down
sleep 1; key "FD2 (native port) - map" Left
sleep 1; key "FD2 (native port) - map" Up
wait $GPID

# Scene 3: battle, x3-turn3 kill replay (scripted sequence, window mode)
echo "[scene3 battle]" >>"$LOG"
DISPLAY=:99 ./build-final/fd2x86 --map 3 --sprites --battle --battle-scenario x3-turn3 \
  --battle-sequence 'Return,Up,Return,Up,Return,Return' --no-audio --quit-after-ms 15000 >>"$LOG" 2>&1 &
GPID=$!
wait $GPID

sleep 1
kill -INT $FFPID 2>/dev/null
wait $FFPID 2>/dev/null
echo "[done] $OUT" >>"$LOG"
ls -lh "$OUT" >>"$LOG"
ffprobe -v error -show_entries format=duration,size -of default=noprint_wrappers=1 "$OUT" >>"$LOG" 2>&1
