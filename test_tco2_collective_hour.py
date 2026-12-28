#!/usr/bin/env python3
"""TCO2. Exercise the hourly counter on synthetic local segments with no calls to a model."""
import json
import os
from pathlib import Path
import sys
import tempfile
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import covenant_tetsu_collective as C

NOW = 1_800_000_000
START = NOW - 3600
tests = []


def check(name, condition):
    tests.append(bool(condition))
    print(("ok   " if condition else "FAIL ") + name)


def ask(at, ok):
    return {"at": at, "ok": ok, "error": "fixture-private"}


def write(path, rows):
    with path.open("w", encoding="utf-8") as out:
        for row in rows:
            out.write(json.dumps(row) + "\n")


def read(path):
    return C.his_activity(now=NOW, reflex_log=reflex, asks_log=path)


def pair(a):
    return a["asks_answered"], a["asks_failed"]


def say(a):
    return C.render({"you": a})


# Every path belongs to this test. Preserve the synthetic files like TCO1.
folder = Path(tempfile.mkdtemp(prefix="tco2-"))
current = folder / "asks"
previous = folder / "asks.prev"
reflex = folder / "reflex"
old, good, bad = ask(START - 1, True), ask(NOW - 1, True), ask(START, False)
write(reflex, [{"t": START - 1}, {"t": NOW, "sig": "fixture-private"}])
write(current, [good, old, bad, ask(NOW, True), ask(NOW + 1, True)])
intact = read(current)
check("both UTC boundaries included, future and stale rows excluded, including out-of-order records",
      pair(intact) == (2, 1) and "answered 2 ask(s), 1 failed" in say(intact))
write(previous, [old, bad])
write(current, [good, ask(NOW, True)])
check("same hour across rotation counts the previous failure once", read(current) == intact)
check("repeated readings have no side effects", read(current) == read(current) == intact)
write(previous, [old, bad, bad])
write(current, [bad, good])
check("equal records at different offsets or in different segments are separate events", pair(read(current)) == (1, 3))

solo = folder / "solo"
for count in (1999, 2000, 2001):
    write(solo, [old, bad] + [good] * (count - 1))
    write(reflex, [{"t": START - 1}] + [{"t": NOW}] * count)
    a = read(solo)
    check("%d eligible rows in each active file" % count, pair(a) == (count - 1, 1) and a["reflex_fired"] == count)
write(reflex, [{"t": START - 1}, {"t": "2027-01-15T08:00:00Z", "sig": "fixture-private"}])
check("the reflex writer's UTC time is supported", read(solo)["reflex_fired"] == 1)
write(solo, [old])
check("verified quiet window can report zero", pair(read(solo)) == (0, 0))
write(previous, [bad])
write(current, [good])
a = read(current)
check("older segments may have been overwritten, so visible totals are lower bounds",
      pair(a) == (1, 1) and "at least 1 ask(s)" in say(a) and "at least 1 failed" in say(a))
write(solo, [good])
a = read(solo)
check("an uncovered start cannot establish zero failures",
      pair(a) == (1, None) and "at least 1 ask(s)" in say(a) and "failures unknown" in say(a))
write(solo, [])
check("empty file alone does not establish an idle hour", pair(read(solo)) == (None, None))
write(solo, [old, bad, good, ask("2027-01-15T08:00:00broken", True), ask(True, True)])
a = read(solo)
check("malformed timestamps mark partial coverage", pair(a) == (1, 1) and "at least 1 failed" in say(a))
write(solo, [old, good, {"at": NOW}, ask(NOW, "false")])
a = read(solo)
check("unknown results cannot be classified as a success or a failure", pair(a) == (1, None))
write(solo, [old, good])
with solo.open("ab") as out:
    out.write(b"\xff\n" + b"x" * 1_100_000 + b"\n" + json.dumps(bad).encode() + b"\n{")
try:
    a = read(solo)
except UnicodeError:
    a = None
check("damaged, oversized and torn lines qualify totals and the next valid row still counts",
      a is not None and pair(a) == (1, 1) and "at least 1 failed" in say(a))

write(current, [old, good])
write(previous, [old, bad])
real_open = open


def blocked(path, *args, **kw):
    if Path(path) == previous:
        raise PermissionError()
    return real_open(path, *args, **kw)


with mock.patch.object(C, "open", blocked, create=True):
    a = read(current)
check("unreadable previous segment invalidates only asks", pair(a) == (None, None) and a["reflex_fired"] == 1)
check("missing active segment invalidates asks", pair(read(folder / "absent")) == (None, None))

# Rotate between the path snapshot and opening the active segment.
def race(path, *args, **kw):
    if Path(path) == current and not shifted.exists():
        current.rename(shifted)
        write(current, [old, bad])
    return real_open(path, *args, **kw)


shifted = folder / "shifted"
with mock.patch.object(C, "open", race, create=True):
    a = read(current)
check("rotation during a read gives unknown instead of a mixed snapshot",
      shifted.exists() and pair(a) == (None, None) and a["reflex_fired"] == 1)
check("a stable reread after rotation is independent", pair(read(current)) == (0, 2))
write(previous, [old])
write(current, [bad, good, ask(NOW, True)])
check("restoring the input restores the original counts", read(current) == intact)
ledger = folder / "events"
call = dict(now=NOW, reflex_log=reflex, asks_log=current, ledger=str(ledger))
with mock.patch.object(C, "open", side_effect=AssertionError("unexpected read"), create=True):
    check("ordinary text makes no request", C.act("ordinary", **call) == (False, None, None))
handled, data, rec = C.act("COLLECTIVE", spine=lambda: {"kill_switch": True}, **call)
check("arm switch remains separate and neither rendering nor recording exposes source text",
      handled and "kill switch is on" in data and "fixture-private" not in data + ledger.read_text(encoding="utf-8")
      and json.loads(ledger.read_text(encoding="utf-8"))["you"] == intact)
# These two names refer to exactly the same bytes. A matching line in a
# *different* file was counted separately above.
alias = folder / "alias"
write(alias, [old, bad, good])
os.link(alias, folder / "alias.prev")
check("one physical segment at two paths is read once", pair(read(alias)) == (1, 1))


def append_during_read(path, *args, **kw):
    if Path(path) == previous:
        with current.open("a", encoding="utf-8") as f:
            f.write(json.dumps(good) + "\n")
    return real_open(path, *args, **kw)


with mock.patch.object(C, "open", append_during_read, create=True):
    a = read(current)
check("growth after the first segment closes invalidates that snapshot", pair(a) == (None, None))
check("the next stable reading includes the append exactly once", pair(read(current)) == (3, 1))
write(reflex, [{"t": NOW}])
a = read(current)
check("a short reflex history leaves sufficiently covered asks exact",
      "fired at least 1 time(s)" in say(a) and "answered 3 ask(s), 1 failed" in say(a))

# An out-of-order stale timestamp in a rotated segment does not prove
# that the overwritten portion predates this hour.
write(previous, [bad, old])
write(current, [good])
a = read(current)
check("a delayed stale row does not establish coverage of a rotated segment",
      pair(a) == (1, 1) and "at least 1 ask(s)" in say(a) and "at least 1 failed" in say(a))
write(previous, [old, bad])
a = read(current)
check("a retained start before the interval restores the same two rows as exact",
      pair(a) == (1, 1) and "answered 1 ask(s), 1 failed" in say(a))

print("\nTCO2: %d/%d passed" % (sum(tests), len(tests)))
sys.exit(0 if all(tests) else 1)
