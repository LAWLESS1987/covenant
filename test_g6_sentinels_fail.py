#!/usr/bin/env python3
"""
test_g6_sentinels_fail.py -- G6 (2026-09-16): can the sentinels ALERT?

WHY. `test_sentinels.py` is twenty-seven lines that run `covenant_sentinels.py`
and check it exits clean. That proves the program runs; it proves nothing about
the only property that matters, which is whether a sentinel can be made to
refuse. A tamper-detector nobody has ever watched detect tampering is a
reassuring log line.

So each sentinel is driven BOTH WAYS against a temp tree: a state it must pass,
and the specific damage it exists to catch. Nothing real is touched --
covenant_sentinels.HERE, STATE_DIR and LOGDIR are all pointed at a temp
directory for the duration, and the anchors are handed in as a dict rather than
read from ops/RECORD_ANCHORS.json.

WHAT IS DRIVEN
  G6.1  RecordSentinel: unchanged document passes.
  G6.2  ...a document whose correction markers were REMOVED alerts. That is the
        sentinel's stated rule -- markers going down means the record of being
        wrong is being erased.
  G6.3  ...a document that is gone entirely does not pass.
  G6.4  MemorySentinel: a ledger that grew passes.
  G6.5  ...a ledger that SHRANK alerts.
  G6.6  ...a ledger that vanished alerts.
  G6.7  NodeWatchdogSentinel is observed only, and this suite says so: it reads
        a live watchdog log, and a faked one measures the fake.
  G6.8  the real anchors, state directory and log directory are untouched.

    python test_g6_sentinels_fail.py
"""
from __future__ import annotations

import io
import json
import os
import sys
import tempfile

import covenant_sentinels as S

HERE = os.path.dirname(os.path.abspath(__file__)) or "."
results = []


def check(label, ok, detail=""):
    results.append((label, bool(ok)))
    print(f"  [{'PASS' if ok else 'FAIL'}] {label}" + (f"  -- {detail}" if detail else ""))


def write(root, rel, text):
    p = os.path.join(root, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    return p


def main():
    real = (S.HERE, S.STATE_DIR, S.LOGDIR)
    tmp = tempfile.mkdtemp(prefix="g6_")
    # A document with three correction markers, and the same document with one
    # of them cut out. The marker is whatever MARKER matches in the real code;
    # it is taken from the module rather than guessed at here.
    # THE FIXTURE MUST PROVE ITSELF BEFORE IT PROVES ANYTHING ELSE. My first
    # two tries guessed the marker text ("CORRECTION"), MARKER never matched
    # it, both documents scored zero markers, and G6.2 failed with "1 changed,
    # 0 alerts" -- the sentinel was right and the fixture was empty. MARKER is
    # `^[*_]{1,2}\(?(?:Corrected|Added|Superseded|Retracted)\b`, so the lines
    # below are written to satisfy it, and the counts are asserted with the
    # module's own regex before either document is handed to the sentinel.
    full = "\n".join(["a line", "**Corrected 2026-09-01.** one", "b line",
                      "**Retracted.** two", "c line", "*Superseded* three"])
    cut = "\n".join(["a line", "**Corrected 2026-09-01.** one", "b line", "c line"])
    n_full, n_cut = len(S.MARKER.findall(full)), len(S.MARKER.findall(cut))
    check("G6.0 the fixture itself carries markers the module recognises, and cutting removes some",
          n_full == 3 and n_cut == 1, "full=%d cut=%d" % (n_full, n_cut))

    try:
        S.HERE = tmp
        S.STATE_DIR = os.path.join(tmp, "state")
        S.LOGDIR = os.path.join(tmp, "logs")

        rel = "docs/THING.md"
        write(tmp, rel, full)
        rs = S.RecordSentinel(documents=[rel])
        # THE ANCHOR COMES FROM THE SENTINEL'S OWN measure(), not from a shape
        # I guessed. My first version invented {"sha256","markers","lines"} by
        # reading the source with my eyes, and G6.1 failed -- an unchanged
        # document alerted, because a hand-built anchor is a different object
        # from the one the code writes. Ask the code for its own baseline.
        anchors = {"documents": {rel: rs.measure(rel)}}

        rep = rs.check(anchors)
        check("G6.1 an unchanged document passes", rep.ok, rep.summary[:90])

        write(tmp, rel, cut)
        rep = rs.check(anchors)
        check("G6.2 a document with a correction marker REMOVED alerts",
              not rep.ok and rep.alerts, "%s | %s" % (rep.summary[:60], str(rep.alerts)[:80]))

        os.unlink(os.path.join(tmp, rel))
        rep = rs.check(anchors)
        check("G6.3 a document that is gone does not pass", not rep.ok,
              "%s | %s" % (rep.summary[:60], str(rep.alerts)[:70]))

        # ---- the memory sentinel: a ledger may grow, never shrink
        led = "ops/led.jsonl"
        # LONGER THAN PREFIX_LINES on purpose. The memory sentinel anchors the
        # HEAD of a ledger -- its first 200 lines -- and alerts when that head
        # changes, which is right: an append-only file's history must not be
        # rewritten. My first fixture was 20 lines, so growing it to 30 rewrote
        # the head and the sentinel correctly complained. The fixture was
        # testing rewriting while calling itself growth.
        n0 = S.PREFIX_LINES + 50
        write(tmp, led, "\n".join('{"i": %d}' % i for i in range(n0)) + "\n")
        ms = S.MemorySentinel(ledgers=[led])
        rep = ms.check({})                                   # first sighting
        rep = ms.check({})                                   # now it has a baseline
        check("G6.4 a ledger that has not shrunk passes", rep.ok, rep.summary[:90])

        write(tmp, led, "\n".join('{"i": %d}' % i for i in range(n0 + 40)) + "\n")
        rep = ms.check({})
        check("G6.4b ...and one that GREW beyond its anchored head passes",
              rep.ok, rep.summary[:90])

        write(tmp, led, "\n".join('{"i": %d}' % i for i in range(5)) + "\n")
        rep = ms.check({})
        check("G6.5 a ledger that SHRANK alerts",
              not rep.ok and rep.alerts, "%s | %s" % (rep.summary[:60], str(rep.alerts)[:80]))

        os.unlink(os.path.join(tmp, led))
        rep = ms.check({})
        check("G6.6 a ledger that vanished alerts",
              not rep.ok and rep.alerts, "%s | %s" % (rep.summary[:60], str(rep.alerts)[:80]))

        # ---- A477 (2026-11-23): the TRAVELLING anchor, both ways. Every check above hands the sentinel an empty anchor
        # dict, so its comparison with ops/RECORD_ANCHORS.json -- the half a stranger can check -- was never driven;
        # meanwhile all five real ledgers had drifted from their anchors unseen. A fresh state directory each time, so
        # the local-sighting path cannot be what fires.
        led2 = "ops/led2.jsonl"
        write(tmp, led2, "\n".join('{"i": %d}' % i for i in range(n0)) + "\n")
        anc = {"ledgers": {led2: {"prefix_sha256": S.MemorySentinel(ledgers=[led2]).measure(led2)["prefix_sha256"],
                                  "lines_at_anchor": n0}}}
        S.STATE_DIR = os.path.join(tmp, "state_g69a")
        rep = S.MemorySentinel(ledgers=[led2]).check(anc)
        check("G6.9 a ledger whose head still hashes to its travelling anchor passes", rep.ok, rep.summary[:90])
        rows = ['{"i": %d}' % i for i in range(n0)]
        rows[7] = '{"i": 7, "rewritten": true}'                  # one old row edited in place, nothing removed
        write(tmp, led2, "\n".join(rows) + "\n")
        S.STATE_DIR = os.path.join(tmp, "state_g69b")
        rep = S.MemorySentinel(ledgers=[led2]).check(anc)
        check("G6.9b ...and one whose head was REWRITTEN against that anchor alerts, with no local sighting to lean on",
              not rep.ok and any("anchored value" in a for a in rep.alerts),
              "%s | %s" % (rep.summary[:60], str(rep.alerts)[:90]))

        # ---- laptop audit, 2026-12-24: the alarm for a shorter ledger rang once and was then forgotten. An update had set
        # 34 days of rows aside; the night after, with the rows still away, this sentinel said "5 grew".
        S.STATE_DIR = os.path.join(tmp, "state_g610")
        three = ["ops/a.jsonl", "ops/b.jsonl"]
        rows = ['{"i": %d}' % i for i in range(n0)]

        def put(rel_, k):
            write(tmp, rel_, "\n".join(rows[:k]) + "\n")

        for r_ in three:
            put(r_, n0)
        ms = S.MemorySentinel(ledgers=three)
        ms.check({})
        put(three[0], n0 - 30)
        first, second = ms.check({}), ms.check({})
        put(three[0], n0 - 10)                                   # new rows arrive while the old ones are away
        third = ms.check({})
        check("G6.10 a ledger that shrank is named at EVERY check until its rows are back, not once",
              all(not r.ok and any("%d -> " % n0 in a and "got shorter" in a for a in r.alerts) for r in (first, second, third)),
              "%s | %s | %s" % (first.ok, second.ok, third.ok))
        put(three[0], n0)
        check("G6.10b ...and is quiet again when they are", ms.check({}).ok)
        os.unlink(os.path.join(tmp, three[1]))
        gone = ms.check({})
        put(three[1], 40)
        back = ms.check({})
        check("G6.11 a ledger that vanished and came back shorter is compared with what it was",
              not gone.ok and any("%d -> 40" % n0 in a for a in back.alerts), str(back.alerts)[:90])
        said = []
        code = ms.accept(three[1], "", say=said.append)
        still = ms.check({}).ok
        code2 = ms.accept(three[1], "rows 41 on were a test", say=said.append)
        check("G6.12 a person can accept a smaller ledger, with a reason, and only then is it quiet",
              code == 1 and not still and code2 == 0 and ms.check({}).ok, "%s %s %s" % (code, still, code2))
        with open(ms.state_path(), "w") as fh:
            fh.write('{"files": {"ops/a.jso')
        cut = ms.check({})
        check("G6.13 a memory that cannot be read is an alert, not a first look",
              not cut.ok and "unreadable" in str(cut.alerts), str(cut.alerts)[:90])

        # ---- records git does not hold are found by looking
        S.STATE_DIR = os.path.join(tmp, "state_g614")
        ms = S.MemorySentinel(ledgers=[three[0]], local=S.LOCAL_LEDGERS)
        write(tmp, "ops/ambassador_allies.jsonl", "a\nb\nc\n")
        write(tmp, "ops/chat/new.jsonl", '{"row": "a"}\n')
        ms.check({})
        write(tmp, "ops/ambassador_allies.jsonl", "c\n")          # rewritten by its owner: no loss
        write(tmp, "ops/chat/new.jsonl", '{"row": "a"}\n{"row": "b"}\n')               # a short ledger grew: its first 200 lines are all of it
        quiet = ms.check({})
        write(tmp, "ops/chat/new.jsonl", '{"row": "a"}\n')
        rang = ms.check({})
        os.unlink(os.path.join(tmp, "ops/chat/new.jsonl"))
        away = ms.check({})
        check("G6.14 a ledger nobody listed is watched too, and a short one may grow", quiet.ok, str(quiet.alerts)[:90])
        check("G6.14b ...it alerts when it shrinks, and when it is gone",
              any("ops/chat/new.jsonl: 2 -> 1" in a for a in rang.alerts) and any("ops/chat/new.jsonl: MISSING" in a for a in away.alerts),
              str(rang.alerts)[:60] + str(away.alerts)[:60])

        # ---- a ledger that moves on when it is full
        S.STATE_DIR = os.path.join(tmp, "state_g615")
        ev = "ops/SELF_EVAL.md"
        ms = S.MemorySentinel(ledgers=[ev])
        write(tmp, ev, "x\n" * 300)
        write(tmp, ev + ".prev", "y\n" * 300)
        ms.check({})
        write(tmp, "ops/self_eval_archive/SELF_EVAL.md.prev.1", "y\n" * 300)
        write(tmp, ev + ".prev", "x\n" * 300)
        write(tmp, ev, "z\n" * 5)
        moved = ms.check({})
        os.unlink(os.path.join(tmp, "ops/self_eval_archive/SELF_EVAL.md.prev.1"))
        lost = ms.check({})
        check("G6.15 a ledger that moved on is not shorter; one that lost a part is",
              not any("shorter" in a for a in moved.alerts) and any("605 -> 305" in a for a in lost.alerts), str(moved.alerts)[:60] + str(lost.alerts)[:80])

        # ---- two that get shorter by design (covenant_model._note_ask, covenant_leviathan.cap_quarantine)
        S.STATE_DIR = os.path.join(tmp, "state_g616")
        ms = S.MemorySentinel(ledgers=[], local=S.LOCAL_LEDGERS)
        asks, queue = "ops/model_asks.jsonl", "ops/leviathan_quarantine.jsonl"
        write(tmp, asks, "{}\n" * 9)
        write(tmp, queue, "{}\n" * 9)
        ms.check({})
        write(tmp, asks, "{}\n")
        write(tmp, ".trash/leviathan_quarantine.overflow-1.jsonl", "{}\n" * 5)
        write(tmp, queue, "{}\n" * 4)
        fine = ms.check({})
        write(tmp, queue, "{}\n" * 3)
        short = ms.check({})
        check("G6.16 what its own program moves on is not called shorter; a row that went nowhere is",
              not any("shorter" in a for a in fine.alerts) and any("9 -> 8" in a for a in short.alerts), str(fine.alerts)[:90] + str(short.alerts)[:90])

        # ---- a line that is cut: its readers pass over it without a word
        S.STATE_DIR = os.path.join(tmp, "state_g617")
        led, whole = "ops/cut.jsonl", '{"row": "as it should be"}\n'
        ms = S.MemorySentinel(ledgers=[led])
        write(tmp, led, 'old damage\n' + whole * 300)
        first = ms.check({})
        write(tmp, led, 'old damage\n' + whole * 301 + '{"row": "being writ')
        being = ms.check({})
        write(tmp, led, 'old damage\n' + whole * 301 + '{"row": "being written"}\n' + 'd be"}\n' + whole)
        cut = ms.check({})
        again = ms.check({})
        write(tmp, led, 'old damage\n' + whole * 301 + '{"row": "being written"}\n' + 'd be"}\n' + whole * 3 + '\n' + whole)
        empty = ms.check({})
        write(tmp, led, 'old damage\n' + whole * 250 + '{"row": "labelled later, by its own program"}\n' + whole * 50 + '{"row": "being written"}\n' + 'd be"}\n' + whole * 9)
        edited = ms.check({})
        check("G6.17 a cut line among the new ones is named, once; one that is being written is not",
              cut.alerts == ["ops/cut.jsonl: 1 damaged line(s) among the new ones"] and being.ok and again.ok, str([cut.alerts, being.alerts, again.alerts])[:200])
        check("G6.17c ...and so is an empty line, all that stays of a row under one that is a byte shorter",
              empty.alerts == ["ops/cut.jsonl: 1 damaged line(s) among the new ones"], str(empty.alerts)[:200])
        check("G6.17b ...old damage, and a file edited in its middle, are noted and do not ring",
              first.ok and edited.ok and any("1 damaged line(s) in all" in n for n in first.notes) and any("2 damaged line(s) in all" in n for n in edited.notes),
              str([first.notes, edited.alerts, edited.notes])[:200])

        # ---- the check of that repair (2026-12-25): what is no loss must not ring, or every night has a false one until a person accepts it
        S.STATE_DIR = os.path.join(tmp, "state_g618")
        ms, led = S.MemorySentinel(ledgers=["ops/ends.jsonl"]), os.path.join(tmp, "ops", "ends.jsonl")
        with open(led, "wb") as fh:
            fh.write(b'{"i": 1}\r\n' * 300)                       # Python on Windows
        ms.check({})
        with open(led, "wb") as fh:
            fh.write(b'{"i": 1}\n' * 300)                         # the same rows, written back by git
        same = ms.check({})
        check("G6.18 the same rows with other line ends are no other head (ops/NIGHTLY.md, 2026-11-29)", same.ok, str(same.alerts)[:120])

        S.STATE_DIR = os.path.join(tmp, "state_g619")
        ms = S.MemorySentinel(ledgers=[ev])
        os.unlink(os.path.join(tmp, ev + ".prev"))
        write(tmp, ev, "head\n" + "x\n" * 300)
        ms.check({})
        write(tmp, ev + ".prev", "head\n" + "x\n" * 320)
        write(tmp, ev, "head\n" + "z\n" * 90)
        turned = ms.check({})
        write(tmp, ev, "head\n" + "z\n" * 400)
        next_day = ms.check({})
        write(tmp, ev, "other\n" * 900)
        put_over = ms.check({})
        ms = S.MemorySentinel(ledgers=[queue])
        write(tmp, queue, "\n".join(rows) + "\n")
        ms.check({})
        write(tmp, ".trash/leviathan_quarantine.overflow-2.jsonl", "\n".join(rows[:n0 - 40]) + "\n")
        write(tmp, queue, "\n".join(rows[n0 - 40:] + ['{"new": 1}'] * 5) + "\n")
        capped = ms.check({})
        check("G6.19 a ledger that was turned over does not ring, nor the night after; one that something else was written over does",
              turned.ok and next_day.ok and capped.ok and any("head changed" in a for a in put_over.alerts),
              str([turned.alerts, next_day.alerts, capped.alerts, put_over.alerts])[:200])

        # ---- an older copy in the place of the ledger is soon as long again
        S.STATE_DIR = os.path.join(tmp, "state_g620")
        put(three[0], n0)
        ms = S.MemorySentinel(ledgers=[three[0]])
        ms.check({})
        write(tmp, three[0], "\n".join(rows[:n0 - 40] + ['{"new": %d}' % i for i in range(55)]) + "\n")
        hidden, still = ms.check({}), ms.check({})
        put(three[0], n0)
        check("G6.20 rows that were lost under newer ones are named, at every check, until they are back",
              all(any("line %d is not the one" % n0 in a for a in r.alerts) for r in (hidden, still)) and ms.check({}).ok, str([hidden.alerts, still.alerts])[:200])

        # ---- the nightly tells the news and not the same line every night
        S.STATE_DIR = os.path.join(tmp, "state_g621")
        put(three[0], n0)
        ms = S.MemorySentinel(ledgers=[three[0]])
        ms.check({})

        def heard(k):
            put(three[0], k)
            return [" (known since " in a for a in ms.check({}).alerts if "shorter" in a]

        by_hand, tonight = heard(90), heard(90)                    # nobody was told by the first: a person looked
        ms.told()
        later, more, fewer, looked = heard(90), heard(95), heard(60), heard(60)
        ms.told()
        st = ms.load_state()
        st["files"][three[0]]["lost"]["told"] -= 7 * 86400
        ms.save_state(st)
        week = heard(60)
        check("G6.21 a loss is news until a person was told, when it grows, and after a week; between those it is marked as known",
              [by_hand, tonight, later, more, fewer, looked, week] == [[False], [False], [True], [True], [False], [False], [False]],
              str([by_hand, tonight, later, more, fewer, looked, week]))

        flushed, real_fsync, real_replace = [], os.fsync, os.replace
        S.os.fsync, S.os.replace = lambda fd: (flushed.append("fsync"), real_fsync(fd))[1], lambda a, b: (flushed.append("replace"), real_replace(a, b))[1]
        try:
            ms.save_state(st)
        finally:
            S.os.fsync, S.os.replace = real_fsync, real_replace
        check("G6.22 the memory is on the disk before it takes the place of the old one", flushed == ["fsync", "replace"], str(flushed))
        damaged = []
        for text in ('{"files": {"ops/a.jso', "null"):
            write(tmp, "state_g621/memory.json", text)
            ms.told()
            with open(ms.state_path(), encoding="utf-8") as fh:
                damaged.append((ms.check({}).ok, fh.read() == text))
        check("G6.23 a memory that is damaged, or holds something else, is an alert and stays as it is", damaged == [(False, True)] * 2, str(damaged))

        # ---- what is NOT driven, said plainly
        check("G6.7 NodeWatchdogSentinel is observed, not driven -- it reads a live log",
              hasattr(S, "NodeWatchdogSentinel"),
              "faking a watchdog log would measure the fake")
    finally:
        S.HERE, S.STATE_DIR, S.LOGDIR = real

    # ---- nothing real was touched
    check("G6.8 the real anchors file is still where it was",
          os.path.exists(os.path.join(HERE, "ops", "RECORD_ANCHORS.json")))
    check("G6.8b the module's own roots are restored",
          (S.HERE, S.STATE_DIR, S.LOGDIR) == real, str(S.HERE)[:60])

    failed = [n for n, ok in results if not ok]
    print(f"\nG6: {len(results) - len(failed)}/{len(results)} passed")
    if failed:
        print("FAILED: " + "; ".join(failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
