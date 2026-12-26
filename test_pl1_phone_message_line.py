#!/usr/bin/env python3
"""test_pl1_phone_message_line.py -- PL1 (A594, 2026-12-24): the laptop's side of the phone message line.

The line kept only its newest 2,000 delivery marks, so every older message became unseen again; one answer had no
bound, grew to 13,355 messages and 3.4 MB, and from 2026-12-16 the phone took none of them. Pinned here, on temporary
files with made-up messages:

  PL1a  2,500 messages shown, 2,500 marks, nothing comes back; red with the old 2,000 line put back
  PL1b  one answer is bounded in number and in bytes, and a message over the byte bound still goes, alone
  PL1c  what needs him is taken first, then the newest; everything still gets through over repeated check-ins
  PL1d  an old backlog is ONE summary with counts, once, also after a restart; covered is not seen; no row is changed
  PL1e  a crash between writing and marking; a torn line; a damaged or unreadable delivery record
  PL1f  two check-ins at once, in threads and in two processes
  PL1g  ordinary messages go about every two hours, a question at once
  PL1i  a sender's own last message is not put on the line again within a day; a question always is; the phone is told
        the kind (2026-12-24)
  PL1h  the desk: what a summary stands in for is not stuck, and more than 2,000 stuck messages are not new each time

The phone here (class Phone) does what NodeService.java does at covenant-phone fc0b887: it keeps the ids it showed,
looks at the last 200 only, raises one notification for more than five new messages, and sends those 200 back.
"""
import collections
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import time

TMP = tempfile.mkdtemp(prefix="pl1_")
os.environ["COVENANT_CONTACT_OUTBOX"] = os.path.join(TMP, "default_outbox.jsonl")
os.environ["COVENANT_CONTACT_STATE"] = os.path.join(TMP, "default_state.json")
os.environ["COVENANT_CONTACT_REFUSED"] = os.path.join(TMP, "default_refused.jsonl")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import covenant_contact as CT   # noqa: E402
import covenant_desk as DESK    # noqa: E402

NOW = 1_800_000_000.0
HOUR, DAY = 3600.0, 86400.0
FAILURES, PASSED = [], [0]


def check(label, ok, detail=""):
    print("  %-74s %s%s" % (label, "OK" if ok else "*** FAIL ***", ("  " + str(detail)[:300]) if detail and not ok else ""))
    if ok:
        PASSED[0] += 1
    else:
        FAILURES.append(label)


def place():
    d = tempfile.mkdtemp(prefix="line_", dir=TMP)
    return os.path.join(d, "outbox.jsonl"), os.path.join(d, "state.json")


def row(n, age_s, kind="message", actor="x", text=None):
    return {"id": "%s%08d" % (kind[0], n), "t": "", "at": NOW - age_s, "actor": actor, "why": "test",
            "text": text or "made-up message %d" % n, "kind": kind}


def write(path, rows):
    with io.open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("".join(json.dumps(r) + "\n" for r in rows))


def raw(path):
    with open(path, "rb") as fh:
        return fh.read()


class Phone:
    def __init__(self, module=CT):
        self.ids, self.got, self.bells, self.answers, self.ct = [], [], 0, [], module

    def checkin(self, ob, st, now, lose_answer=False):
        out = self.ct.checkin_fields({"contact_seen": self.ids[-200:]}, state_path=st, outbox=ob, now=now)
        msgs = out.get("messages") or []
        self.answers.append((len(msgs), len(json.dumps(msgs))))
        if lose_answer:
            return msgs
        last = set(self.ids[-200:])
        fresh = [m for m in msgs if m["id"] not in last]
        self.bells += 1 if len(fresh) > 5 else len(fresh)
        self.ids += [m["id"] for m in fresh]
        self.got += fresh
        return msgs


def with_source(change, name):
    """covenant_contact with one thing changed: the broken twin a check has to catch."""
    with io.open(os.path.join(HERE, "covenant_contact.py"), encoding="utf-8") as fh:
        src = fh.read()
    broken = change(src)
    assert broken != src, "the line this test breaks is no longer in the file: " + name
    p = os.path.join(TMP, name + ".py")
    with io.open(p, "w", encoding="utf-8") as fh:
        fh.write(broken)
    spec = importlib.util.spec_from_file_location(name, p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def left_after_2500(module):
    ob, st = place()
    write(ob, [row(i, HOUR) for i in range(2500)])
    ids = [r["id"] for r in module._rows(ob)]
    for k in range(0, 2500, 200):
        module.mark_seen(ids[k:k + 200], st, now=NOW + k, outbox=ob)
    return len(module.waiting(module._rows(ob), module._state(st))), len(module._state(st)["seen"])


def pl1a():
    print("PL1a -- a mark lasts as long as its message")
    check("PL1a 2,500 shown: 2,500 marks kept and 0 waiting", left_after_2500(CT) == (0, 2500), left_after_2500(CT))
    old = with_source(lambda s: s.replace('    st["seen"] = seen\n    return new',
                                          '    if len(seen) > 2000:\n'
                                          '        seen = dict(sorted(seen.items(), key=lambda kv: kv[1])[-2000:])\n'
                                          '    st["seen"] = seen\n    return new'), "ct_old_2000")
    check("PL1a with the old 2,000 line put back, 500 come back (this check can fail)", left_after_2500(old) == (500, 2000),
          left_after_2500(old))
    ob, st = place()
    write(ob, [row(0, HOUR)])
    CT.mark_seen(["m00000000"], st, now=NOW - DAY, outbox=ob)
    CT.mark_seen(["stray%05d" % i for i in range(CT.KEEP_STRAY_MARKS + 50)], st, now=NOW, outbox=ob)
    seen = CT._state(st)["seen"]
    check("PL1a ids no message has are bounded, and they never push out a real mark, the oldest of all",
          len(seen) == CT.KEEP_STRAY_MARKS + 1 and "m00000000" in seen, len(seen))


def pl1b():
    print("PL1b -- one answer is bounded")
    ob, st = place()
    write(ob, [row(i, HOUR) for i in range(3000)])
    p = CT.pending(ob, st)
    check("PL1b at most 200 messages, which is what the phone can confirm", len(p) == CT.MAX_PENDING == 200, len(p))
    ob, st = place()
    write(ob, [row(i, HOUR, text="\u00e9" * 1000) for i in range(100)])
    p = CT.pending(ob, st)
    check("PL1b at most ANSWER_BYTES as sent, counted after escaping", 1 < len(p) < 100 and len(json.dumps(p)) <= CT.ANSWER_BYTES,
          (len(p), len(json.dumps(p))))
    ob, st = place()
    big = row(0, 3 * HOUR, text="b" * (CT.ANSWER_BYTES + 10))
    write(ob, [row(9, 4 * HOUR), big] + [row(i, HOUR) for i in range(10, 40)])
    ph, t = Phone(), NOW
    for _ in range(6):
        ph.checkin(ob, st, t)
        t += CT.HOLD_S + 600
    alone = [a for a in ph.answers if a[1] > CT.ANSWER_BYTES]
    check("PL1b a message larger than the bound is not lost: it goes whole, alone in its answer",
          any(m["text"] == big["text"] for m in ph.got) and [a[0] for a in alone] == [1] and len(ph.got) == 32, ph.answers)


def pl1c():
    print("PL1c -- the order, and nothing starves")
    ob, st = place()
    rows = [row(i, 20 * HOUR - i) for i in range(400)]
    rows.insert(50, row(1, 19 * HOUR, "question"))
    rows.insert(300, row(2, 18 * HOUR, "approval"))
    write(ob, rows)
    p = [m["id"] for m in CT.pending(ob, st)]
    check("PL1c a question and an approval are taken although 100 and more newer messages wait", {"q00000001", "a00000002"} <= set(p), p[-3:])
    check("PL1c the rest are the newest, with one place for the oldest",
          set(p) - {"q00000001", "a00000002"} == {"m00000000"} | {"m%08d" % i for i in range(203, 400)}, sorted(p)[:4])
    check("PL1c inside the answer: oldest first and what needs him LAST (the app speaks the last, and opens on the last three)",
          p[-2:] == ["q00000001", "a00000002"] and p[:-2] == sorted(p[:-2]), p[:2] + p[-3:])
    many = place()
    write(many[0], [row(i, HOUR, "question") for i in range(250)] + [row(i, HOUR) for i in range(50)])
    p = CT.pending(*many)
    check("PL1c with more questions than one answer holds, the newest 200 questions go", [m["id"] for m in p] == ["q%08d" % i for i in range(50, 250)])

    ob, st = place()
    everything = [row(i, HOUR) for i in range(900)] + [row(i, HOUR, "question") for i in range(5)]
    write(ob, everything)
    ph, t, n = Phone(), NOW, 0
    while len(ph.got) < len(everything) and n < 200:
        ph.checkin(ob, st, t, lose_answer=n % 5 == 3)             # and every fifth answer never arrives
        t, n = t + 600, n + 1
    ids = [m["id"] for m in ph.got]
    check("PL1c 905 fresh messages all get through over repeated check-ins, each once, though every fifth answer is lost",
          sorted(ids) == sorted(r["id"] for r in everything), (len(ids), len(set(ids)), n))

    ob, st = place()                                              # new ones keep arriving faster than one batch carries
    rows = [row(i, HOUR) for i in range(300)]
    ph, t, n = Phone(), NOW, 300
    for _ in range(40):
        write(ob, [r for r in CT._rows(ob) if r["kind"] == "summary"] + rows) if rows else None
        ph.checkin(ob, st, t)
        t += CT.HOLD_S + 600
        fresh = [dict(row(n + k, 0), at=t) for k in range(230)]
        rows, n = rows + fresh, n + 230
    done = set(m["id"] for m in ph.got) | set(CT.covered(CT._rows(ob)))
    late = [r["id"] for r in rows if t - r["at"] > 2 * DAY and r["id"] not in done]
    check("PL1c under a flood larger than the line carries, nothing older than two days is still untold", not late and n > 9000, len(late))


def backlog():
    old = [row(i, 30 * DAY - i, actor="earn") for i in range(9000)] + [row(i, 20 * DAY - i, actor="watchdog") for i in range(9000, 11000)]
    old += [row(i, 25 * DAY, "question", "tetsu") for i in range(100)]
    new = [row(i, 5 * HOUR - i, actor="free") for i in range(20000, 20060)] + [row(i, 4 * DAY, "question", "tetsu") for i in (900, 901)]
    return old, new


def pl1d():
    print("PL1d -- the old backlog is one message")
    old, new = backlog()
    ob, st = place()
    write(ob, old + new)
    before = raw(ob)
    ph = Phone()
    msgs = ph.checkin(ob, st, NOW)
    s = [m for m in msgs if m["actor"] == "contact"]
    check("PL1d first answer: the summary, the 60 of today and the 2 open questions", len(msgs) == 63 and len(s) == 1, len(msgs))
    check("PL1d the summary counts what it covers: 11,100, by sender, and how many were questions",
          s and all(x in s[0]["text"] for x in ("11,100 messages", "earn 9,000", "watchdog 2,000", "tetsu 100", "100 of them asked you")), s)
    check("PL1d it says that none is marked as read", s and "None is marked as read" in s[0]["text"])
    check("PL1d the whole answer is one notification on his phone", ph.bells == 1, ph.bells)
    check("PL1d the ids it covers are not sent to the phone", s and "covers" not in s[0], s)
    after = raw(ob)
    check("PL1d nothing deleted: every old byte of the outbox is still there, one row added", after.startswith(before) and after.count(b"\n") == before.count(b"\n") + 1)
    rows = CT._rows(ob)
    check("PL1d covered is not seen: the record marks no covered message as seen",
          len(CT.covered(rows)) == 11100 and not set(CT.covered(rows)) & set(CT._state(st).get("seen") or {}))
    code = ("import sys, json; sys.path.insert(0, %r); import covenant_contact as C; "
            "print(json.dumps(C.checkin_fields({'contact_seen': json.loads(sys.argv[1])}, state_path=%r, outbox=%r, now=%r)))")
    seen_ids = ph.ids[-200:]
    for k in range(1, 4):                                         # a new process each time: the PC restarted
        got = subprocess.run([sys.executable, "-B", "-c", code % (HERE, st, ob, NOW + k * 3 * HOUR), json.dumps(seen_ids)],
                             capture_output=True, text=True, encoding="utf-8", timeout=120)
        last = json.loads(got.stdout.strip().splitlines()[-1]) if got.returncode == 0 else got.stderr
    check("PL1d after restarts and more check-ins it is not sent again, and no second one is written",
          last == {} and raw(ob) == after, last)
    check("PL1d the summary itself is marked shown", s and s[0]["id"] in CT._state(st)["seen"])
    ph2, ob2, st2 = Phone(), *place()
    write(ob2, old + new)
    for k in range(5):                                            # the phone answers but confirms nothing (12-16 to 12-24)
        ph2.checkin(ob2, st2, NOW + k * DAY, lose_answer=True)
        write(ob2, CT._rows(ob2) + [dict(row(50000 + 300 * k + i, 0), at=NOW + k * DAY) for i in range(300)])   # and 300 more a day
    check("PL1d while a summary is unconfirmed no other is written, however long that takes",
          sum(r["kind"] == "summary" for r in CT._rows(ob2)) == 1 and max(a[0] for a in ph2.answers) <= 200, ph2.answers)
    ob3, st3 = place()
    write(ob3, old[:150])
    check("PL1d old messages that fit in one answer are sent whole, not summarised",
          len(Phone().checkin(ob3, st3, NOW)) == 150 and not CT.covered(CT._rows(ob3)))
    check("PL1d nobody else can write a summary row", CT.say("x", "y", "z", outbox=ob3, kind="summary")["kind"] == "message")


def pl1e():
    print("PL1e -- cut short")
    old, new = backlog()
    ob, st = place()
    write(ob, old + new)
    keep = CT._choose
    calls = []

    def dies(*a, **k):                                            # the second choice is the answer itself: written, not yet sent
        calls.append(1)
        if len(calls) == 2:
            raise KeyboardInterrupt
        return keep(*a, **k)
    CT._choose = dies
    try:
        Phone().checkin(ob, st, NOW)
        died = False
    except KeyboardInterrupt:
        died = True
    finally:
        CT._choose = keep
    ph = Phone()
    msgs = ph.checkin(ob, st, NOW + 600)
    check("PL1e the process dies after the summary is written and before the answer: the next check-in sends that same one",
          died and sum(r["kind"] == "summary" for r in CT._rows(ob)) == 1 and sum(m["actor"] == "contact" for m in msgs) == 1)
    real = CT._write_state
    CT._write_state = lambda *a, **k: (_ for _ in ()).throw(OSError(28, "No space left on device"))
    try:
        again = ph.checkin(ob, st, NOW + 1200)
    finally:
        CT._write_state = real
    check("PL1e a mark that cannot be saved (a full disk) does not stop the check-in", isinstance(again, list))
    ph.checkin(ob, st, NOW + 1800)
    check("PL1e ...and the phone's next check-in saves it; nothing reached the phone twice",
          len(CT._state(st)["seen"]) == 63 and len(ph.got) == len({m["id"] for m in ph.got}) == 63, len(ph.got))

    ob, st = place()
    write(ob, [row(1, HOUR)])
    with open(ob, "ab") as fh:
        fh.write(b'{"id": "torn", "te')                           # a writer died in the middle of a line
    CT.say("the next message", "test", "x", outbox=ob)
    check("PL1e the message after a torn line is not lost in it", [r["text"] for r in CT._rows(ob)][-1] == "the next message")
    with open(ob, "ab") as fh:
        fh.write(b'\xff\xfe broken\n')
    CT.say("and the one after", "test", "x", outbox=ob)
    check("PL1e one damaged row does not hide the others", len(CT._rows(ob)) == 3, len(CT._rows(ob)))

    with io.open(st, "w", encoding="utf-8") as fh:
        fh.write('{"seen": {"m00000001": 1')
    CT.mark_seen(["m00000001"], st, now=NOW, outbox=ob)
    kept = [f for f in os.listdir(os.path.dirname(st)) if ".unreadable-" in f]
    check("PL1e a damaged delivery record is set aside, kept, and a new one starts", len(kept) == 1 and CT._state(st)["seen"] == {"m00000001": NOW}, kept)
    ob, st = place()
    write(ob, [row(1, HOUR)])
    os.mkdir(st)                                                  # a record that is there and cannot be opened
    try:
        CT.checkin_fields({"contact_seen": []}, state_path=st, outbox=ob, now=NOW)
        raised = False
    except OSError:
        raised = True
    check("PL1e a record that cannot be opened is never taken for an empty one", raised and os.path.isdir(st))


def pl1f():
    print("PL1f -- two at once")
    old, new = backlog()
    ob, st = place()
    write(ob, old + new)
    out, errs = [], []

    def one(k):
        try:
            out.append(CT.checkin_fields({"contact_seen": ["extra%02d-%02d" % (k, i) for i in range(20)]}, state_path=st, outbox=ob, now=NOW))
        except Exception as e:                                    # noqa: BLE001
            errs.append(repr(e))
    ts = [threading.Thread(target=one, args=(k,)) for k in range(6)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    check("PL1f six check-ins at once: one summary", not errs and sum(r["kind"] == "summary" for r in CT._rows(ob)) == 1, errs)
    check("PL1f ...and no mark is lost (120 of 120)", len(CT._state(st).get("seen") or {}) == 120, len(CT._state(st).get("seen") or {}))
    check("PL1f ...and every one of them got the same bounded answer", len(out) == 6 and {len(o["messages"]) for o in out} == {63})
    ob, st = place()
    write(ob, old + new)
    code = ("import sys; sys.path.insert(0, %r); import covenant_contact as C\n"
            "for i in range(15):\n"
            "    C.checkin_fields({'contact_seen': ['%%s-%%d' %% (sys.argv[1], i)]}, state_path=%r, outbox=%r, now=%r)\n"
            "    C.say('from process %%s, %%d' %% (sys.argv[1], i), 'test', 'p', outbox=%r)\n" % (HERE, st, ob, NOW, ob))
    ps = [subprocess.Popen([sys.executable, "-B", "-c", code, n]) for n in ("a", "b")]
    rc = [p.wait(timeout=300) for p in ps]
    rows = CT._rows(ob)
    check("PL1f two processes: one summary, 30 marks, and all 30 messages they wrote, each row whole",
          rc == [0, 0] and sum(r["kind"] == "summary" for r in rows) == 1 and len(CT._state(st)["seen"]) == 30
          and sum(r["actor"] == "p" for r in rows) == 30 and raw(ob).count(b"\n") == len(rows), (rc, len(CT._state(st).get("seen") or {})))


def pl1g():
    print("PL1g -- about every two hours; what needs him at once")
    ob, st = place()
    ph, arrivals = Phone(), collections.Counter()
    rows, n, t = [], 0, NOW
    for k in range(144):                                          # one day of check-ins, an ordinary message before each
        rows.append(dict(row(n, 0), at=t))
        n += 1
        if k == 50:
            rows.append(dict(row(1, 0, "question"), at=t))
        write(ob, rows)
        got = ph.checkin(ob, st, t)
        if got:
            arrivals[k] = len(got)
        t += 600
    gaps = [b - a for a, b in zip([k for k in arrivals if k != 50], [k for k in arrivals if k != 50][1:])]
    check("PL1g 144 ordinary messages in a day arrive in 12 batches, not 144 times", len(gaps) == 11 and set(gaps) == {12}, (len(gaps), gaps))
    check("PL1g the question went with its own check-in", arrivals[50] == 1 and ph.bells <= 13, (arrivals[50], ph.bells))
    seen = CT._state(st)["seen"]
    check("PL1g a clock set back does not hold the line shut", not CT._on_hold(CT._rows(ob), {"seen": seen}, NOW - DAY))


def pl1h():
    print("PL1h -- the desk")
    old, new = backlog()
    ob, st = place()
    d = os.path.dirname(ob)
    kw = dict(outbox=ob, state_path=st, desk_file=os.path.join(d, "FOR_YOU.txt"), desk_state=os.path.join(d, "desk.json"), open_fn=lambda p: None)
    write(ob, old)
    a, b = DESK.notice(now=NOW, **kw), DESK.notice(now=NOW + 600, **kw)
    check("PL1h 11,100 stuck messages are new once, not at every look", a["new"] == 11100 and b["new"] == 0 and not b["written"], (a, b))
    Phone().checkin(ob, st, NOW + 1200)
    c = DESK.notice(now=NOW + 1200 + HOUR, **kw)
    check("PL1h once a summary covers them, only the summary is waiting", c["stuck"] == 1 and c["new"] == 1, c)


def pl1i():
    print("PL1i -- the same words once a day")
    ob, st = place()
    refused = "earn: the gate REFUSED every offer; the server did not start."
    ids = {CT.say(refused, "earn: the offers were refused", "earn", outbox=ob)["id"] for _ in range(500)}
    check("PL1i one sender saying one thing 500 times is one row, and every call gets that row", len(CT._rows(ob)) == 1 and len(ids) == 1,
          (len(CT._rows(ob)), len(ids)))
    write(ob, [dict(r, at=round(time.time() + 0.6, 1)) for r in CT._rows(ob)])
    CT.say(refused, "earn: the offers were refused", "earn", outbox=ob)
    check("PL1i a time that was rounded up is still the same moment", len(CT._rows(ob)) == 1, len(CT._rows(ob)))
    CT.say("another sender", "test", "watchdog", outbox=ob)
    CT.say(refused, "earn: the offers were refused", "earn", outbox=ob)
    check("PL1i another sender in between does not make it news", len(CT._rows(ob)) == 2, len(CT._rows(ob)))
    for text in ("ALERT started: highway: x", "CLEARED: highway: x", "ALERT started: highway: x"):
        CT.say(text, "watchdog alert (A367)", "watchdog", outbox=ob)
    check("PL1i a thing that ended and came back is told again", [r["text"][:5] for r in CT._rows(ob)][-3:] == ["ALERT", "CLEAR", "ALERT"],
          [r["text"] for r in CT._rows(ob)][-3:])
    rows = CT._rows(ob)
    write(ob, [dict(r, at=r["at"] - 25 * HOUR) for r in rows])
    CT.say(refused, "earn: the offers were refused", "earn", outbox=ob)
    check("PL1i the next day it is said again", len(CT._rows(ob)) == len(rows) + 1, (len(rows), len(CT._rows(ob))))
    write(ob, [dict(r, at=r["at"] - 23.5 * HOUR) for r in CT._rows(ob)])
    CT.say(refused, "earn: the offers were refused", "earn", outbox=ob)
    check("PL1i a daily message that comes half an hour early is said too", len(CT._rows(ob)) == len(rows) + 2, (len(rows), len(CT._rows(ob))))
    n = len(CT._rows(ob))
    for _ in range(3):
        CT.say("May this be merged?", "a decision", "tetsu", outbox=ob, kind="approval")
    check("PL1i what needs him is put every time", len(CT._rows(ob)) == n + 3, len(CT._rows(ob)) - n)
    kinds = {m["text"][:3]: m.get("kind") for m in CT.pending(ob, st)}
    check("PL1i the phone is told which of them needs him", kinds["May"] == "approval" and kinds["ALE"] == "message", kinds)


def main():
    for part in (pl1a, pl1b, pl1c, pl1d, pl1e, pl1f, pl1g, pl1h, pl1i):
        part()
    total = PASSED[0] + len(FAILURES)
    print("\nPL1: %d/%d passed" % (PASSED[0], total))
    if FAILURES:
        print("FAILED: " + "; ".join(FAILURES))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
