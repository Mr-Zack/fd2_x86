#!/bin/bash
# fd2-4 task 5: port verification -- drive build/fd2x86 to e32 s9b7,
# press Return, then capture the night walk every 0.5 s for ~8 s.
# Output: verification/opening-script/t5-nightwalk/port-night-NN.png
# (1024x768 root shots) + run.log
set -u
cd ~/workspace/fd2_x86
export PATH="/home/hatch/workspace/tools/xdotool:/home/hatch/workspace/tools/imagemagick/bin:/home/hatch/workspace/tools/uv/python/cpython-3.12-linux-x86_64-gnu/bin:$PATH"
export DISPLAY=:99
DIR=verification/opening-script/t5-nightwalk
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

echo "[4] advance through wild to forest s4"
for i in $(seq 1 40); do
  grep -q "dialogue entry 32 sub 0 block" "$RUNLOG" 2>/dev/null && break
  key "FD2 \\(native port\\) - title" Return; sleep 1.2
done
waitfor 20 "dialogue entry 32 sub 0 block" || { echo "FAIL: no forest"; kill $GPID 2>/dev/null; exit 1; }
for i in $(seq 1 30); do
  grep -q "dialogue entry 32 sub 4 block" "$RUNLOG" 2>/dev/null && break
  key "FD2 \\(native port\\) - title" Return; sleep 1.2
done
waitfor 20 "dialogue entry 32 sub 4 block" || { echo "FAIL: no s4"; kill $GPID 2>/dev/null; exit 1; }

echo "[5] fast-forward through Forest B to s9b7"
for i in $(seq 1 40); do
  grep -q "dialogue entry 32 sub 9 block 7/7" "$RUNLOG" 2>/dev/null && break
  key "FD2 \\(native port\\) - title" Return; sleep 1.2
done
waitfor 20 "dialogue entry 32 sub 9 block 7/7" || { echo "FAIL: no s9b7"; tail -5 "$RUNLOG"; kill $GPID 2>/dev/null; exit 1; }
echo "[5] s9b7 showing; letting it type out"
sleep 1.5

echo "[6] Return -> night walk; capture every 0.5 s for 8 s"
key "FD2 \\(native port\\) - title" Return
for i in $(seq -w 0 15); do
  shot "port-night-$i.png"
  sleep 0.5
done
waitfor 15 "night walk" || echo "NOTE: no night-walk log line (already done?)"
grep "night walk" "$RUNLOG" | tail -2

echo "[7] stop"
kill $GPID 2>/dev/null; sleep 1; pkill -x fd2x86 2>/dev/null
echo "NIGHT PORT CAPTURE DONE"
ls "$DIR"/port-night-*.png | wc -l
