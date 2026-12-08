#!/bin/bash
# fd2-4 task 2: port verification — drive build/fd2x86 to e32 s4-s9
# (Forest B) and capture each bottom-box page 3 times, ~1.2 s apart,
# so the idle-bob phase can be seen changing between frames.
# Based on verification/start-flow/test-start-flow.sh helpers and
# hall-kingqueen/drive_port_s1b2.sh. Run from the repo root.
# Output: verification/opening-script/forestb/port/*.png + run.log
set -u
cd ~/workspace/fd2_x86
export PATH="/home/hatch/workspace/tools/xdotool:/home/hatch/workspace/tools/imagemagick/bin:/home/hatch/workspace/tools/uv/python/cpython-3.12-linux-x86_64-gnu/bin:$PATH"
export DISPLAY=:99
DIR=verification/opening-script/forestb/port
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

echo "[1] launch port"
FD2X86_TYPE_MS=5 \
  stdbuf -oL -eL ./build/fd2x86 --quit-after-ms 600000 >>"$RUNLOG" 2>&1 &
GPID=$!
waitfor 10 "window 640x400 open" || { echo "FAIL: no window"; kill $GPID 2>/dev/null; exit 1; }
sleep 1

echo "[2] START -> opening walk"
key "FD2 \(native port\) - title" Return
waitfor 15 "opening walk complete" || { echo "FAIL: no walk"; kill $GPID 2>/dev/null; exit 1; }

echo "[3] advance through e33 s0 (7 pages) and s1 (13 blocks)"
waitfor 20 "dialogue entry 33 sub 0 block 1/6" || { echo "FAIL: no s0"; kill $GPID 2>/dev/null; exit 1; }
for i in $(seq 1 12); do
  grep -q "dialogue entry 33 sub 1 block" "$RUNLOG" 2>/dev/null && break
  key "FD2 \(native port\) - title" Return; sleep 1.5
done
waitfor 30 "dialogue entry 33 sub 1 block 1/13" || { echo "FAIL: no s1"; kill $GPID 2>/dev/null; exit 1; }
# s1 has 13 blocks; each block may be 1-2 pages. Advance until the
# fade starts (s2 begins after s1).
for i in $(seq 1 30); do
  grep -q "fade through black" "$RUNLOG" 2>/dev/null && break
  key "FD2 \(native port\) - title" Return; sleep 1.2
done
waitfor 20 "fade through black" || { echo "FAIL: no fade"; kill $GPID 2>/dev/null; exit 1; }
echo "[3] fade started"

echo "[4] advance through wild (e33 s2-s5, 22 blocks), then forest (e32 s0)"
for i in $(seq 1 40); do
  grep -q "dialogue entry 32 sub 0 block" "$RUNLOG" 2>/dev/null && break
  key "FD2 \(native port\) - title" Return; sleep 1.2
done
waitfor 20 "dialogue entry 32 sub 0 block" || { echo "FAIL: no forest"; tail -5 "$RUNLOG"; kill $GPID 2>/dev/null; exit 1; }
echo "[4] forest reached"

echo "[5] advance to e32 s4 (Forest B start) and capture pages"
# s0-s3 are forest A (3 subs) + forest C (s3). Advance until s4.
for i in $(seq 1 30); do
  grep -q "dialogue entry 32 sub 4 block" "$RUNLOG" 2>/dev/null && break
  key "FD2 \(native port\) - title" Return; sleep 1.2
done
waitfor 20 "dialogue entry 32 sub 4 block" || { echo "FAIL: no s4"; kill $GPID 2>/dev/null; exit 1; }
echo "[5] s4 reached; capturing Forest B pages (3 shots each, 1.2 s apart)"

# Capture the current page 3x, then advance. Stop when s10/night starts
# (e32 has subs 0-9; after s9 comes the night walk).
for page in $(seq 1 40); do
  # Which sub/block are we on?
  cur=$(grep -oE "dialogue entry 32 sub [0-9]+ block [0-9]+/[0-9]+" "$RUNLOG" | tail -1)
  echo "[5] page $page: $cur"
  sub=$(echo "$cur" | sed -E 's/.*sub ([0-9]+) block.*/\1/')
  blk=$(echo "$cur" | sed -E 's/.*block ([0-9]+)\/.*/\1/')
  if [ -z "$sub" ] || [ "$sub" -ge 10 ] 2>/dev/null; then break; fi
  if grep -q "night walk" "$RUNLOG" 2>/dev/null; then break; fi
  tag="s${sub}b${blk}"
  shot "port-${tag}-a.png"; sleep 1.2
  shot "port-${tag}-b.png"; sleep 1.2
  shot "port-${tag}-c.png"
  key "FD2 \(native port\) - title" Return; sleep 1.2
done

echo "[6] stop"
kill $GPID 2>/dev/null; sleep 1; pkill -x fd2x86 2>/dev/null
echo "FORESTB PORT CAPTURE DONE"
ls "$DIR"/*.png | head -50
