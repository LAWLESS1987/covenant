#!/usr/bin/env python3
"""OB1 -- the daily board of what is switched off (A641, 2026-12-27). RUNS the real covenant_off_board on a folder of its own: no live file, no task, no message."""
import contextlib
import io
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
OPS = os.environ["COVENANT_OFF_BOARD_OPS"] = tempfile.mkdtemp(prefix="ob1_")
import covenant_off_board as B   # noqa: E402

results, sent = [], []


def check(name, ok, seen=""):
    results.append(bool(ok))
    print("%s  %s%s" % ("ok  " if ok else "FAIL", name, "" if ok else "   <- " + str(seen)[:400]))


def put(name, obj):
    os.makedirs(os.path.dirname(os.path.join(OPS, name)), exist_ok=True)
    with open(os.path.join(OPS, name), "w", encoding="utf-8") as fh:
        fh.write(obj if isinstance(obj, str) else json.dumps(obj))


T = {"CovenantGuard": True}


def day(d, tasks=lambda: dict(T), ok=True):
    sent.clear()
    return B.daily(tell=lambda text, why: sent.append(text) or ok, tasks=tasks, today="2027-01-%02d" % d)


GRANT = {"granted": True, "reads": True, "late": False, "max_per_day": 5, "_why": "x", "note": "words"}
put("x_grant.json", GRANT)
put("y_grant.example.json", {"granted": False})
put("quorum_policy.json", {"both_seats": True})
r = day(1)
check("OB1.1 the first look takes things as they are: nothing off, nothing to explain, no message", r == "0 off, 0 to explain" and not sent, (r, sent))
check("OB1.2 the same the next day", day(2) == "0 off, 0 to explain" and not sent, sent)
put("pause/earn", "held\n")
r = day(3)
check("OB1.3 a pause without who and why is flagged, and he is told once", "1 off, 1 to explain" in r and len(sent) == 1 and "pause:earn" in sent[0], (r, sent))
r = day(4)
check("OB1.4 ... it stays on the board, and is not told again", "1 off, 1 to explain" in r and not sent, (r, sent))
B.note("pause:earn", "Codex", "review", "yes, 16 December", tasks=lambda: dict(T))
r = day(5)
with open(os.path.join(OPS, "OFF_BOARD.md"), encoding="utf-8") as fh:
    last = fh.read().splitlines()[-1]
check("OB1.5 explained: no flag, and the line of the day says who, why and told", r == "1 off, 0 to explain" and "by Codex; review; told: yes, 16 December" in last, (r, last))
for i, (what, change) in enumerate([("a check switched off", {"reads": False}), ("a limit made smaller", {"max_per_day": 1}), ("a guard loosened", {"late": True}), ("a switch taken out", {"reads": None})]):
    g = dict(GRANT, **change)
    if change == {"reads": None}:
        del g["reads"]
    put("x_grant.json", g)
    r1, s1 = day(6), list(sent)
    r2 = day(7)
    put("x_grant.json", GRANT)
    r3 = day(8)
    check("OB1.6%s %s: flagged, told once, still flagged the next day, gone when it is put back" % ("abcd"[i], what),
          "1 to explain" in r1 and len(s1) == 1 and "1 to explain" in r2 and not sent and r3 == "1 off, 0 to explain", (r1, s1, r2, r3))
put("quorum_policy.json", {"both_seats": False})
day(9)
B.note("quorum_policy.json:both_seats", "Lawrence", "trial", "his word", until="2027-01-12", owner="Claude", tasks=lambda: dict(T))
r = day(10)
check("OB1.7 a judge switched off and explained: on the board as off, no flag", r == "2 off, 0 to explain", r)
r = day(13)
check("OB1.8 its end date passes: flagged with the name of who looks again, and it says that this is no yes", "2 off, 1 to explain" in r and "Claude looks again" in sent[0] and "not a yes" in sent[0], (r, sent))
put("quorum_policy.json", {"both_seats": True})
r = day(14)
check("OB1.9 switched on again: that is a change too, to be written down", "1 to explain" in r and "from False to True" in sent[0], (r, sent))
B.note("quorum_policy.json:both_seats", "Lawrence", "trial over", "his word", tasks=lambda: dict(T))
r = day(15)
with open(os.path.join(OPS, "off_notes.json"), encoding="utf-8") as fh:
    kept = json.load(fh)["quorum_policy.json:both_seats"]
check("OB1.10 ... explained: gone from the board, and the older note is kept", r == "1 off, 0 to explain" and kept["before"]["why"] == "trial", (r, kept))
r = day(16, tasks=lambda: {"CovenantGuard": False})
check("OB1.11 a scheduled task that was disabled is off and flagged", "2 off" in r and "task:CovenantGuard" in " ".join(sent), (r, sent))
r = day(17, tasks=lambda: {})
check("OB1.12 a scheduled task that is gone is flagged", "task:CovenantGuard went from True to absent" in r, r)
r = day(18, tasks=lambda: None)
check("OB1.13 tasks that cannot be read: said, and not taken for a change", "scheduled tasks could not be read" in r and "went from" not in r, r)
check("OB1.14 ... and readable again they are compared with the last known state", day(19) == "1 off, 0 to explain", "")
put("x_grant.json", "{half")
r = day(20)
check("OB1.15 a grant that cannot be read: said, and he is told", "x_grant.json could not be read" in r and len(sent) == 1, (r, sent))
put("x_grant.json", dict(GRANT, reads=False))
r = day(21, ok=False)
check("OB1.16 a message that did not go out is not counted as told", "not told" in r and len(sent) == 1, (r, sent))
day(22)
check("OB1.17 ... and goes out the next day", len(sent) == 1, sent)
put("x_grant.json", dict(GRANT, new_on=True, new_off=False))
r = day(23)
check("OB1.18 a new switch that is on is no news; a new one that is off is", "new_off went from absent to False" in r and "new_on" not in r, r)
B.note("job:lessons", "Claude", "private rows", "a note, not in words", since="2026-12-24", tasks=lambda: dict(T))
r = day(23)
with open(os.path.join(OPS, "OFF_BOARD.md"), encoding="utf-8") as fh:
    last = fh.read().splitlines()[-1]
check("OB1.25 something the board cannot see itself can be noted, with its date, and stands on it", "job:lessons is off since 2026-12-24; by Claude" in last and "job:lessons" not in r, (r, last))
put("x_grant.json", dict(GRANT, late=0))
r = day(23)
check("OB1.23 False that became 0 is a change of what stands there", "late went from False to 0" in r, r)
put("x_grant.json", dict(GRANT, reads=False))
put("off_notes.json", {"x_grant.json:reads": {"value": False, "off": True, "who": "somebody", "why": "a reason", "told": ""}})
r = day(23)
check("OB1.24 a note that does not say whether he was told explains nothing", "reads went from True to False" in r, r)
put("x_grant.json", GRANT)
put("off_notes.json", "[]")
r = day(24)
check("OB1.19 damaged notes: NOT READ, never 'nothing is off'", r.startswith("NOT READ"), r)
put("off_notes.json", {})
os.makedirs(os.path.join(OPS, "pause"), exist_ok=True)
with contextlib.redirect_stdout(io.StringIO()) as out:
    B._tasks, real = (lambda: dict(T)), B._tasks
    B.board.__defaults__ = (B._tasks, None)
    rc = B.main([])
check("OB1.20 the command shows the board and ends with 1 while something is unexplained", rc == 1 and "pause:earn" in out.getvalue(), out.getvalue())
try:
    B.note("pause:earn", "a", "b", "c", until="2027-02-01", tasks=lambda: {})
    ok = False
except ValueError:
    ok = True
check("OB1.21 an end date without somebody who looks again is refused", ok)
with open(os.path.join(HERE, "covenant_daily.py"), encoding="utf-8") as fh:
    src = fh.read()
check("OB1.22 (text check) the daily cycle asks the board", 'off_board_line(tell)' in src)
print("OB1: %d/%d passed" % (sum(results), len(results)))
sys.exit(0 if all(results) else 1)
