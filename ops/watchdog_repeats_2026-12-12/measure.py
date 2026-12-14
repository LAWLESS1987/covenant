#!/usr/bin/env python3
"""M6 (A538 crossings round): how much of one day's watchdog log repeats itself?

Reads logs/watchdog.log on the machine that runs the watchdog (gitignored) and counts, for one UTC day, the lines whose
message (timestamp and level removed) already appeared earlier that day, exactly, and again with every number masked.
It counts repetition across the whole day, not strictly "same as the previous round"; a message that recurs after a
real change in between is counted as a repeat too, so this is an upper bound on what a change-only log would drop.

    python ops/watchdog_repeats_2026-12-12/measure.py [REPO_ROOT] [YYYY-MM-DD]
"""
import collections
import os
import re
import sys

root = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
day = sys.argv[2] if len(sys.argv) > 2 else "2026-12-11"
path = os.path.join(root, "logs", "watchdog.log")
if not os.path.exists(path):
    sys.exit("no %s: NOT MEASURED" % path)
lines = [ln.rstrip("\n") for ln in open(path, encoding="utf-8", errors="replace") if ln.startswith(day + "T")]
if not lines:
    sys.exit("no lines stamped %s in %s: NOT MEASURED" % (day, path))
msg = [re.sub(r"^\S+\s+\S+\s+", "", ln) for ln in lines]
exact = collections.Counter(msg)
masked = collections.Counter(re.sub(r"\d+(\.\d+)?", "#", m) for m in msg)
rep = sum(n - 1 for n in exact.values())
repm = sum(n - 1 for n in masked.values())
print("watchdog.log, lines stamped %s (UTC): %d" % (day, len(lines)))
print("distinct messages: %d exact, %d with numbers masked" % (len(exact), len(masked)))
print("lines repeating an earlier line of that day: %d exact (%.0f%%), %d with numbers masked (%.0f%%)"
      % (rep, 100.0 * rep / len(lines), repm, 100.0 * repm / len(lines)))
print("messages seen most often: %s" % [n for _m, n in exact.most_common(5)])
