#!/bin/bash
# fd2-4 task 20 full regression chain on SHA bf3d4f94...
# (s4 + SE-wave tiles + spawnWaveUnit acted fix).
# Runs the drivers sequentially (they share DISPLAY :99 and the
# fd2x86 window, so they must not overlap). Logs to
# goals/fd2-4/hidden_files/regress-2026-12-10/t20-chain.log.
# Usage: bash t20_regress_chain.sh  (run from the repo root, background)
set -u
REPO=/home/hatch/workspace/fd2_x86
VS=$REPO/verification/opening-script
PY=/home/hatch/workspace/tools/uv/python/cpython-3.12-linux-x86_64-gnu/bin/python3
export DISPLAY=:99
export PATH="/home/hatch/workspace/tools/xdotool:/home/hatch/workspace/tools/imagemagick/bin:/home/hatch/workspace/tools/uv/python/cpython-3.12-linux-x86_64-gnu/bin:$PATH"
LOG=/home/hatch/workspace/goals/fd2-4/hidden_files/regress-2026-12-10/t20-chain.log
mkdir -p /tmp/f10/f7-strict
mkdir -p "$(dirname "$LOG")"
: > "$LOG"
echo "=== t20 regression chain start $(date -u '+%Y-%m-%d %H:%M:%S UTC') ===" >> "$LOG"
echo "SHA build: $(sha256sum $REPO/build/fd2x86 | cut -d' ' -f1)" >> "$LOG"
echo "SHA final: $(sha256sum $REPO/build-final/fd2x86 | cut -d' ' -f1)" >> "$LOG"

run_one() {
    local name="$1"; shift
    local cmd="$1"; shift
    echo "--- $name start $(date -u '+%H:%M:%S') ---" >> "$LOG"
    # Kill any leftover fd2x86 from a previous driver before starting.
    pkill -x fd2x86 2>/dev/null; sleep 2
    (cd "$VS" && $PY $cmd >> "$LOG" 2>&1)
    local rc=$?
    echo "--- $name exit=$rc $(date -u '+%H:%M:%S') ---" >> "$LOG"
    return $rc
}

FAIL=0
run_one "controls" "t17_verify_controls.py" || FAIL=1
run_one "fix" "t17_verify_fix_port.py" || FAIL=1
run_one "fix2" "t17_verify_fix2_port.py" || FAIL=1
run_one "fix3" "t17_verify_fix3_port.py" || FAIL=1
run_one "path" "t17_verify_path_port.py" || FAIL=1
run_one "t12" "t12_drive_port_s3.py" || FAIL=1
run_one "t13" "t13_drive_port_s5s6.py" || FAIL=1
run_one "t14" "t14_drive_port_waves.py" || FAIL=1
run_one "t15" "t15_drive_port_s7s8s9.py" || FAIL=1
run_one "t16" "t16_regression_s7s8s9.py" || FAIL=1
run_one "accept_f7" "../f7-battle/accept_f7.py" || FAIL=1

echo "=== t20 regression chain done FAIL=$FAIL $(date -u '+%Y-%m-%d %H:%M:%S UTC') ===" >> "$LOG"
exit $FAIL
