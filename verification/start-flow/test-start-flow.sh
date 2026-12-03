#!/bin/bash
# START-flow live test (2026-12-03): title -> Return (START) -> opening
# dialogue (6 blocks, Return to advance) -> map 3 live window ->
# arrow keys move the cursor -> close window, exit 0.
# Screenshots land in verification/start-flow/*.png; the program log
# is verification/start-flow/run.log. Run from the repo root.
set -u
cd ~/workspace/fd2_x86
export DISPLAY=:99
DIR=verification/start-flow
RUNLOG=$DIR/run.log
mkdir -p "$DIR"
: > "$RUNLOG"

key() { # key <window-name-substring> <key>
  # NOTE: no windowactivate --sync here: this Xvfb has no window
  # manager, so activation fails ("claims not to support
  # _NET_ACTIVE_WINDOW") and the chained key never lands. Plain
  # `key` sets the input focus itself and works (verified 2026-12-03).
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

echo "[1] launch title window"
stdbuf -oL -eL ./build-final/fd2x86 --quit-after-ms 45000 >>"$RUNLOG" 2>&1 &
 echo "launched pid $!" >>"$RUNLOG"
GPID=$!
if ! waitfor 10 "window 640x400 open"; then
  echo "FAIL: title window did not open (log:)"; tail -n 5 "$RUNLOG"; kill $GPID 2>/dev/null; exit 1
fi
sleep 1
if ! DISPLAY=:99 xdotool search --onlyvisible --name "FD2 \(native port\) - title" >/dev/null 2>&1; then
  echo "FAIL: title window did not appear"; kill $GPID 2>/dev/null; exit 1
fi
shot shot-01-title.png
echo "[1] title window OK"

echo "[2] Return on START -> opening dialogue"
key "FD2 \(native port\) - title" Return
waitfor 10 "opening dialogue block 1/6" || { echo "FAIL: no dialogue block 1"; kill $GPID 2>/dev/null; exit 1; }
sleep 2
shot shot-02-dialogue-block1.png
echo "[2] dialogue block 1 showing"

echo "[3] advance through the dialogue with Return"
for i in $(seq 1 30); do
  if grep -q "entering map 3" "$RUNLOG" 2>/dev/null; then break; fi
  key "FD2 \(native port\) - title" Return
  sleep 0.8
  if [ "$i" = 8 ]; then shot shot-02b-dialogue-later.png; fi
done
waitfor 10 "entering map 3" || { echo "FAIL: did not reach map 3"; kill $GPID 2>/dev/null; exit 1; }
sleep 1.5
if ! DISPLAY=:99 xdotool search --onlyvisible --name "FD2 \(native port\) - map" >/dev/null 2>&1; then
  echo "FAIL: map window did not appear"; kill $GPID 2>/dev/null; exit 1
fi
shot shot-03-map3.png
echo "[3] entered map 3"

echo "[4] move the cursor in map 3"
key "FD2 \(native port\) - map" Down
sleep 0.5
key "FD2 \(native port\) - map" Down
sleep 0.5
key "FD2 \(native port\) - map" Right
sleep 1
shot shot-04-map3-moved.png
grep "map step" "$RUNLOG" | tail -n 4

echo "[5] wait for the program to exit on its own (--quit-after-ms)"
# NOTE: do NOT close the window with xdotool windowclose here: on
# this Xvfb, closing the window that way makes SDL die with an X
# BadWindow error (XInputExtension) and exit 1 -- pre-existing,
# reproduced on plain --map 3 too (2026-12-03), unrelated to the
# START flow. The clean exit is via --quit-after-ms.
for i in $(seq 1 50); do kill -0 $GPID 2>/dev/null || break; sleep 1; done
if kill -0 $GPID 2>/dev/null; then
  echo "FAIL: program did not exit in time"; kill $GPID 2>/dev/null; exit 1
fi
wait $GPID 2>/dev/null
echo "program exit code: $?"
grep -E "menu action|opening dialogue complete|ok \(--map 3\)" "$RUNLOG"
echo "START-FLOW TEST DONE"
