#!/bin/bash
# fd2-4 task 7: port verification -- drive build/fd2x86 through the
# hall walk and e33 s0 to the stairs walk, then capture the walk end
# densely (every ~0.3 s) until the s1 box appears. Compares the hero
# trajectory and box timing against the original dense capture.
# Output: verification/opening-script/t7-stairs/port-stairs-NN.png
# (1024x768 root shots) + port-run.log
set -u
cd ~/workspace/fd2_x86
export PATH="/home/hatch/workspace/tools/xdotool:/home/hatch/workspace/tools/imagemagick/bin:/home/hatch/workspace/tools/uv/python/cpython-3.12-linux-x86_64-gnu/bin:$PATH"
export DISPLAY=:99
DIR=verification/opening-script/t7-stairs
RUNLOG=$DIR/port-run.log
mkdir -p "$DIR"
: > "$RUNLOG"

key() {
  DISPLAY=:99 xdotool search --onlyvisible --name "$1" key "$2" 2>>"$RUNLOG" || true
}
shot() {
  DISPLAY=:99 import -window root "$DIR/$1" 2>>"$RUNLOG" || true
}
waitfor() {
  local n=0
  while [ $n -lt "$1" ]; do
    grep -q "$2" "$RUNLOG" 2>/dev/null && return 0
    sleep 1; n=$((n+1))
  done
  return 1
}

pkill -x fd2x86 2>/dev/null; sleep 1

echo "[1] launch port"
FD2X86_TYPE_MS=5 \
  stdbuf -oL -eL ./build/fd2x86 --quit-after-ms 600000 >>"$RUNLOG" 2>&1 &
GPID=$!
waitfor 10 "window 640x400 open" || { echo "FAIL: no window"; kill $GPID 2>/dev/null; exit 1; }
sleep 1

echo "[2] START -> opening walk"
key "FD2 \\(native port\\) - title" Return
waitfor 15 "opening walk complete" || { echo "FAIL: no walk"; kill $GPID 2>/dev/null; exit 1; }

echo "[3] advance through e33 s0 to the last hall page"
waitfor 20 "dialogue entry 33 sub 0 block 1/6" || { echo "FAIL: no s0"; kill $GPID 2>/dev/null; exit 1; }
for i in $(seq 1 20); do
  grep -q "dialogue entry 33 sub 0 block 6/6" "$RUNLOG" 2>/dev/null && break
  key "FD2 \\(native port\\) - title" Return; sleep 1.2
done
waitfor 20 "dialogue entry 33 sub 0 block 6/6" || { echo "FAIL: no s0b5"; tail -5 "$RUNLOG"; kill $GPID 2>/dev/null; exit 1; }
echo "[3] s0b5 showing; letting it type out"
sleep 2

echo "[4] Return -> stairs walk; dense capture (25 frames, ~0.3 s apart)"
key "FD2 \\(native port\\) - title" Return
for i in $(seq -w 0 24); do
  shot "port-stairs-$i.png"
  sleep 0.3
done
waitfor 15 "dialogue entry 33 sub 1 block 1/13" || echo "NOTE: no s1b0 log line yet"

echo "[5] stop"
kill $GPID 2>/dev/null; sleep 1; pkill -x fd2x86 2>/dev/null
echo "STAIRS PORT CAPTURE DONE"
ls "$DIR"/port-stairs-*.png | wc -l
grep "stairs walk" "$RUNLOG" | tail -2
