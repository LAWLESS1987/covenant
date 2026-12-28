#!/usr/bin/env python3
"""TCO2. Exercise the hourly counter on synthetic local segments with no calls to a model."""
from datetime import datetime, timezone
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
check("one physical segment at two paths is counted once", pair(read(alias)) == (1, 1))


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


# Two adjacent rolling readings include the same endpoint. Deliberately
# alias the paths after the first readings to isolate that separate risk.
ten = int(datetime(2026, 12, 28, 10, tzinfo=timezone.utc).timestamp())
eleven, noon = ten + 3600, ten + 7200
clock = folder / "clock"


def at(when):
    return C.his_activity(now=when, reflex_log=reflex, asks_log=clock)


# The rolling query includes the upper endpoint. A half-open reporting
# bucket over the same hour has one fewer event in this example.
one = int(datetime(2026, 12, 28, 1, tzinfo=timezone.utc).timestamp())
two = one + 3600
moments = [one, two, two + 5]
write(clock, [ask(one - 1, True)] + [ask(t, True) for t in moments])
rolling = at(two)
half_open = sum(one <= t < two for t in moments)
check("01:00:00, 02:00:00 and 02:00:05 UTC as of 02:00 give two rolling versus one half-open",
      pair(rolling) == (2, 0) and half_open == 1)

write(clock, [ask(ten, True)])
quiet = at(noon)
check("10:00 UTC in the only segment establishes an exact quiet 11:00 through 12:00",
      pair(quiet) == (0, 0) and "asks_failed" not in quiet.get("partial", ()))
write(clock, [ask(ten - 1, False), ask(ten, True), ask(eleven - 1, True), ask(eleven, False)])
first, second = at(eleven), at(noon)
check("10:00, 10:59:59, 11:00 UTC count in the first hour and 11:00 also counts in the next",
      pair(first) == (2, 1) and pair(second) == (0, 1))
check("the readout warns against summing adjacent hours",
      "both endpoints" in say(first) and "do not add adjacent" in say(first))
os.link(clock, folder / "clock.prev")
first, second = at(eleven), at(noon)
check("active and prior aliases count the shared endpoint once per reading and mark coverage partial",
      pair(first) == (2, 1) and pair(second) == (None, 1) and "at least 1 failed" in say(first)
      and "at least 1 failed" in say(second))

write(reflex, [{"t": START - 1}, {"t": NOW}])
write(solo, [old, good])
with solo.open("ab") as out:
    out.write(b'{"at": 1800000000, "ok": fal')
a = read(solo)
check("a torn final record keeps the positive lower bound and prevents an exact zero",
      pair(a) == (1, None) and "at least 1 ask(s)" in say(a))
write(solo, [old, good, ask("2026-13-99T25:00:00Z", False)])
a = read(solo)
check("a malformed final timestamp prevents an exact zero", pair(a) == (1, None) and "at least 1 ask(s)" in say(a))


def slow_previous(path, *args, **kw):
    f = real_open(path, *args, **kw)
    if Path(path) == previous:
        f.readline = mock.Mock(side_effect=TimeoutError())
    return f


with mock.patch.object(C, "open", slow_previous, create=True):
    a = read(current)
check("timeout while reading the previous segment affects only asks",
      pair(a) == (None, None) and a["reflex_fired"] == 1)

# Rotate the last failure into .prev while the two segments are being read.
write(previous, [old])
write(current, [old, bad])
retired = folder / "older"


def rotate(path, *args, **kw):
    if Path(path) == previous and not retired.exists():
        previous.rename(retired)
        current.rename(previous)
        write(current, [good])
    return real_open(path, *args, **kw)


with mock.patch.object(C, "open", rotate, create=True):
    a = read(current)
check("real rotation between segments invalidates the mixed read",
      retired.exists() and pair(a) == (None, None) and a["reflex_fired"] == 1)
a = read(current)
check("stable reread counts the last old and first active records once",
      pair(a) == (1, 1) and "partial" not in a)

# Same bytes on both sides of rotation represent separate physical events.
# A later row whose clock is a minute behind still belongs to the window.
write(previous, [old])
write(current, [old, good])
retired_skew = folder / "older-skew"


def skewed_rotate(path, *args, **kw):
    if Path(path) == previous and not retired_skew.exists():
        previous.rename(retired_skew)
        current.rename(previous)
        write(current, [good, ask(NOW - 61, False)])
    return real_open(path, *args, **kw)


with mock.patch.object(C, "open", skewed_rotate, create=True):
    a = read(current)
check("a rollover with matching records and one minute of skew invalidates the mixed read",
      retired_skew.exists() and pair(a) == (None, None) and a["reflex_fired"] == 1)
a = read(current)
check("stable rollover counts both identical records and the skewed failure",
      pair(a) == (2, 1) and "partial" not in a)

# Same path, file identity, length and mtime, different outcomes for 200
# records. The delayed stale timestamp in .prev is no guarantee of coverage.
write(previous, [bad, old])
line = (json.dumps(good) + "\n").encode("utf-8")
initial = line.replace(b"true", b"true ") * 200
changed = line.replace(b"true", b"false") * 200
current.write_bytes(initial)
prior = current.stat()


def rewrite(path, *args, **kw):
    if Path(path) == previous and current.read_bytes() == initial:
        current.write_bytes(changed)
        os.utime(current, ns=(prior.st_atime_ns, prior.st_mtime_ns))
    return real_open(path, *args, **kw)


with mock.patch.object(C, "open", rewrite, create=True):
    a = read(current)
check("200 rewritten lines with matching identity, size and restored mtime invalidate only asks",
      current.read_bytes() == changed != initial and C._stamp(current.stat()) == C._stamp(prior)
      and pair(a) == (None, None) and a["reflex_fired"] == 1 and "failures unknown" in say(a))
a = read(current)
check("stable rewritten outcomes count, but delayed prior row still leaves the start uncertain",
      pair(a) == (None, 201) and "at least 201 failed" in say(a))

print("\nTCO2: %d/%d passed" % (sum(tests), len(tests)))
sys.exit(0 if all(tests) else 1)
