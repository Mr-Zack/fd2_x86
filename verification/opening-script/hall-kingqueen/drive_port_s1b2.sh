#!/bin/bash
# fd2-4 task 1: port reproduction — drive build/fd2x86 to e33 s1 b2
# (the page where the original shows the king and queen on thrones
# at camera (68,92), bottom box) and capture it.
# Based on verification/start-flow/test-start-flow.sh (same key/shot
# helpers, same no-windowactivate rule). Run from the repo root.
# Output: verification/opening-script/hall-kingqueen/port/*.png + run.log
set -u
cd ~/workspace/fd2_x86
export DISPLAY=:99
DIR=verification/opening-script/hall-kingqueen/port
RUNLOG=$DIR/run.log
mkdir -p "$DIR"
: > "$RUNLOG"

key() { # key <window-name-substring> <key>
  DISPLAY=:99 xdotool search --onlyvisible --name "$1" key "$2" 2>>"$RUNLOG" || true
}
shot() { # shot <file>
  DISPLAY=:99 import -window root "$DIR/$1" 2>>"$RUNLOG" || true
}
waitfor() { # waitfor <seconds> <grep-pattern>
  local n=0
  while [ $n -lt "$1" ]; do
    grep -q "$2" "$RUNLOG" 2>/dev/null && return 0
    sleep 1; n=$((n+1))
  done
  return 1
}

pkill -x fd2x86 2>/dev/null; sleep 1

echo "[1] launch port title window"
FD2X86_TYPE_MS=5 \
  stdbuf -oL -eL ./build/fd2x86 --quit-after-ms 300000 >>"$RUNLOG" 2>&1 &
GPID=$!
echo "launched pid $GPID" >>"$RUNLOG"
if ! waitfor 10 "window 640x400 open"; then
  echo "FAIL: title window did not open"; tail -n 5 "$RUNLOG"; kill $GPID 2>/dev/null; exit 1
fi
sleep 1
shot port-title.png
echo "[1] title OK"

echo "[2] Return on START -> opening walk"
key "FD2 \(native port\) - title" Return
waitfor 15 "opening walk complete" || { echo "FAIL: walk did not complete"; kill $GPID 2>/dev/null; exit 1; }
echo "[2] walk complete"
sleep 0.5
shot port-walk-top.png

echo "[3] advance through e33 s0 (7 pages: b0 b1 b2 b3p1 b3p2 b4 b5)"
waitfor 20 "dialogue entry 33 sub 0 block 1/6" || { echo "FAIL: no s0 block 1"; kill $GPID 2>/dev/null; exit 1; }
# s0 has 7 pages; each Return advances one page (a pause page needs a
# second Return). Press Return, wait for the next block marker or 1.5 s.
for i in $(seq 1 10); do
  if grep -q "dialogue entry 33 sub 1 block" "$RUNLOG" 2>/dev/null; then break; fi
  key "FD2 \(native port\) - title" Return
  sleep 1.5
  echo "[3] Return $i sent; log tail: $(grep -E 'dialogue entry 33' "$RUNLOG" | tail -1)"
done
# The stairs walk runs automatically after s0; s1 dialogue starts after it.
waitfor 30 "dialogue entry 33 sub 1 block 1/13" || { echo "FAIL: no s1 block 1"; tail -n 10 "$RUNLOG"; kill $GPID 2>/dev/null; exit 1; }
echo "[3] s1 block 1 showing"

echo "[4] advance to s1 b2 (3rd s1 page, bottom box, camera 68,92)"
# s1 b0 and b1 are top-box pages; b2 is the bottom-box page with thrones.
# Press Return once to go b0->b1, capture; Return again b1->b2, capture.
sleep 1.5
shot port-s1b0.png
key "FD2 \(native port\) - title" Return
sleep 1.5
shot port-s1b1.png
key "FD2 \(native port\) - title" Return
sleep 1.5
shot port-s1b2.png
echo "[4] s1b2 captured (should show thrones + king/queen if fixed)"
grep -E "dialogue entry 33 sub 1" "$RUNLOG" | tail -5

echo "[5] stop"
kill $GPID 2>/dev/null
sleep 1
pkill -x fd2x86 2>/dev/null
echo "PORT S1B2 CAPTURE DONE"
ls -la "$DIR"/*.png
