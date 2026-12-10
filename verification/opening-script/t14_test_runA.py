"""Test-only runner: t14 runA (final wave + victory) with the new
driver tactics (shared focus, hero herb, death detection). Runs
only run_final_victory() from t14_drive_port_waves.py so one
iteration costs ~10-15 min instead of the full driver's ~30.
Usage: python3 t14_test_runA.py  (from verification/opening-script)
"""
import sys
sys.path.insert(0, ".")
import t14_drive_port_waves as t14

ok = t14.run_final_victory()
print("runA test:", "PASS" if ok else "FAIL")
