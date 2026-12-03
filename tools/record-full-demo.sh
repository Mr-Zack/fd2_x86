#!/bin/bash
# Full, unskipped demo of the native fd2x86 port, in game order:
#  A. title (live window): menu Down/Down to CONTINUE, Return confirms
#  B. opening dialogue: FDTXT e33 s0 blocks 0-5, 3 s each (f6-text-test)
#  C. map 3 (live window): sprites + idle animation + cursor walk
#  D. battle: full 55-key X3 replay, seed 8, every step shown (2 fps)
# Output: ~/workspace/fd2_x86/fd2x86-full-demo.mp4 (1024x768, 10 fps, silent).
# Honest limits (see RUN.md / FINAL-REPORT): START now flows into the
# opening dialogue + map 3 in the live window (wired 2026-12-03), so A
# ends on confirm and the video cuts to the CONTINUE load state (map 3);
# B still uses pre-rendered opening-text frames (the live dialogue
# player exists, but this demo renders the 6 blocks as stills);
# battle has no real-time keys (Return/Escape are no-ops live), so D
# plays the full scripted replay frame by frame, nothing skipped.
set -u
cd ~/workspace/fd2_x86
export DISPLAY=:99
OUT=~/workspace/fd2_x86/fd2x86-full-demo.mp4
WORK=/tmp/f7full
LOG=~/workspace/fd2_x86/logs/2026-12-03-full-demo.log
mkdir -p logs "$WORK/steps" "$WORK/dlg"
: > "$LOG"
SEQ55='Down,Down,Left,Return,Up,Up,Up,Up,Up,Up,Left,Return,Down,Return,Down,Return,Down,Return,Return,Return,Return,Left,Left,Up,Up,Up,Up,Return,Up,Up,Up,Return,Down,Return,Down,Return,Down,Return,Return,Return,Return,Left,Left,Up,Up,Up,Up,Up,Up,Return,Up,Return,Up,Return,Return'

key() {
  DISPLAY=:99 xdotool search --onlyvisible --name "$1" windowactivate --sync key "$2" 2>>"$LOG" || true
}
grab() { # grab <out.mp4> ; starts ffmpeg, sets FF
  ffmpeg -f x11grab -video_size 1024x768 -framerate 10 -i :99 \
    -c:v libx264 -preset veryfast -crf 23 -pix_fmt yuv420p -y "$1" >>"$LOG" 2>&1 &
  FF=$!
  sleep 2
}
stopgrab() {
  kill -INT $FF 2>/dev/null; wait $FF 2>/dev/null
}

pkill -x fd2x86 2>/dev/null; sleep 1

# --- A. title (live) ---
echo "[A title]" >>"$LOG"
grab "$WORK/a-title.mp4"
DISPLAY=:99 ./build-final/fd2x86 --no-audio --quit-after-ms 9000 >>"$LOG" 2>&1 &
GPID=$!
sleep 2; key "FD2 (native port) - title" Down
sleep 1.5; key "FD2 (native port) - title" Down
sleep 1.5; key "FD2 (native port) - title" Return
wait $GPID 2>/dev/null; sleep 1
stopgrab

# --- B. opening dialogue frames ---
echo "[B dialogue]" >>"$LOG"
for b in 0 1 2 3 4 5; do
  ./build-final/f6-text-test --render 33 0 $b --dump "$WORK/dlg/dlg$b.ppm" >>"$LOG" 2>&1
done
ffmpeg -y -v error -framerate 1/3 -i "$WORK/dlg/dlg%d.ppm" \
  -vf "scale=640:400:flags=neighbor,pad=1024:768:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=10" \
  -c:v libx264 -preset veryfast -crf 23 -pix_fmt yuv420p "$WORK/b-dlg.mp4" >>"$LOG" 2>&1

# --- C. map 3 (live) ---
echo "[C map]" >>"$LOG"
grab "$WORK/c-map.mp4"
DISPLAY=:99 ./build-final/fd2x86 --map 3 --sprites --animate --no-audio --quit-after-ms 15000 >>"$LOG" 2>&1 &
GPID=$!
sleep 2; key "FD2 (native port) - map" Right
sleep 1; key "FD2 (native port) - map" Down
sleep 1; key "FD2 (native port) - map" Down
sleep 1; key "FD2 (native port) - map" Left
sleep 1; key "FD2 (native port) - map" Up
sleep 1; key "FD2 (native port) - map" Right
sleep 1; key "FD2 (native port) - map" Right
wait $GPID 2>/dev/null; sleep 1
stopgrab

# --- D. battle: full 55-key replay, every step ---
echo "[D battle]" >>"$LOG"
./build-final/fd2x86 --map 3 --sprites --sprite-phase 0 --battle --battle-rng-seed 8 \
  --battle-sequence "$SEQ55" --dump-steps "$WORK/steps" --no-window >>"$LOG" 2>&1
ffmpeg -y -v error -framerate 2 -i "$WORK/steps/step-%02d.ppm" \
  -vf "scale=640:400:flags=neighbor,pad=1024:768:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=10" \
  -c:v libx264 -preset veryfast -crf 23 -pix_fmt yuv420p "$WORK/d-dlg.mp4" >>"$LOG" 2>&1
# note: output named d-battle.mp4 below (fix filename)
mv "$WORK/d-dlg.mp4" "$WORK/d-battle.mp4" 2>/dev/null || true

# --- concat ---
ffmpeg -y -v error -i "$WORK/a-title.mp4" -i "$WORK/b-dlg.mp4" -i "$WORK/c-map.mp4" -i "$WORK/d-battle.mp4" \
  -filter_complex "[0:v][1:v][2:v][3:v]concat=n=4:v=1:a=0[outv]" -map "[outv]" \
  -c:v libx264 -preset veryfast -crf 23 -pix_fmt yuv420p "$OUT" >>"$LOG" 2>&1
echo "[done] $OUT" >>"$LOG"
ls -lh "$OUT" >>"$LOG"
ffprobe -v error -show_entries format=duration,size -of default=noprint_wrappers=1 "$OUT" >>"$LOG" 2>&1
