#!/usr/bin/env python3
"""tools/quiet_window.py -- is now a safe time for heavy or live-tree work on this PC? (A361, 2026-10-17)

WHY. Twice on 2026-10-17 my own work turned the system's scheduled checks red:
  - the nightly's launch gates read "11 PASS 1 BLOCKED" while my edits were uncommitted in the live tree (A359);
  - the daily's full sweep failed test_b5_mine_latency.py while my llama-bench runs held the CPU. It passed 31/31,
    twice, on a quiet machine afterwards.
Both were noise I made, and both reached him as failures. This answers one question before heavy work starts: is a
scheduled check running, or about to?

WHAT IT READS.
  - The clock: the nightly (CovenantDistill) fires at a fixed 07:30 UTC and runs about an hour and a half; the daily
    follows from the watchdog's hourly self-eval. So BUSY_FROM_UTC..BUSY_TO_UTC is busy. (A565, 2026-12-18: this read
    a local window until the winter clock change moved the nightly an hour earlier in local time and outside it --
    docs/RETRACTED.json A565-QUIET-WINDOW-LOCAL-2026-12-18.)
  - The processes: covenant_nightly.py, covenant_daily.py, covenant_one.py or launch_check.py running now is busy,
    at any hour. CANNOT SEE: a process in another logon session. Since the S4U boot tasks (2026-12-07) the watchdog
    runs in session 0, so the daily it launches runs there too, and a signed-in reader cannot read its command line.
    The clock is the only thing here that covers the daily; main() prints this beside the verdict.
Exit 0 = quiet, 1 = busy, with the reason printed. A reader of the window, not a lock: nothing is prevented.
LICENCE: public domain.
"""
from __future__ import annotations

import datetime as _dt
import subprocess
import sys

# A565 (2026-12-18): held in UTC. CovenantDistill's trigger fires at 07:30Z in every season (76 of the 79 nightly passes from
# October to 12-18 start at 07:30Z): 03:30 local in summer time, 02:30 local in winter. The local window that was
# here (03:20-05:45) missed the first fifty minutes of every winter nightly. The daily follows the nightly; most
# dailies measured 12-09..12-17 ended by 10:15Z, one (12-10) at 11:12Z, so the end edge is a typical case, not a bound.
BUSY_FROM_UTC = (7, 20)   # UTC, inclusive
BUSY_TO_UTC = (10, 45)    # UTC, exclusive
WATCH = ("covenant_nightly.py", "covenant_daily.py", "covenant_one.py", "launch_check.py")


def in_window(now=None):
    """True inside the scheduled window. `now` may be aware (any zone) or naive; a naive time is read as THIS
    machine's local time, as it always was, then converted to UTC."""
    if now is None:
        now = _dt.datetime.now(_dt.timezone.utc)
    elif now.tzinfo is None:
        now = now.astimezone()
    u = now.astimezone(_dt.timezone.utc)
    t = (u.hour, u.minute)
    return BUSY_FROM_UTC <= t < BUSY_TO_UTC


def running(listing=None):
    """Names from WATCH found in the process command lines (Windows: wmic-free, via PowerShell CIM)."""
    if listing is None:
        try:
            listing = subprocess.run(
                ["powershell", "-NoProfile", "-Command",
                 "Get-CimInstance Win32_Process -Filter \"Name like 'python%'\" | ForEach-Object { $_.CommandLine }"],
                capture_output=True, text=True, timeout=30, creationflags=0x08000000 if sys.platform == "win32" else 0).stdout
        except Exception:                                                # noqa: BLE001
            listing = ""
    return sorted({w for w in WATCH if w in (listing or "")})


def verdict(now=None, listing=None):
    why = []
    if in_window(now):
        why.append("inside the scheduled window %02d:%02d-%02d:%02d UTC (nightly 07:30Z, daily after it)" % (BUSY_FROM_UTC + BUSY_TO_UTC))
    run = running(listing)
    if run:
        why.append("running now: " + ", ".join(run))
    return (not why), why


def main():
    ok, why = verdict()
    print("QUIET -- heavy or live-tree work will not collide with a scheduled check" if ok else "BUSY -- " + "; ".join(why))
    print("  (cannot see: processes in another logon session -- the S4U tasks' session 0, where the watchdog and the "
          "daily it launches run; the clock window is what covers those)")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
