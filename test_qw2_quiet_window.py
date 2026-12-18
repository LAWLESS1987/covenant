#!/usr/bin/env python3
"""test_qw2_quiet_window.py -- A361: the quiet-window reader says BUSY inside the scheduled window and while a
scheduled check runs, and QUIET otherwise. Clock and process listing are handed in; nothing is run.
  QW2.1  08:00 UTC, nothing running: BUSY, and the reason names the window
  QW2.2  14:00 UTC, nothing running: QUIET
  QW2.3  14:00 UTC, covenant_one.py in the listing: BUSY, and the reason names it
  QW2.4  the window's edges in UTC: 07:19 quiet, 07:20 busy, 10:44 busy, 10:45 quiet
  QW2.5  A566: the winter clock. The nightly fires at 07:30Z in every season, so 02:30 EST (-05:00) is BUSY,
         02:30 EDT (-04:00) is QUIET and 03:30 EDT is BUSY. The local window that was here read 02:30 EST as quiet.
  QW2.6  a naive time is read as this machine's local time, not as UTC
A566 (2026-12-18): QW2.1-QW2.4 held local times before; the as-written suite is on branch
quiet-window-local-claim-as-written-2026-12-18 and the claim is A566-QUIET-WINDOW-LOCAL-2026-12-18.
"""
import datetime as dt
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "tools"))
import quiet_window as Q  # noqa: E402

PASSED, FAILED = [], []


def check(name, ok, detail=""):
    (PASSED if ok else FAILED).append(name)
    print("  %s %s%s" % ("ok  " if ok else "FAIL", name, "" if ok else "  -- %s" % (detail,)))


UTC = dt.timezone.utc
EST = dt.timezone(dt.timedelta(hours=-5))
EDT = dt.timezone(dt.timedelta(hours=-4))


def at(h, m, tz=UTC, day=(2026, 10, 17)):
    return dt.datetime(*day, h, m, tzinfo=tz)


def main():
    print("QW2 -- the quiet window")
    ok, why = Q.verdict(at(8, 0), listing="")
    check("QW2.1 08:00Z with nothing running is BUSY, for the window", not ok and "window" in " ".join(why), why)
    ok, why = Q.verdict(at(14, 0), listing="")
    check("QW2.2 14:00Z with nothing running is QUIET", ok and not why, why)
    ok, why = Q.verdict(at(14, 0), listing="C:\\x\\python.exe covenant_one.py --all\n")
    check("QW2.3 14:00Z with covenant_one.py running is BUSY, and says so", not ok and "covenant_one.py" in " ".join(why), why)
    edges = [Q.in_window(at(7, 19)), Q.in_window(at(7, 20)), Q.in_window(at(10, 44)), Q.in_window(at(10, 45))]
    check("QW2.4 edges: 07:19Z quiet, 07:20Z busy, 10:44Z busy, 10:45Z quiet", edges == [False, True, True, False], edges)
    dst = [Q.in_window(at(2, 30, EST, (2026, 12, 18))), Q.in_window(at(2, 30, EDT)), Q.in_window(at(3, 30, EDT))]
    check("QW2.5 the winter clock: 02:30 EST busy (07:30Z), 02:30 EDT quiet (06:30Z), 03:30 EDT busy (07:30Z)",
          dst == [True, False, True], dst)
    naive = dt.datetime(2026, 12, 18, 12, 0)
    want = Q.in_window(naive.astimezone())
    check("QW2.6 a naive time is read as local time, as before, then converted",
          Q.in_window(naive) == want and Q.in_window(naive.replace(tzinfo=UTC)) is False, (Q.in_window(naive), want))
    print("\nQW2: %d/%d passed" % (len(PASSED), len(PASSED) + len(FAILED)))
    return 0 if not FAILED else 1


if __name__ == "__main__":
    sys.exit(main())
