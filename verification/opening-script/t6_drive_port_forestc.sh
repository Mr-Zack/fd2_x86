#!/bin/bash
# fd2-4 task 6: port verification -- drive build/fd2x86 to e32 s3
# (Forest C), capture a time series on s3b1 and s3b2 to check the
# (28,46) figure's 360/361 phase behaviour.
# Output: verification/opening-script/t6-forestc/port-s3b1-NN.png and
# port-s3b2-NN.png (1024x768 root shots) + port-run.log
set -u
cd ~/workspace/fd2_x86
export PATH="/home/hatch/workspace/tools/xdotool:/home/hatch/workspace/tools/imagemagick/bin:/home/hatch/workspace/tools/uv/python/cpython-3.12-linux-x86_64-gnu/bin:$PATH"
export DISPLAY=:99
DIR=verification/opening-script/t6-forestc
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

echo "[3] advance through e33 s0/s1 to the fade"
waitfor 20 "dialogue entry 33 sub 0 block 1/6" || { echo "FAIL: no s0"; kill $GPID 2>/dev/null; exit 1; }
for i in $(seq 1 12); do
  grep -q "dialogue entry 33 sub 1 block" "$RUNLOG" 2>/dev/null && break
  key "FD2 \\(native port\\) - title" Return; sleep 1.5
done
waitfor 30 "dialogue entry 33 sub 1 block 1/13" || { echo "FAIL: no s1"; kill $GPID 2>/dev/null; exit 1; }
for i in $(seq 1 30); do
  grep -q "fade through black" "$RUNLOG" 2>/dev/null && break
  key "FD2 \\(native port\\) - title" Return; sleep 1.2
done
waitfor 20 "fade through black" || { echo "FAIL: no fade"; kill $GPID 2>/dev/null; exit 1; }

echo "[4] advance through wild to forest s3"
for i in $(seq 1 40); do
  grep -q "dialogue entry 32 sub 0 block" "$RUNLOG" 2>/dev/null && break
  key "FD2 \\(native port\\) - title" Return; sleep 1.2
done
waitfor 20 "dialogue entry 32 sub 0 block" || { echo "FAIL: no forest"; kill $GPID 2>/dev/null; exit 1; }
for i in $(seq 1 30); do
  grep -q "dialogue entry 32 sub 3 block 1/" "$RUNLOG" 2>/dev/null && break
  key "FD2 \\(native port\\) - title" Return; sleep 1.2
done
waitfor 20 "dialogue entry 32 sub 3 block 1/" || { echo "FAIL: no s3b1"; tail -5 "$RUNLOG"; kill $GPID 2>/dev/null; exit 1; }
echo "[4] s3b1 showing; letting it type out"
sleep 2

echo "[5] capture s3b1 time series (20 frames, ~0.5 s apart)"
for i in $(seq -w 0 19); do
  shot "port-s3b1-$i.png"
  sleep 0.5
done

echo "[6] advance to s3b2, capture time series"
key "FD2 \\(native port\\) - title" Return
waitfor 15 "dialogue entry 32 sub 3 block 2/" || { echo "FAIL: no s3b2"; tail -5 "$RUNLOG"; kill $GPID 2>/dev/null; exit 1; }
sleep 2
for i in $(seq -w 0 19); do
  shot "port-s3b2-$i.png"
  sleep 0.5
done

echo "[7] stop"
kill $GPID 2>/dev/null; sleep 1; pkill -x fd2x86 2>/dev/null
echo "FORESTC PORT CAPTURE DONE"
ls "$DIR"/port-s3b1-*.png "$DIR"/port-s3b2-*.png | wc -l
